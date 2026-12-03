import json
import threading
import uuid
from collections.abc import Callable

import redis
from django.conf import settings
from django.test import SimpleTestCase, override_settings

from generation import client, schemas
from generation.fake import (
    fake_diet_day,
    fake_exercise,
    fake_recipe,
    fake_weekly_routine,
)
from generation.redis_client import RedisGenerationClient


def routine_task(days_per_week: int = 3) -> client.GenerationTask:
    return client.GenerationTask(
        request_type=client.WEEKLY_ROUTINE,
        user_profile={'user_id': 'u_1', 'days_per_week': days_per_week},
        available_equipment=['BODYWEIGHT'],
        parameters={'language': 'es-CO'},
    )


class SchemaTests(SimpleTestCase):
    def test_valid_weekly_routine(self) -> None:
        days = schemas.parse_weekly_routine(fake_weekly_routine(routine_task()), 3)
        self.assertEqual(len(days), 7)
        self.assertEqual(
            days[1],
            {'day_of_week': 'TUESDAY', 'type': 'REST', 'title': None, 'exercises': []},
        )

    def test_invalid_weekly_routines(self) -> None:
        def mutate(change: Callable[[dict], None]) -> dict:
            data = fake_weekly_routine(routine_task())
            change(data)
            return data

        cases = {
            'wrong order': mutate(lambda d: d['days'].reverse()),
            'rest with exercises': mutate(
                lambda d: d['days'][1].update(exercises=[fake_exercise('Trote')]),
            ),
            'training without exercises': mutate(
                lambda d: d['days'][0].update(exercises=[]),
            ),
            'training without title': mutate(lambda d: d['days'][0].update(title='')),
            'unknown type': mutate(lambda d: d['days'][1].update(type='ACTIVE')),
            'no reps nor duration': mutate(
                lambda d: d['days'][0]['exercises'][0].update(reps=None),
            ),
            'too many sets': mutate(
                lambda d: d['days'][0]['exercises'][0].update(sets=11),
            ),
            'boolean sets': mutate(
                lambda d: d['days'][0]['exercises'][0].update(sets=True),
            ),
            'zero weight': mutate(
                lambda d: d['days'][0]['exercises'][0].update(suggested_weight_kg=0),
            ),
            'blank name': mutate(
                lambda d: d['days'][0]['exercises'][0].update(name=' '),
            ),
        }
        for name, data in cases.items():
            with (
                self.subTest(name),
                self.assertRaises(client.InvalidGenerationResultError),
            ):
                schemas.parse_weekly_routine(data, 3)
        with self.assertRaises(client.InvalidGenerationResultError):
            schemas.parse_weekly_routine(fake_weekly_routine(routine_task()), 4)

    def test_diet_day(self) -> None:
        slots = [
            {'type': 'BREAKFAST', 'target_kcal': 500},
            {'type': 'DINNER', 'target_kcal': 700},
        ]
        task = client.GenerationTask(
            request_type=client.DIET_DAY,
            user_profile={},
            available_equipment=[],
            parameters={'day_of_week': 'FRIDAY', 'meal_slots': slots},
        )
        meals = schemas.parse_diet_day(
            fake_diet_day(task),
            'FRIDAY',
            ['BREAKFAST', 'DINNER'],
        )
        self.assertEqual([meal['type'] for meal in meals], ['BREAKFAST', 'DINNER'])
        self.assertEqual(meals[1]['recipe']['per_serving']['kcal'], 700)
        for day, types in (
            ('MONDAY', ['BREAKFAST', 'DINNER']),
            ('FRIDAY', ['DINNER', 'BREAKFAST']),
        ):
            with (
                self.subTest(day=day, types=types),
                self.assertRaises(client.InvalidGenerationResultError),
            ):
                schemas.parse_diet_day(fake_diet_day(task), day, types)

    def test_invalid_recipes(self) -> None:
        def recipe_with(**changes: object) -> dict:
            return {**fake_recipe('Arepa', 500), **changes}

        cases = (
            recipe_with(ingredients=[]),
            recipe_with(ingredients=[{'name': 'Sal', 'amount': 1, 'unit': 'CUP'}]),
            recipe_with(ingredients=[{'name': 'Sal', 'amount': 0, 'unit': 'G'}]),
            recipe_with(steps=[]),
            recipe_with(prep_minutes=0),
            recipe_with(
                per_serving={'kcal': 0, 'protein_g': 1, 'carbs_g': 1, 'fat_g': 1},
            ),
            recipe_with(
                per_serving={'kcal': 100, 'protein_g': -1, 'carbs_g': 1, 'fat_g': 1},
            ),
        )
        for recipe in cases:
            with (
                self.subTest(recipe=recipe),
                self.assertRaises(client.InvalidGenerationResultError),
            ):
                schemas.parse_recipe(recipe)

    def test_alternatives_must_change_the_name(self) -> None:
        with self.assertRaises(client.InvalidGenerationResultError):
            schemas.parse_exercise_alternative(
                {'exercise': fake_exercise('Plancha')},
                ' plancha',
            )
        with self.assertRaises(client.InvalidGenerationResultError):
            schemas.parse_recipe_alternative(
                {'recipe': fake_recipe('Arepa', 300)},
                'AREPA',
            )
        recipe = schemas.parse_recipe_alternative(
            {'recipe': fake_recipe('Arepa', 300)},
            'Changua',
        )
        self.assertEqual(recipe['name'], 'Arepa')


@override_settings(REDIS_URL='redis://127.0.0.1:1/0')
class UnreachableRedisTests(SimpleTestCase):
    def test_connection_error_is_unavailable(self) -> None:
        with self.assertRaises(client.GenerationUnavailableError):
            RedisGenerationClient().run(routine_task())


def _redis_available() -> bool:
    try:
        return bool(
            redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.5).ping(),
        )
    except redis.RedisError:
        return False


class RedisGenerationClientTests(SimpleTestCase):
    """Runs against a real Redis at REDIS_URL, simulating the LLM worker."""

    def setUp(self) -> None:
        if not _redis_available():
            self.skipTest(f'No Redis reachable at {settings.REDIS_URL}')
        suffix = uuid.uuid4().hex
        self.queue = f'allfitness:test:{suffix}:queue'
        self.prefix = f'allfitness:test:{suffix}:results:'
        self.redis = redis.Redis.from_url(settings.REDIS_URL)
        self.addCleanup(self.redis.delete, self.queue)
        settings_override = override_settings(
            LLM_TASK_QUEUE=self.queue,
            LLM_RESULT_PREFIX=self.prefix,
            AI_DEADLINE_SECONDS=5,
            AI_POLL_INTERVAL_SECONDS=0.05,
        )
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def start_worker(
        self,
        answer: Callable[[dict], dict],
        count: int,
    ) -> threading.Thread:
        def work() -> None:
            for _ in range(count):
                popped = self.redis.brpop([self.queue], timeout=5)
                if popped is None:
                    return
                task = json.loads(popped[1])
                result = {
                    'request_id': task['request_id'],
                    'request_type': task['request_type'],
                    **answer(task),
                }
                self.redis.set(
                    f'{self.prefix}{task["request_id"]}',
                    json.dumps(result),
                    ex=60,
                )

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        return worker

    def test_round_trip_of_many_tasks(self) -> None:
        received = []

        def answer(task: dict) -> dict:
            received.append(task)
            return {'status': 'SUCCESS', 'data': {'echo': task['request_id']}}

        self.start_worker(answer, 3)
        tasks = [routine_task() for _ in range(3)]
        results = RedisGenerationClient().run_many(tasks)
        self.assertEqual(results, [{'echo': task.request_id} for task in tasks])
        self.assertEqual(received[0]['request_type'], 'GENERATE_WEEKLY_ROUTINE')
        self.assertEqual(received[0]['parameters'], {'language': 'es-CO'})
        self.assertEqual(received[0]['available_equipment'], ['BODYWEIGHT'])
        self.assertFalse(
            self.redis.exists(*(f'{self.prefix}{task.request_id}' for task in tasks)),
        )

    def test_failed_result(self) -> None:
        self.start_worker(
            lambda _: {
                'status': 'FAILED',
                'error_code': 'PROMPT_INJECTION_DETECTED',
                'error_message': 'no',
            },
            1,
        )
        with self.assertRaises(client.GenerationFailedError) as caught:
            RedisGenerationClient().run(routine_task())
        self.assertTrue(caught.exception.is_prompt_injection)

    @override_settings(AI_DEADLINE_SECONDS=0.3)
    def test_timeout(self) -> None:
        with self.assertRaises(client.GenerationTimeoutError):
            RedisGenerationClient().run(routine_task())
