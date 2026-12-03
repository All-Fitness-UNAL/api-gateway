"""
In-memory GenerationClient for tests and for running the gateway without Redis.

It answers every task with canned, schema-valid data shaped by the request. Tests
can record the tasks, replace the answer for a request type or make it fail.
"""

from collections.abc import Callable, Sequence
from typing import ClassVar

from api.dates import DAY_NAMES
from generation import client

# Days used for training, in order of preference, by `days_per_week`.
_TRAINING_ORDER = (0, 2, 4, 1, 3, 5, 6)

Responder = Callable[[client.GenerationTask], dict]


def fake_exercise(name: str, *, timed: bool = False) -> dict:
    return {
        'name': name,
        'muscle_group': 'Cuerpo completo',
        'sets': 3,
        'reps': None if timed else 10,
        'duration_seconds': 40 if timed else None,
        'rest_seconds': 60,
        'suggested_weight_kg': None if timed else 10.0,
        'instructions': f'Realiza {name.lower()} con buena técnica.',
    }


def fake_recipe(name: str, kcal: int) -> dict:
    return {
        'name': name,
        'ingredients': [
            {'name': 'Arroz', 'amount': 100, 'unit': 'G'},
            {'name': 'Agua', 'amount': 200, 'unit': 'ML'},
        ],
        'steps': ['Cocina el arroz.', 'Sirve caliente.'],
        'prep_minutes': 20,
        'per_serving': {
            'kcal': kcal,
            'protein_g': round(kcal * 0.3 / 4, 1),
            'carbs_g': round(kcal * 0.45 / 4, 1),
            'fat_g': round(kcal * 0.25 / 9, 1),
        },
    }


def fake_weekly_routine(task: client.GenerationTask) -> dict:
    training = set(_TRAINING_ORDER[: task.user_profile['days_per_week']])
    days = []
    for index, name in enumerate(DAY_NAMES):
        if index in training:
            days.append(
                {
                    'day_of_week': name,
                    'type': 'TRAINING',
                    'title': f'Entrenamiento {name.lower()}',
                    'exercises': [
                        fake_exercise(f'Sentadilla {name.lower()}'),
                        fake_exercise('Plancha', timed=True),
                    ],
                },
            )
        else:
            days.append(
                {'day_of_week': name, 'type': 'REST', 'title': None, 'exercises': []},
            )
    return {'days': days}


def fake_diet_day(task: client.GenerationTask) -> dict:
    day = task.parameters['day_of_week']
    return {
        'day_of_week': day,
        'meals': [
            {
                'type': slot['type'],
                'recipe': fake_recipe(
                    f'{slot["type"].title()} {day.lower()} {index}',
                    slot['target_kcal'],
                ),
            }
            for index, slot in enumerate(task.parameters['meal_slots'])
        ],
    }


def fake_exercise_alternative(task: client.GenerationTask) -> dict:
    current = task.parameters['current_exercise']['name']
    return {'exercise': fake_exercise(f'{current} alternativa')}


def fake_recipe_alternative(task: client.GenerationTask) -> dict:
    current = task.parameters['current_recipe']['name']
    return {
        'recipe': fake_recipe(
            f'{current} alternativa',
            task.parameters['meal_target_kcal'],
        ),
    }


DEFAULT_RESPONDERS: dict[str, Responder] = {
    client.WEEKLY_ROUTINE: fake_weekly_routine,
    client.DIET_DAY: fake_diet_day,
    client.EXERCISE_ALTERNATIVE: fake_exercise_alternative,
    client.RECIPE_ALTERNATIVE: fake_recipe_alternative,
}


class FakeGenerationClient(client.GenerationClient):
    """Answers synchronously; state is class-level so tests can configure it."""

    tasks: ClassVar[list[client.GenerationTask]] = []
    responders: ClassVar[dict[str, Responder]] = {}
    error: ClassVar[client.GenerationError | None] = None

    @classmethod
    def reset(cls) -> None:
        cls.tasks = []
        cls.responders = {}
        cls.error = None

    def run_many(self, tasks: Sequence[client.GenerationTask]) -> list[dict]:
        type(self).tasks.extend(tasks)
        if type(self).error is not None:
            raise type(self).error
        results = []
        for task in tasks:
            responder = (
                type(self).responders.get(task.request_type)
                or DEFAULT_RESPONDERS[task.request_type]
            )
            results.append(responder(task))
        return results
