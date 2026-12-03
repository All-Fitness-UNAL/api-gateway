"""
Defensive validation of Generation Result `data`.

Each parser returns a normalized copy with only the contract's keys, or raises
InvalidGenerationResultError. The gateway never persists unvalidated data.
"""

import math

from api.dates import DAY_NAMES
from generation.client import InvalidGenerationResultError

TRAINING = 'TRAINING'
REST = 'REST'
UNITS = frozenset({'G', 'ML'})

MAX_SETS = 10
MAX_REPS = 100
MIN_DURATION_SECONDS = 5
MAX_DURATION_SECONDS = 600
MAX_REST_SECONDS = 600
MAX_SUGGESTED_WEIGHT_KG = 300
MAX_PREP_MINUTES = 240


def _fail(path: str, problem: str) -> InvalidGenerationResultError:
    return InvalidGenerationResultError(f'{path}: {problem}')


def _fail_at(path: str, key: str, problem: str) -> InvalidGenerationResultError:
    return _fail(f'{path}.{key}', problem)


def _object(value: object, path: str) -> dict:
    if not isinstance(value, dict):
        raise _fail(path, 'must be an object')
    return value


def _list(value: object, path: str, *, min_length: int = 0) -> list:
    if not isinstance(value, list) or len(value) < min_length:
        raise _fail(path, f'must be a list with at least {min_length} items')
    return value


def _text(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _fail(path, 'must be a non-empty string')
    return value.strip()


def _int(value: object, path: str, low: int, high: int | None = None) -> int:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _fail(path, 'must be an integer')
    if value < low or (high is not None and value > high):
        raise _fail(path, f'must be between {low} and {high}')
    return value


def _number(value: object, path: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise _fail(path, 'must be a number')
    return float(value)


def parse_exercise(value: object, path: str = 'exercise') -> dict:
    data = _object(value, path)
    reps = data.get('reps')
    duration = data.get('duration_seconds')
    if (reps is None) == (duration is None):
        raise _fail(path, 'exactly one of reps or duration_seconds is required')
    weight = data.get('suggested_weight_kg')
    if weight is not None:
        weight = _number(weight, f'{path}.suggested_weight_kg')
        if not 0 < weight <= MAX_SUGGESTED_WEIGHT_KG:
            raise _fail_at(path, 'suggested_weight_kg', 'out of range')
    return {
        'name': _text(data.get('name'), f'{path}.name'),
        'muscle_group': _text(data.get('muscle_group'), f'{path}.muscle_group'),
        'sets': _int(data.get('sets'), f'{path}.sets', 1, MAX_SETS),
        'reps': None if reps is None else _int(reps, f'{path}.reps', 1, MAX_REPS),
        'duration_seconds': None
        if duration is None
        else _int(
            duration,
            f'{path}.duration_seconds',
            MIN_DURATION_SECONDS,
            MAX_DURATION_SECONDS,
        ),
        'rest_seconds': _int(
            data.get('rest_seconds'),
            f'{path}.rest_seconds',
            0,
            MAX_REST_SECONDS,
        ),
        'suggested_weight_kg': weight,
        'instructions': _text(data.get('instructions'), f'{path}.instructions'),
    }


def _ingredient(value: object, path: str) -> dict:
    data = _object(value, path)
    amount = _number(data.get('amount'), f'{path}.amount')
    if amount <= 0:
        raise _fail_at(path, 'amount', 'must be positive')
    unit = data.get('unit')
    if unit not in UNITS:
        raise _fail_at(path, 'unit', 'must be G or ML')
    return {
        'name': _text(data.get('name'), f'{path}.name'),
        'amount': amount,
        'unit': unit,
    }


def _nutrition(value: object, path: str) -> dict:
    data = _object(value, path)
    macros = {}
    for key in ('protein_g', 'carbs_g', 'fat_g'):
        macro = _number(data.get(key), f'{path}.{key}')
        if macro < 0:
            raise _fail_at(path, key, 'must not be negative')
        macros[key] = macro
    return {'kcal': _int(data.get('kcal'), f'{path}.kcal', 1), **macros}


def parse_recipe(value: object, path: str = 'recipe') -> dict:
    data = _object(value, path)
    ingredients = _list(data.get('ingredients'), f'{path}.ingredients', min_length=1)
    steps = _list(data.get('steps'), f'{path}.steps', min_length=1)
    return {
        'name': _text(data.get('name'), f'{path}.name'),
        'ingredients': [
            _ingredient(item, f'{path}.ingredients[{index}]')
            for index, item in enumerate(ingredients)
        ],
        'steps': [
            _text(step, f'{path}.steps[{index}]') for index, step in enumerate(steps)
        ],
        'prep_minutes': _int(
            data.get('prep_minutes'),
            f'{path}.prep_minutes',
            1,
            MAX_PREP_MINUTES,
        ),
        'per_serving': _nutrition(data.get('per_serving'), f'{path}.per_serving'),
    }


def _routine_day(value: object, expected_day: str, path: str) -> dict:
    data = _object(value, path)
    if data.get('day_of_week') != expected_day:
        raise _fail_at(path, 'day_of_week', f'must be {expected_day}')
    day_type = data.get('type')
    exercises = _list(data.get('exercises', []), f'{path}.exercises')
    if day_type == TRAINING:
        if not exercises:
            raise _fail_at(path, 'exercises', 'a training day needs exercises')
        return {
            'day_of_week': expected_day,
            'type': TRAINING,
            'title': _text(data.get('title'), f'{path}.title'),
            'exercises': [
                parse_exercise(item, f'{path}.exercises[{index}]')
                for index, item in enumerate(exercises)
            ],
        }
    if day_type == REST:
        if exercises:
            raise _fail_at(path, 'exercises', 'a rest day has no exercises')
        return {
            'day_of_week': expected_day,
            'type': REST,
            'title': None,
            'exercises': [],
        }
    raise _fail_at(path, 'type', 'must be TRAINING or REST')


def parse_weekly_routine(value: object, days_per_week: int) -> list[dict]:
    data = _object(value, 'data')
    days = _list(data.get('days'), 'data.days')
    if len(days) != len(DAY_NAMES):
        raise _fail('data.days', 'must have 7 days')
    parsed = [
        _routine_day(day, name, f'data.days[{index}]')
        for index, (day, name) in enumerate(zip(days, DAY_NAMES, strict=True))
    ]
    training = sum(1 for day in parsed if day['type'] == TRAINING)
    if training != days_per_week:
        raise _fail('data.days', f'must have {days_per_week} training days')
    return parsed


def parse_diet_day(
    value: object,
    day_of_week: str,
    meal_types: list[str],
) -> list[dict]:
    data = _object(value, 'data')
    if data.get('day_of_week') != day_of_week:
        raise _fail('data.day_of_week', f'must be {day_of_week}')
    meals = _list(data.get('meals'), 'data.meals')
    if [_object(meal, 'data.meals[]').get('type') for meal in meals] != meal_types:
        raise _fail('data.meals', f'types must be {meal_types}')
    return [
        {
            'type': meal['type'],
            'recipe': parse_recipe(meal.get('recipe'), f'data.meals[{index}].recipe'),
        }
        for index, meal in enumerate(meals)
    ]


def _different_name(new: str, current: str, path: str) -> None:
    if new.casefold() == current.strip().casefold():
        raise _fail(path, 'must differ from the current one')


def parse_exercise_alternative(value: object, current_name: str) -> dict:
    exercise = parse_exercise(_object(value, 'data').get('exercise'), 'data.exercise')
    _different_name(exercise['name'], current_name, 'data.exercise.name')
    return exercise


def parse_recipe_alternative(value: object, current_name: str) -> dict:
    recipe = parse_recipe(_object(value, 'data').get('recipe'), 'data.recipe')
    _different_name(recipe['name'], current_name, 'data.recipe.name')
    return recipe
