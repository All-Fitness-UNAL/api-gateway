import time_machine

from api.testing import ApiTestCase, utc


@time_machine.travel(utc(2026, 11, 3, 23, 30), tick=False)
class WeightTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.register()

    def test_empty_history(self) -> None:
        response = self.get('/progress/weights')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_upsert_and_history_newest_first(self) -> None:
        first = self.put('/progress/weights/2026-10-14', {'weightKg': 78.2})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), {'date': '2026-10-14', 'weightKg': 78.2})
        self.put('/progress/weights/2026-09-01', {'weightKg': 80})
        self.put('/progress/weights/2026-10-28', {'weightKg': 77.0})
        updated = self.put('/progress/weights/2026-10-28', {'weightKg': 77.5})
        self.assertEqual(updated.json(), {'date': '2026-10-28', 'weightKg': 77.5})
        self.assertEqual(
            self.get('/progress/weights').json(),
            [
                {'date': '2026-10-28', 'weightKg': 77.5},
                {'date': '2026-10-14', 'weightKg': 78.2},
                {'date': '2026-09-01', 'weightKg': 80.0},
            ],
        )

    def test_weight_validation(self) -> None:
        for value in (77.55, 29.9, 300.1, '77.5', None, True):
            with self.subTest(value=value):
                response = self.put('/progress/weights/2026-11-01', {'weightKg': value})
                self.assert_error(response, 400, 'VALIDATION_ERROR', ['weightKg'])
        for value in (30, 300, 300.0, 62.5):
            with self.subTest(value=value):
                self.assertEqual(
                    self.put(
                        '/progress/weights/2026-11-01',
                        {'weightKg': value},
                    ).status_code,
                    200,
                )

    def test_future_date(self) -> None:
        # Server date is 2026-11-03: up to 2026-11-04 can be the device's Today.
        self.assertEqual(
            self.put('/progress/weights/2026-11-04', {'weightKg': 70}).status_code,
            200,
        )
        response = self.put('/progress/weights/2026-11-05', {'weightKg': 70})
        self.assert_error(response, 400, 'FUTURE_DATE')

    def test_bad_date(self) -> None:
        for value in ('2026-13-01', '20261101', 'today', '2026-11-1'):
            with self.subTest(value=value):
                response = self.put(f'/progress/weights/{value}', {'weightKg': 70})
                self.assert_error(response, 400, 'VALIDATION_ERROR', ['date'])
