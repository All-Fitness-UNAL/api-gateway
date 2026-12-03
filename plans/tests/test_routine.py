import datetime as dt

import time_machine

from api.dates import DAY_NAMES
from api.testing import PROFILE, ApiTestCase, day_of, utc
from generation import client
from generation.fake import FakeGenerationClient, fake_exercise, fake_weekly_routine
from plans.models import Exercise, Proposal, Routine
from plans.services.routines import normalize_name

NOW = utc(2026, 11, 3, 12)


def first_exercise(routine: dict, day: str = 'MONDAY') -> dict:
    return day_of(routine, day)['exercises'][0]


@time_machine.travel(NOW, tick=False)
class RoutineGenerationTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()

    def test_no_active_routine(self) -> None:
        self.assert_error(self.get('/routine'), 404, 'NO_ACTIVE_PLAN')

    def test_generate_requires_profile_and_weight(self) -> None:
        self.assert_error(
            self.post('/routine/generate', {}),
            400,
            'VALIDATION_ERROR',
            ['profile'],
        )
        self.put('/profile', PROFILE)
        self.assert_error(
            self.post('/routine/generate', {}),
            400,
            'VALIDATION_ERROR',
            ['currentWeightKg'],
        )
        self.assertEqual(FakeGenerationClient.tasks, [])

    def test_generate_and_get(self) -> None:
        self.onboard(weight_kg=62.5)
        self.put('/progress/weights/2026-01-01', {'weightKg': 70})
        routine = self.generate_routine(
            {'comment': 'Prefiero más ejercicios de pierna'},
        )

        self.assertTrue(routine['id'].startswith('r_'))
        self.assertEqual(routine['version'], 1)
        self.assertEqual(routine['updatedAt'], '2026-11-03T12:00:00Z')
        self.assertEqual([day['dayOfWeek'] for day in routine['days']], list(DAY_NAMES))
        self.assertEqual(sum(day['type'] == 'TRAINING' for day in routine['days']), 3)
        rest = day_of(routine, 'TUESDAY')
        self.assertEqual(
            rest,
            {'dayOfWeek': 'TUESDAY', 'type': 'REST', 'title': None, 'exercises': []},
        )
        exercise = first_exercise(routine)
        self.assertTrue(exercise['id'].startswith('ex_'))
        self.assertEqual(
            set(exercise),
            {
                'id',
                'name',
                'muscleGroup',
                'sets',
                'reps',
                'durationSeconds',
                'restSeconds',
                'suggestedWeightKg',
                'instructions',
                'imageUrl',
            },
        )
        self.assertEqual(self.get('/routine').json(), routine)

        (task,) = FakeGenerationClient.tasks
        self.assertEqual(task.request_type, 'GENERATE_WEEKLY_ROUTINE')
        self.assertEqual(
            task.parameters,
            {'language': 'es-CO', 'comment': 'Prefiero más ejercicios de pierna'},
        )
        self.assertEqual(
            task.available_equipment,
            ['DUMBBELLS', 'BARBELL', 'BENCH', 'GYM_MACHINES'],
        )
        profile = task.user_profile
        self.assertTrue(profile['user_id'].startswith('u_'))
        self.assertEqual(profile['time_availability'], 45)
        self.assertEqual(profile['experience_level'], 'BEGINNER')
        self.assertEqual(profile['height'], 165.0)
        self.assertEqual(
            profile['weight'],
            62.5,
        )  # the latest entry, not the newest written
        self.assertEqual(profile['days_per_week'], 3)
        self.assertEqual(profile['other_allergy'], 'Kiwi')
        payload = task.to_payload(NOW)
        self.assertEqual(payload['created_at'], '2026-11-03T12:00:00Z')
        self.assertEqual(payload['request_id'], task.request_id)

    def test_body_may_be_empty(self) -> None:
        self.onboard()
        self.assertEqual(self.client.post('/api/v1/routine/generate').status_code, 200)
        self.assertEqual(
            self.post('/routine/generate', {'comment': None}).status_code,
            200,
        )
        self.assertNotIn('comment', FakeGenerationClient.tasks[-1].parameters)

    def test_comment_too_long(self) -> None:
        self.onboard()
        response = self.post('/routine/generate', {'comment': 'x' * 301})
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['comment'])

    def test_regeneration_supersedes_the_active_routine(self) -> None:
        self.onboard()
        old = self.generate_routine()
        with time_machine.travel(NOW + dt.timedelta(hours=1), tick=False):
            new = self.generate_routine()
        self.assertNotEqual(new['id'], old['id'])
        self.assertEqual(new['version'], 1)
        self.assertEqual(self.get('/routine').json()['id'], new['id'])
        previous = Routine.objects.get(public_id=old['id'])
        self.assertEqual(previous.superseded_at, NOW + dt.timedelta(hours=1))
        self.assertEqual(Routine.objects.active().count(), 1)

    def test_errors_keep_the_active_routine(self) -> None:
        self.onboard()
        routine = self.generate_routine()
        cases = (
            (
                client.GenerationFailedError('PROMPT_INJECTION_DETECTED'),
                400,
                'VALIDATION_ERROR',
                ['comment'],
            ),
            (
                client.GenerationFailedError('LLM_API_ERROR'),
                502,
                'AI_UNAVAILABLE',
                None,
            ),
            (
                client.GenerationFailedError('SCHEMA_VALIDATION_FAILED'),
                502,
                'AI_UNAVAILABLE',
                None,
            ),
            (client.GenerationUnavailableError('down'), 503, 'AI_UNAVAILABLE', None),
            (client.GenerationTimeoutError('late'), 504, 'AI_TIMEOUT', None),
        )
        for error, http_status, code, fields in cases:
            with self.subTest(error=error):
                FakeGenerationClient.error = error
                self.assert_error(
                    self.post('/routine/generate', {'comment': 'hola'}),
                    http_status,
                    code,
                    fields,
                )
                self.assertEqual(self.get('/routine').json(), routine)

    def test_invalid_results_are_rejected(self) -> None:
        self.onboard()
        routine = self.generate_routine()

        def six_days(task: client.GenerationTask) -> dict:
            return {'days': fake_weekly_routine(task)['days'][:6]}

        def wrong_training_count(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][1] = {**data['days'][0], 'day_of_week': 'TUESDAY'}
            return data

        def reps_and_duration(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][0]['exercises'][0]['duration_seconds'] = 30
            return data

        for responder in (
            six_days,
            wrong_training_count,
            reps_and_duration,
            lambda _: {'nope': 1},
        ):
            with self.subTest(responder=responder):
                FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = responder
                self.assert_error(
                    self.post('/routine/generate', {}),
                    502,
                    'AI_UNAVAILABLE',
                )
                self.assertEqual(self.get('/routine').json(), routine)


@time_machine.travel(NOW, tick=False)
class ExerciseIdStabilityTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()
        self.onboard()

    def test_normalize_name(self) -> None:
        self.assertEqual(
            normalize_name('  Press de BANCA con mancuérnas '),
            'press de banca con mancuernas',
        )
        self.assertEqual(normalize_name('Elevación'), normalize_name('ELEVACION'))

    def test_ids_are_reused_by_day_and_name(self) -> None:
        def first(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][0]['exercises'] = [
                fake_exercise('Press de banca'),
                fake_exercise('Plancha', timed=True),
            ]
            data['days'][2]['exercises'] = [fake_exercise('Sentadilla')]
            return data

        def second(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            data['days'][0]['exercises'] = [
                fake_exercise('PRESS DE BANCÁ '),
                fake_exercise('Press de banca'),
                fake_exercise('Remo'),
            ]
            data['days'][2]['exercises'] = [fake_exercise('Plancha', timed=True)]
            return data

        FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = first
        old = self.generate_routine()
        FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = second
        new = self.generate_routine()

        old_monday = [exercise['id'] for exercise in day_of(old, 'MONDAY')['exercises']]
        new_monday = [exercise['id'] for exercise in day_of(new, 'MONDAY')['exercises']]
        self.assertEqual(new_monday[0], old_monday[0])
        self.assertNotIn(new_monday[1], old_monday)  # a duplicate name gets a new id
        self.assertNotIn(new_monday[2], old_monday)
        # Same name on another day is a different exercise.
        self.assertNotEqual(first_exercise(new, 'WEDNESDAY')['id'], old_monday[1])
        all_ids = [
            exercise['id'] for day in new['days'] for exercise in day['exercises']
        ]
        self.assertEqual(len(all_ids), len(set(all_ids)))


@time_machine.travel(NOW, tick=False)
class ExerciseAlternativeTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()
        self.onboard()
        self.routine = self.generate_routine()
        self.exercise = first_exercise(self.routine)

    def propose(self, exercise_id: str | None = None, body: dict | None = None) -> dict:
        exercise_id = exercise_id or self.exercise['id']
        response = self.post(
            f'/routine/exercises/{exercise_id}/alternative',
            body
            or {'reason': 'NO_EQUIPMENT', 'comment': 'Solo tengo bandas elásticas'},
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def accept(self, proposal_id: str, exercise_id: str | None = None) -> object:
        exercise_id = exercise_id or self.exercise['id']
        return self.post(
            f'/routine/exercises/{exercise_id}/alternative/{proposal_id}/accept',
        )

    def test_proposal(self) -> None:
        proposal = self.propose()
        self.assertTrue(proposal['proposalId'].startswith('p_'))
        self.assertTrue(proposal['exercise']['id'].startswith('ex_'))
        self.assertNotEqual(proposal['exercise']['id'], self.exercise['id'])
        self.assertEqual(
            proposal['exercise']['name'],
            f'{self.exercise["name"]} alternativa',
        )
        self.assertIsNone(proposal['exercise']['imageUrl'])
        # The Active Routine does not change until the Proposal is accepted.
        self.assertEqual(self.get('/routine').json(), self.routine)

        task = FakeGenerationClient.tasks[-1]
        self.assertEqual(task.request_type, 'GENERATE_EXERCISE_ALTERNATIVE')
        monday = day_of(self.routine, 'MONDAY')
        self.assertEqual(task.parameters['reason'], 'NO_EQUIPMENT')
        self.assertEqual(task.parameters['comment'], 'Solo tengo bandas elásticas')
        self.assertEqual(task.parameters['language'], 'es-CO')
        self.assertEqual(task.parameters['day_title'], monday['title'])
        self.assertEqual(
            task.parameters['current_exercise']['name'],
            self.exercise['name'],
        )
        self.assertEqual(
            task.parameters['current_exercise']['muscle_group'],
            self.exercise['muscleGroup'],
        )
        self.assertEqual(
            task.parameters['other_exercises_today'],
            [monday['exercises'][1]['name']],
        )

    def test_proposal_validation(self) -> None:
        url = f'/routine/exercises/{self.exercise["id"]}/alternative'
        self.assert_error(self.post(url, {}), 400, 'VALIDATION_ERROR', ['reason'])
        self.assert_error(
            self.post(url, {'reason': 'NO_INGREDIENTS'}),
            400,
            'VALIDATION_ERROR',
            ['reason'],
        )
        self.assert_error(
            self.post(url, {'reason': 'PAIN', 'comment': 'x' * 301}),
            400,
            'VALIDATION_ERROR',
            ['comment'],
        )
        self.assert_error(
            self.post('/routine/exercises/ex_nope/alternative', {'reason': 'PAIN'}),
            404,
            'NOT_FOUND',
        )

    def test_alternative_with_the_same_name_is_rejected(self) -> None:
        FakeGenerationClient.responders[client.EXERCISE_ALTERNATIVE] = lambda task: {
            'exercise': fake_exercise(
                task.parameters['current_exercise']['name'].upper(),
            ),
        }
        response = self.post(
            f'/routine/exercises/{self.exercise["id"]}/alternative',
            {'reason': 'DISLIKE'},
        )
        self.assert_error(response, 502, 'AI_UNAVAILABLE')
        self.assertFalse(Proposal.objects.exists())

    def test_accept_replaces_the_exercise_and_bumps_version(self) -> None:
        proposal = self.propose()
        with time_machine.travel(NOW + dt.timedelta(hours=2), tick=False):
            response = self.accept(proposal['proposalId'])
        self.assertEqual(response.status_code, 200)
        routine = response.json()
        self.assertEqual(routine['id'], self.routine['id'])
        self.assertEqual(routine['version'], 2)
        self.assertEqual(routine['updatedAt'], '2026-11-03T14:00:00Z')
        self.assertEqual(first_exercise(routine), proposal['exercise'])
        self.assertEqual(
            day_of(routine, 'MONDAY')['exercises'][1],
            day_of(self.routine, 'MONDAY')['exercises'][1],
        )
        self.assertEqual(self.get('/routine').json(), routine)

    def test_accept_twice_is_expired(self) -> None:
        proposal = self.propose()
        self.assertEqual(self.accept(proposal['proposalId']).status_code, 200)
        new_id = proposal['exercise']['id']
        self.assert_error(
            self.accept(proposal['proposalId'], new_id),
            409,
            'PROPOSAL_EXPIRED',
        )
        self.assert_error(self.accept(proposal['proposalId']), 409, 'PROPOSAL_EXPIRED')

    def test_accepting_one_expires_the_others_of_the_plan(self) -> None:
        other_exercise = first_exercise(self.routine, 'WEDNESDAY')
        first = self.propose()
        second = self.propose(other_exercise['id'])
        self.assertEqual(self.accept(first['proposalId']).status_code, 200)
        self.assert_error(
            self.accept(second['proposalId'], other_exercise['id']),
            409,
            'PROPOSAL_EXPIRED',
        )

    def test_expires_after_24_hours(self) -> None:
        proposal = self.propose()
        with time_machine.travel(NOW + dt.timedelta(hours=24, seconds=1), tick=False):
            self.assert_error(
                self.accept(proposal['proposalId']),
                409,
                'PROPOSAL_EXPIRED',
            )
        with time_machine.travel(NOW + dt.timedelta(hours=24), tick=False):
            self.assertEqual(self.accept(proposal['proposalId']).status_code, 200)

    def test_expires_when_the_plan_is_regenerated(self) -> None:
        proposal = self.propose()
        self.generate_routine()  # same exercise names and days: ids are reused
        self.assertEqual(
            first_exercise(self.get('/routine').json())['id'],
            self.exercise['id'],
        )
        self.assert_error(self.accept(proposal['proposalId']), 409, 'PROPOSAL_EXPIRED')

    def test_expires_when_the_version_changed(self) -> None:
        proposal = self.propose()
        Routine.objects.filter(public_id=self.routine['id']).update(version=5)
        self.assert_error(self.accept(proposal['proposalId']), 409, 'PROPOSAL_EXPIRED')

    def test_expires_when_the_target_no_longer_exists(self) -> None:
        proposal = self.propose()
        Exercise.objects.filter(public_id=self.exercise['id']).delete()
        self.assert_error(self.accept(proposal['proposalId']), 409, 'PROPOSAL_EXPIRED')

    def test_proposal_must_match_the_url(self) -> None:
        proposal = self.propose()
        other = first_exercise(self.routine, 'WEDNESDAY')['id']
        self.assert_error(
            self.accept(proposal['proposalId'], other),
            409,
            'PROPOSAL_EXPIRED',
        )
        self.assert_error(self.accept('p_unknown'), 409, 'PROPOSAL_EXPIRED')

    def test_proposal_of_another_user(self) -> None:
        proposal = self.propose()
        self.register()
        self.onboard()
        self.generate_routine()
        self.assert_error(self.accept(proposal['proposalId']), 409, 'PROPOSAL_EXPIRED')

    def test_ai_errors(self) -> None:
        FakeGenerationClient.error = client.GenerationTimeoutError('late')
        response = self.post(
            f'/routine/exercises/{self.exercise["id"]}/alternative',
            {'reason': 'TOO_HARD'},
        )
        self.assert_error(response, 504, 'AI_TIMEOUT')

    def test_no_active_routine(self) -> None:
        self.register()
        self.onboard()
        response = self.post('/routine/exercises/ex_1/alternative', {'reason': 'PAIN'})
        self.assert_error(response, 404, 'NO_ACTIVE_PLAN')
        self.assert_error(self.accept('p_1', 'ex_1'), 409, 'PROPOSAL_EXPIRED')
