import time_machine

from api.testing import ApiTestCase, day_of, utc
from generation import client
from generation.fake import FakeGenerationClient, fake_exercise, fake_weekly_routine
from progress.models import WorkoutLog

# Server time is Tuesday 2026-11-03; Today may be Monday 2, Tuesday 3 or Wednesday 4.
# The fake Routine for 3 days per week trains on Monday, Wednesday and Friday.
MONDAY = '2026-11-02'
TUESDAY = '2026-11-03'
WEDNESDAY = '2026-11-04'


@time_machine.travel(utc(2026, 11, 3, 12), tick=False)
class WorkoutLogTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()
        self.onboard()
        self.routine = self.generate_routine()
        self.monday_ids = [
            exercise['id'] for exercise in day_of(self.routine, 'MONDAY')['exercises']
        ]
        self.wednesday_ids = [
            exercise['id']
            for exercise in day_of(self.routine, 'WEDNESDAY')['exercises']
        ]

    def mark(self, date: str, exercise_id: str, *, completed: bool = True) -> object:
        return self.put(
            f'/workout-logs/{date}/exercises/{exercise_id}',
            {'completed': completed},
        )

    def test_mark_and_unmark(self) -> None:
        response = self.mark(MONDAY, self.monday_ids[0])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'date': MONDAY,
                'completedExerciseIds': [self.monday_ids[0]],
                'sessionFinished': False,
            },
        )
        self.assertEqual(self.mark(MONDAY, self.monday_ids[0]).json(), response.json())
        listed = self.get('/workout-logs', **{'from': '2026-11-02', 'to': '2026-11-08'})
        self.assertEqual(listed.json(), [response.json()])

        unmarked = self.mark(MONDAY, self.monday_ids[0], completed=False)
        self.assertEqual(unmarked.json()['completedExerciseIds'], [])
        listed = self.get('/workout-logs', **{'from': '2026-11-02', 'to': '2026-11-08'})
        self.assertEqual(listed.json(), [])

    def test_today_window(self) -> None:
        self.assertEqual(self.mark(MONDAY, self.monday_ids[0]).status_code, 200)
        self.assertEqual(self.mark(WEDNESDAY, self.wednesday_ids[0]).status_code, 200)
        self.assert_error(
            self.mark('2026-10-30', self.monday_ids[0]),
            400,
            'INVALID_DATE',
        )
        self.assert_error(
            self.mark('2026-11-06', self.monday_ids[0]),
            400,
            'INVALID_DATE',
        )
        self.assert_error(
            self.post('/workout-logs/2026-10-30/finish'),
            400,
            'INVALID_DATE',
        )
        self.assert_error(
            self.post('/workout-logs/2026-11-09/finish'),
            400,
            'INVALID_DATE',
        )

    def test_exercise_must_belong_to_that_day(self) -> None:
        self.assert_error(self.mark(MONDAY, self.wednesday_ids[0]), 404, 'NOT_FOUND')
        self.assert_error(self.mark(MONDAY, 'ex_unknown'), 404, 'NOT_FOUND')
        self.assert_error(self.mark(TUESDAY, self.monday_ids[0]), 404, 'NOT_FOUND')

    def test_body_validation(self) -> None:
        response = self.put(
            f'/workout-logs/{MONDAY}/exercises/{self.monday_ids[0]}',
            {'completed': 'yes'},
        )
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['completed'])
        response = self.put(
            f'/workout-logs/{MONDAY}/exercises/{self.monday_ids[0]}',
            {},
        )
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['completed'])
        response = self.put(
            f'/workout-logs/2026-02-30/exercises/{self.monday_ids[0]}',
            {'completed': True},
        )
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['date'])

    def test_finish_once_and_idempotent(self) -> None:
        self.mark(MONDAY, self.monday_ids[0])
        first = self.post(f'/workout-logs/{MONDAY}/finish')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(
            first.json(),
            {
                'date': MONDAY,
                'completedExerciseIds': [self.monday_ids[0]],
                'sessionFinished': True,
            },
        )
        second = self.post(f'/workout-logs/{MONDAY}/finish')
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(WorkoutLog.objects.count(), 1)
        self.assert_error(self.mark(MONDAY, self.monday_ids[1]), 400, 'INVALID_DATE')
        self.assert_error(
            self.mark(MONDAY, self.monday_ids[0], completed=False),
            400,
            'INVALID_DATE',
        )

    def test_finish_without_marks(self) -> None:
        response = self.post(f'/workout-logs/{WEDNESDAY}/finish')
        self.assertEqual(
            response.json(),
            {'date': WEDNESDAY, 'completedExerciseIds': [], 'sessionFinished': True},
        )

    def test_finish_on_rest_day(self) -> None:
        self.assert_error(
            self.post(f'/workout-logs/{TUESDAY}/finish'),
            400,
            'INVALID_DATE',
        )

    def test_list_validation(self) -> None:
        self.assert_error(
            self.get('/workout-logs', to='2026-11-08'),
            400,
            'VALIDATION_ERROR',
            ['from'],
        )
        self.assert_error(
            self.get('/workout-logs', **{'from': '2026-11-02', 'to': 'x'}),
            400,
            'VALIDATION_ERROR',
            ['to'],
        )
        self.assert_error(
            self.get('/workout-logs', **{'from': '2026-11-08', 'to': '2026-11-02'}),
            400,
            'VALIDATION_ERROR',
        )

    def test_list_only_days_with_activity_in_range(self) -> None:
        self.mark(MONDAY, self.monday_ids[0])
        self.post(f'/workout-logs/{WEDNESDAY}/finish')
        response = self.get(
            '/workout-logs',
            **{'from': '2026-11-03', 'to': '2026-11-08'},
        )
        self.assertEqual([log['date'] for log in response.json()], [WEDNESDAY])

    def test_regeneration_drops_marks_of_removed_exercises(self) -> None:
        kept_id, removed_id = self.monday_ids
        self.mark(MONDAY, kept_id)
        self.mark(MONDAY, removed_id)
        self.mark(WEDNESDAY, self.wednesday_ids[0])
        self.post(f'/workout-logs/{WEDNESDAY}/finish')

        def new_routine(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][0]['exercises'][1] = fake_exercise('Remo con mancuerna')
            data['days'][2]['exercises'] = [fake_exercise('Peso muerto')]
            return data

        FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = new_routine
        routine = self.generate_routine()
        new_monday = [
            exercise['id'] for exercise in day_of(routine, 'MONDAY')['exercises']
        ]
        self.assertEqual(new_monday[0], kept_id)
        self.assertNotIn(removed_id, new_monday)

        logs = {
            log['date']: log
            for log in self.get(
                '/workout-logs',
                **{'from': MONDAY, 'to': WEDNESDAY},
            ).json()
        }
        self.assertEqual(logs[MONDAY]['completedExerciseIds'], [kept_id])
        # A finished session is history and keeps its marks.
        self.assertEqual(
            logs[WEDNESDAY]['completedExerciseIds'],
            [self.wednesday_ids[0]],
        )

    def test_regeneration_deletes_a_log_left_empty(self) -> None:
        self.mark(MONDAY, self.monday_ids[1])

        def new_routine(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][0]['exercises'] = [fake_exercise('Burpees')]
            return data

        FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = new_routine
        self.generate_routine()
        self.assertEqual(
            self.get('/workout-logs', **{'from': MONDAY, 'to': MONDAY}).json(),
            [],
        )

    def test_accepted_alternative_drops_the_replaced_mark(self) -> None:
        self.mark(MONDAY, self.monday_ids[0])
        self.mark(MONDAY, self.monday_ids[1])
        proposal = self.post(
            f'/routine/exercises/{self.monday_ids[0]}/alternative',
            {'reason': 'PAIN'},
        ).json()
        self.post(
            f'/routine/exercises/{self.monday_ids[0]}/alternative/{proposal["proposalId"]}/accept',
        )
        log = self.get('/workout-logs', **{'from': MONDAY, 'to': MONDAY}).json()[0]
        self.assertEqual(log['completedExerciseIds'], [self.monday_ids[1]])


@time_machine.travel(utc(2026, 11, 3, 12), tick=False)
class NoRoutineTests(ApiTestCase):
    def test_no_active_routine(self) -> None:
        self.register()
        response = self.put(
            f'/workout-logs/{MONDAY}/exercises/ex_1',
            {'completed': True},
        )
        self.assert_error(response, 404, 'NO_ACTIVE_PLAN')
        self.assert_error(
            self.post(f'/workout-logs/{MONDAY}/finish'),
            404,
            'NO_ACTIVE_PLAN',
        )
