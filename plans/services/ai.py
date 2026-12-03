"""Runs Generation Tasks and maps their failures to contract errors."""

import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

from rest_framework import status

from api import errors
from generation.client import (
    GenerationFailedError,
    GenerationTask,
    GenerationTimeoutError,
    GenerationUnavailableError,
    InvalidGenerationResultError,
    get_generation_client,
)

logger = logging.getLogger('api')


@contextmanager
def ai_errors() -> Iterator[None]:
    """Translate GenerationError into the contract's AI error responses."""
    try:
        yield
    except GenerationFailedError as exc:
        if exc.is_prompt_injection:
            raise errors.validation_error(
                'The comment was rejected',
                ['comment'],
            ) from exc
        logger.warning('Generation failed: %s', exc)
        raise errors.ApiError(
            status.HTTP_502_BAD_GATEWAY,
            errors.AI_UNAVAILABLE,
            'The AI provider failed',
        ) from exc
    except InvalidGenerationResultError as exc:
        logger.warning('Invalid generation result: %s', exc)
        raise errors.ApiError(
            status.HTTP_502_BAD_GATEWAY,
            errors.AI_UNAVAILABLE,
            'The AI provider returned an invalid result',
        ) from exc
    except GenerationTimeoutError as exc:
        raise errors.ApiError(
            status.HTTP_504_GATEWAY_TIMEOUT,
            errors.AI_TIMEOUT,
            'The AI did not answer in time',
        ) from exc
    except GenerationUnavailableError as exc:
        raise errors.ApiError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            errors.AI_UNAVAILABLE,
            'The AI service is unreachable',
        ) from exc


def generate[T](
    tasks: Sequence[GenerationTask],
    parse: Callable[[int, dict], T],
) -> list[T]:
    """Run `tasks` and validate each result with `parse(index, data)`."""
    with ai_errors():
        results = get_generation_client().run_many(tasks)
        return [parse(index, data) for index, data in enumerate(results)]
