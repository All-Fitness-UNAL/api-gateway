from accounts.models import AuthToken, User
from api.testing import API, PASSWORD, ApiTestCase
from plans.models import Diet, Exercise, Meal, Proposal, Routine
from profiles.models import Profile
from progress.models import WeightEntry, WorkoutLog

REGISTER = {
    'name': 'Laura Gómez',
    'email': 'laura@correo.com',
    'password': 'Secreta123',
    'acceptedLegalVersion': '2026-10',
}


class RegisterTests(ApiTestCase):
    def test_register_returns_session(self) -> None:
        response = self.post('/auth/register', REGISTER)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body['token'])
        self.assertTrue(body['user']['id'].startswith('u_'))
        self.assertEqual(body['user']['name'], 'Laura Gómez')
        self.assertEqual(body['user']['email'], 'laura@correo.com')
        self.assertIs(body['onboardingCompleted'], False)
        user = User.objects.get(public_id=body['user']['id'])
        self.assertEqual(user.accepted_legal_version, '2026-10')
        self.assertIsNotNone(user.accepted_legal_at)
        self.assertTrue(user.check_password('Secreta123'))

    def test_missing_fields(self) -> None:
        response = self.post('/auth/register', {})
        self.assert_error(
            response,
            400,
            'VALIDATION_ERROR',
            ['name', 'email', 'password', 'acceptedLegalVersion'],
        )

    def test_short_password_and_bad_email(self) -> None:
        response = self.post(
            '/auth/register',
            {**REGISTER, 'password': 'short12', 'email': 'not-an-email'},
        )
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['email', 'password'])

    def test_email_taken_case_insensitive(self) -> None:
        self.post('/auth/register', REGISTER)
        response = self.post(
            '/auth/register',
            {**REGISTER, 'email': 'LAURA@Correo.com'},
        )
        self.assert_error(response, 409, 'EMAIL_TAKEN')


class LoginTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.post('/auth/register', REGISTER)

    def test_login(self) -> None:
        response = self.post(
            '/auth/login',
            {'email': 'Laura@correo.com', 'password': PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {'token', 'user', 'onboardingCompleted'})
        self.assertIs(body['onboardingCompleted'], False)

    def test_wrong_password(self) -> None:
        response = self.post(
            '/auth/login',
            {'email': 'laura@correo.com', 'password': 'Otra1234'},
        )
        self.assert_error(response, 401, 'INVALID_CREDENTIALS')

    def test_unknown_email(self) -> None:
        response = self.post(
            '/auth/login',
            {'email': 'nadie@correo.com', 'password': PASSWORD},
        )
        self.assert_error(response, 401, 'INVALID_CREDENTIALS')

    def test_invalid_body(self) -> None:
        response = self.post('/auth/login', {'email': 'laura@correo.com'})
        self.assert_error(response, 400, 'VALIDATION_ERROR', ['password'])

    def test_login_ignores_a_bad_token(self) -> None:
        self.authenticate('bogus')
        response = self.post(
            '/auth/login',
            {'email': 'laura@correo.com', 'password': PASSWORD},
        )
        self.assertEqual(response.status_code, 200)


class MeTests(ApiTestCase):
    def test_me_reports_onboarding(self) -> None:
        self.register(email='ana@correo.com')
        response = self.get('/me')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['email'], 'ana@correo.com')
        self.assertIs(response.json()['onboardingCompleted'], False)
        self.onboard()
        self.assertIs(self.get('/me').json()['onboardingCompleted'], True)
        login = self.post(
            '/auth/login',
            {'email': 'ana@correo.com', 'password': PASSWORD},
        )
        self.assertIs(login.json()['onboardingCompleted'], True)

    def test_missing_token_is_401(self) -> None:
        response = self.get('/me')
        self.assert_error(response, 401, 'UNAUTHORIZED')
        self.assertEqual(response['WWW-Authenticate'], 'Bearer')

    def test_invalid_token_is_401(self) -> None:
        self.authenticate('not-a-token')
        self.assert_error(self.get('/me'), 401, 'UNAUTHORIZED')

    def test_other_scheme_is_401(self) -> None:
        token = self.register()
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        self.assert_error(self.get('/me'), 401, 'UNAUTHORIZED')

    def test_every_protected_endpoint_requires_a_token(self) -> None:
        requests = (
            ('post', '/auth/logout'),
            ('get', '/me'),
            ('delete', '/me'),
            ('get', '/profile'),
            ('put', '/profile'),
            ('get', '/routine'),
            ('post', '/routine/generate'),
            ('post', '/routine/exercises/ex_1/alternative'),
            ('post', '/routine/exercises/ex_1/alternative/p_1/accept'),
            ('get', '/workout-logs'),
            ('put', '/workout-logs/2026-11-02/exercises/ex_1'),
            ('post', '/workout-logs/2026-11-02/finish'),
            ('get', '/diet'),
            ('post', '/diet/generate'),
            ('post', '/diet/meals/m_1/alternative'),
            ('post', '/diet/meals/m_1/alternative/p_1/accept'),
            ('get', '/progress/weights'),
            ('put', '/progress/weights/2026-11-02'),
            ('get', '/progress/summary'),
        )
        for method, path in requests:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(
                    f'{API}{path}',
                    {},
                    format='json',
                )
                self.assert_error(response, 401, 'UNAUTHORIZED')


class LogoutTests(ApiTestCase):
    def test_logout_revokes_only_that_token(self) -> None:
        first = self.register(email='ana@correo.com')
        second = self.post(
            '/auth/login',
            {'email': 'ana@correo.com', 'password': PASSWORD},
        )
        second_token = second.json()['token']
        self.authenticate(first)
        response = self.post('/auth/logout')
        self.assertEqual(response.status_code, 204)
        self.assert_error(self.get('/me'), 401, 'UNAUTHORIZED')
        self.authenticate(second_token)
        self.assertEqual(self.get('/me').status_code, 200)


class DeleteAccountTests(ApiTestCase):
    def test_delete_removes_all_user_data(self) -> None:
        self.register()
        self.onboard()
        routine = self.generate_routine()
        diet = self.generate_diet()
        exercise_id = next(day for day in routine['days'] if day['exercises'])[
            'exercises'
        ][0]['id']
        self.post(
            f'/routine/exercises/{exercise_id}/alternative',
            {'reason': 'DISLIKE'},
        )
        meal_id = diet['days'][0]['meals'][0]['id']
        self.post(f'/diet/meals/{meal_id}/alternative', {'reason': 'DISLIKE'})
        WorkoutLog.objects.create(
            user=User.objects.get(),
            date='2026-01-01',
            session_finished=True,
        )
        other = User.objects.create_user('otra@correo.com', PASSWORD, name='Otra')

        response = self.delete('/me')

        self.assertEqual(response.status_code, 204)
        self.assertEqual(list(User.objects.all()), [other])
        for model in (
            AuthToken,
            Profile,
            WeightEntry,
            WorkoutLog,
            Routine,
            Exercise,
            Diet,
            Meal,
            Proposal,
        ):
            with self.subTest(model=model.__name__):
                self.assertFalse(model.objects.exists())
        self.assert_error(self.get('/me'), 401, 'UNAUTHORIZED')
