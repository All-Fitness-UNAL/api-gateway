"""Shared helpers for the API tests."""

import datetime as dt
import itertools

from django.test import override_settings
from rest_framework.response import Response
from rest_framework.test import APITestCase

from generation.fake import FakeGenerationClient

API = '/api/v1'
PASSWORD = 'Secreta123'  # noqa: S105

PROFILE = {
    'age': 28,
    'sex': 'FEMALE',
    'heightCm': 165,
    'goal': 'GAIN_MUSCLE',
    'level': 'BEGINNER',
    'daysPerWeek': 3,
    'sessionMinutes': 45,
    'location': 'GYM',
    'equipment': ['DUMBBELLS', 'BARBELL', 'BENCH', 'GYM_MACHINES'],
    'injuries': 'Molestia leve en rodilla derecha',
    'dietType': 'OMNIVORE',
    'allergies': ['LACTOSE', 'OTHER'],
    'otherAllergy': 'Kiwi',
    'dislikedFoods': 'Hígado, berenjena',
    'mealsPerDay': 4,
}

_emails = itertools.count(1)


def utc(*args: int) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.UTC)


@override_settings(
    GENERATION_CLIENT='generation.fake.FakeGenerationClient',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class ApiTestCase(APITestCase):
    """APITestCase with the fake GenerationClient and contract helpers."""

    def setUp(self) -> None:
        super().setUp()
        FakeGenerationClient.reset()
        self.addCleanup(FakeGenerationClient.reset)

    # Requests

    def get(self, path: str, **params: str) -> Response:
        return self.client.get(f'{API}{path}', params)

    def post(self, path: str, body: object = None) -> Response:
        return self.client.post(f'{API}{path}', body, format='json')

    def put(self, path: str, body: object) -> Response:
        return self.client.put(f'{API}{path}', body, format='json')

    def delete(self, path: str) -> Response:
        return self.client.delete(f'{API}{path}')

    # Assertions

    def assert_error(
        self,
        response: Response,
        http_status: int,
        code: str,
        fields: list[str] | None = None,
    ) -> None:
        self.assertEqual(response.status_code, http_status, response.content)
        body = response.json()
        self.assertEqual(body['code'], code)
        self.assertIsInstance(body['message'], str)
        if fields is not None:
            self.assertEqual(sorted(body['fields']), sorted(fields))

    # Setup steps

    def register(self, email: str | None = None) -> str:
        """Register a User, authenticate the client as them and return the token."""
        response = self.client.post(
            f'{API}/auth/register',
            {
                'name': 'Laura Gómez',
                'email': email or f'user{next(_emails)}@correo.com',
                'password': PASSWORD,
                'acceptedLegalVersion': '2026-10',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        token = response.json()['token']
        self.authenticate(token)
        return token

    def authenticate(self, token: str | None) -> None:
        if token is None:
            self.client.credentials()
        else:
            self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def onboard(self, weight_kg: float = 62.5, **profile: object) -> None:
        """Save the Profile and a Weight Entry for the server's today."""
        response = self.put('/profile', {**PROFILE, **profile})
        self.assertEqual(response.status_code, 200, response.content)
        today = dt.datetime.now(dt.UTC).date().isoformat()
        response = self.put(f'/progress/weights/{today}', {'weightKg': weight_kg})
        self.assertEqual(response.status_code, 200, response.content)

    def generate_routine(self, body: object = None) -> dict:
        response = self.post('/routine/generate', body or {})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def generate_diet(self, body: object = None) -> dict:
        response = self.post('/diet/generate', body or {})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()


def day_of(plan: dict, name: str) -> dict:
    return next(day for day in plan['days'] if day['dayOfWeek'] == name)
