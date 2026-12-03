"""GenerationClient over the LLM service's Redis queue."""

import json
import logging
import time
from collections.abc import Sequence
from functools import cache

import redis
from django.conf import settings
from django.utils import timezone

from generation.client import (
    GenerationClient,
    GenerationFailedError,
    GenerationTask,
    GenerationTimeoutError,
    GenerationUnavailableError,
    InvalidGenerationResultError,
)

logger = logging.getLogger('generation')

STATUS_SUCCESS = 'SUCCESS'
STATUS_FAILED = 'FAILED'


@cache
def _connection(url: str) -> redis.Redis:
    return redis.Redis.from_url(url, socket_connect_timeout=5, socket_timeout=10)


def _parse_result(raw: bytes) -> dict:
    try:
        envelope = json.loads(raw)
    except ValueError as exc:
        raise InvalidGenerationResultError('The result is not valid JSON') from exc
    if not isinstance(envelope, dict):
        raise InvalidGenerationResultError('The result is not an object')
    result_status = envelope.get('status')
    if result_status == STATUS_FAILED:
        raise GenerationFailedError(
            str(envelope.get('error_code') or 'INTERNAL_ERROR'),
            str(envelope.get('error_message') or ''),
        )
    data = envelope.get('data')
    if result_status != STATUS_SUCCESS or not isinstance(data, dict):
        raise InvalidGenerationResultError('The result has no data')
    return data


class RedisGenerationClient(GenerationClient):
    """LPUSH each task, then poll its result key until a shared deadline."""

    def __init__(self) -> None:
        self.redis = _connection(settings.REDIS_URL)
        self.queue = settings.LLM_TASK_QUEUE
        self.prefix = settings.LLM_RESULT_PREFIX
        self.deadline_seconds = settings.AI_DEADLINE_SECONDS
        self.poll_seconds = settings.AI_POLL_INTERVAL_SECONDS

    def run_many(self, tasks: Sequence[GenerationTask]) -> list[dict]:
        try:
            return self._run_many(tasks)
        except redis.RedisError as exc:
            logger.warning('Redis unavailable: %s', exc)
            raise GenerationUnavailableError(str(exc)) from exc

    def _run_many(self, tasks: Sequence[GenerationTask]) -> list[dict]:
        deadline = time.monotonic() + self.deadline_seconds
        now = timezone.now()
        for task in tasks:
            self.redis.lpush(self.queue, json.dumps(task.to_payload(now)))
        keys = {task.request_id: f'{self.prefix}{task.request_id}' for task in tasks}
        results: dict[str, dict] = {}
        try:
            while True:
                pending = [
                    request_id for request_id in keys if request_id not in results
                ]
                values = self.redis.mget([keys[request_id] for request_id in pending])
                for request_id, raw in zip(pending, values, strict=True):
                    if raw is not None:
                        results[request_id] = _parse_result(raw)
                if len(results) == len(keys):
                    return [results[task.request_id] for task in tasks]
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise GenerationTimeoutError('No result before the deadline')
                time.sleep(min(self.poll_seconds, remaining))
        finally:
            self._forget(list(keys.values()))

    def _forget(self, keys: list[str]) -> None:
        try:
            self.redis.delete(*keys)
        except redis.RedisError:
            logger.warning('Could not delete result keys')
