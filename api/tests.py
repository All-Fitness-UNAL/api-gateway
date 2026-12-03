from unittest import mock

from django.test import override_settings

from api.testing import API, ApiTestCase


class ErrorBodyTests(ApiTestCase):
    def test_unknown_api_route(self) -> None:
        self.register()
        response = self.get('/nothing/here')
        self.assert_error(response, 404, 'NOT_FOUND', [])

    @override_settings(DEBUG=True)
    def test_unknown_api_route_with_debug(self) -> None:
        response = self.client.get(f'{API}/nothing')
        self.assert_error(response, 404, 'NOT_FOUND')

    def test_unknown_route_outside_the_api(self) -> None:
        response = self.client.get('/nothing')
        self.assert_error(response, 404, 'NOT_FOUND')

    def test_trailing_slash_is_unknown(self) -> None:
        self.register()
        self.assert_error(self.get('/me/'), 404, 'NOT_FOUND')

    def test_method_not_allowed(self) -> None:
        self.register()
        response = self.client.patch(f'{API}/me', {}, format='json')
        self.assert_error(response, 405, 'METHOD_NOT_ALLOWED')

    def test_malformed_json(self) -> None:
        response = self.client.post(
            f'{API}/auth/login',
            '{"email": ',
            content_type='application/json',
        )
        self.assert_error(response, 400, 'VALIDATION_ERROR')

    def test_non_object_body(self) -> None:
        response = self.post('/auth/login', ['a'])
        self.assert_error(response, 400, 'VALIDATION_ERROR', [])

    def test_unexpected_error_is_internal_error(self) -> None:
        self.register()
        with (
            mock.patch('accounts.views.me_json', side_effect=RuntimeError('boom')),
            self.assertLogs('api', level='ERROR'),
        ):
            response = self.get('/me')
        self.assert_error(response, 500, 'INTERNAL_ERROR')
