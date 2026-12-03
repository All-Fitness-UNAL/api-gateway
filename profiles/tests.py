from api.testing import PROFILE, ApiTestCase
from generation.fake import FakeGenerationClient


class ProfileTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()

    def test_get_before_onboarding_is_404(self) -> None:
        self.assert_error(self.get('/profile'), 404, 'NOT_FOUND')

    def test_put_creates_and_get_returns_it(self) -> None:
        response = self.put('/profile', PROFILE)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {**PROFILE, 'currentWeightKg': None})
        self.assertEqual(self.get('/profile').json(), response.json())

    def test_current_weight_is_the_latest_entry_and_read_only(self) -> None:
        self.put('/progress/weights/2026-01-01', {'weightKg': 70})
        self.put('/progress/weights/2026-02-01', {'weightKg': 68.5})
        response = self.put('/profile', {**PROFILE, 'currentWeightKg': 99.9})
        self.assertEqual(response.json()['currentWeightKg'], 68.5)
        self.assertEqual(self.get('/profile').json()['currentWeightKg'], 68.5)

    def test_put_is_idempotent_full_replace(self) -> None:
        self.put('/profile', PROFILE)
        changed = {
            **PROFILE,
            'age': 30,
            'injuries': None,
            'allergies': [],
            'dislikedFoods': '',
        }
        del changed['otherAllergy']
        first = self.put('/profile', changed)
        second = self.put('/profile', changed)
        self.assertEqual(first.json(), second.json())
        body = second.json()
        self.assertEqual(body['age'], 30)
        self.assertIsNone(body['injuries'])
        self.assertIsNone(body['otherAllergy'])
        self.assertIsNone(body['dislikedFoods'])
        self.assertEqual(body['allergies'], [])

    def test_sets_are_deduplicated(self) -> None:
        body = self.put(
            '/profile',
            {
                **PROFILE,
                'equipment': ['BENCH', 'BENCH', 'BARBELL'],
                'allergies': ['SOY', 'SOY'],
            },
        ).json()
        self.assertEqual(body['equipment'], ['BENCH', 'BARBELL'])
        self.assertEqual(body['allergies'], ['SOY'])

    def test_other_allergy_dropped_without_other(self) -> None:
        body = self.put('/profile', {**PROFILE, 'allergies': ['SOY']}).json()
        self.assertIsNone(body['otherAllergy'])

    def test_put_does_not_regenerate_plans(self) -> None:
        self.onboard()
        self.generate_routine()
        FakeGenerationClient.tasks.clear()
        self.put('/profile', {**PROFILE, 'daysPerWeek': 5})
        self.assertEqual(FakeGenerationClient.tasks, [])
        self.assertEqual(self.get('/routine').json()['version'], 1)

    def test_validation(self) -> None:
        cases = {
            'age': (15, 101, '28', 28.5, True, None),
            'heightCm': (99, 251),
            'daysPerWeek': (0, 8),
            'sessionMinutes': (14, 121),
            'mealsPerDay': (2, 6),
            'sex': ('female', 'OTHER', None),
            'goal': ('lose_fat',),
            'level': ('EXPERT',),
            'location': ('PARK',),
            'dietType': ('KETO',),
            'equipment': ([], ['ROPE'], 'BENCH'),
            'allergies': (['NUTS'],),
            'injuries': ('x' * 301,),
            'dislikedFoods': ('x' * 301,),
            'otherAllergy': ('x' * 101, '', None),
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    response = self.put('/profile', {**PROFILE, field: value})
                    self.assert_error(response, 400, 'VALIDATION_ERROR', [field])

    def test_missing_required_field(self) -> None:
        body = dict(PROFILE)
        del body['goal'], body['equipment']
        self.assert_error(
            self.put('/profile', body),
            400,
            'VALIDATION_ERROR',
            ['goal', 'equipment'],
        )

    def test_boundaries_are_accepted(self) -> None:
        body = {
            **PROFILE,
            'age': 16,
            'heightCm': 250,
            'daysPerWeek': 7,
            'sessionMinutes': 15,
            'mealsPerDay': 5,
            'injuries': 'x' * 300,
            'otherAllergy': 'y' * 100,
        }
        self.assertEqual(self.put('/profile', body).status_code, 200)
