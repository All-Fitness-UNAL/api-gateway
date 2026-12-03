"""The seam between the gateway and the LLM service."""

import abc
import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from django.conf import settings
from django.utils.module_loading import import_string

WEEKLY_ROUTINE = 'GENERATE_WEEKLY_ROUTINE'
DIET_DAY = 'GENERATE_DIET_DAY'
EXERCISE_ALTERNATIVE = 'GENERATE_EXERCISE_ALTERNATIVE'
RECIPE_ALTERNATIVE = 'GENERATE_RECIPE_ALTERNATIVE'

PROMPT_INJECTION_DETECTED = 'PROMPT_INJECTION_DETECTED'


@dataclass(frozen=True)
class GenerationTask:
    """A Generation Task, without transport fields."""

    request_type: str
    user_profile: dict
    available_equipment: list[str]
    parameters: dict
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_payload(self, created_at: dt.datetime) -> dict:
        return {
            'request_id': self.request_id,
            'request_type': self.request_type,
            'created_at': created_at.astimezone(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'user_profile': self.user_profile,
            'available_equipment': self.available_equipment,
            'parameters': self.parameters,
        }


class GenerationError(Exception):
    """Base class of every generation failure."""


class GenerationUnavailableError(GenerationError):
    """The queue could not be reached."""


class GenerationTimeoutError(GenerationError):
    """No result arrived before the deadline."""


class GenerationFailedError(GenerationError):
    """The LLM service answered with status FAILED."""

    def __init__(self, error_code: str, error_message: str = '') -> None:
        super().__init__(f'{error_code}: {error_message}')
        self.error_code = error_code
        self.error_message = error_message

    @property
    def is_prompt_injection(self) -> bool:
        return self.error_code == PROMPT_INJECTION_DETECTED


class InvalidGenerationResultError(GenerationError):
    """The result `data` does not match the task contract."""


class GenerationClient(abc.ABC):
    """Runs Generation Tasks and returns each one's result `data`."""

    @abc.abstractmethod
    def run_many(self, tasks: Sequence[GenerationTask]) -> list[dict]:
        """
        Run all tasks concurrently under one deadline.

        Returns the `data` of each task, in order. Raises a GenerationError when
        any task fails, so callers never see partial results.
        """

    def run(self, task: GenerationTask) -> dict:
        return self.run_many([task])[0]


def get_generation_client() -> GenerationClient:
    """Instantiate the client named by the GENERATION_CLIENT setting."""
    return import_string(settings.GENERATION_CLIENT)()
