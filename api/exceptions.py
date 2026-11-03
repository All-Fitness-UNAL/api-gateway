"""DRF exception handler that renders every error with the contract body."""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import set_rollback

from api import errors

logger = logging.getLogger('api')

_GENERIC_CODES = {
    status.HTTP_403_FORBIDDEN: errors.FORBIDDEN,
    status.HTTP_404_NOT_FOUND: errors.NOT_FOUND,
    status.HTTP_405_METHOD_NOT_ALLOWED: errors.METHOD_NOT_ALLOWED,
    status.HTTP_406_NOT_ACCEPTABLE: errors.NOT_ACCEPTABLE,
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: errors.UNSUPPORTED_MEDIA_TYPE,
    status.HTTP_429_TOO_MANY_REQUESTS: errors.THROTTLED,
}


def _first_message(detail: object) -> str:
    if isinstance(detail, dict):
        for key, value in detail.items():
            message = _first_message(value)
            if key == api_settings.NON_FIELD_ERRORS_KEY:
                return message
            return f'{key}: {message}'
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    return str(detail)


def _validation_fields(detail: object) -> list[str]:
    if not isinstance(detail, dict):
        return []
    return [str(key) for key in detail if key != api_settings.NON_FIELD_ERRORS_KEY]


def _from_drf(exc: exceptions.APIException) -> errors.ApiError:
    if isinstance(exc, exceptions.ValidationError):
        return errors.validation_error(
            _first_message(exc.detail),
            _validation_fields(exc.detail),
        )
    if isinstance(exc, exceptions.ParseError):
        return errors.validation_error(str(exc.detail))
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return errors.ApiError(
            status.HTTP_401_UNAUTHORIZED,
            errors.UNAUTHORIZED,
            str(exc.detail),
        )
    code = _GENERIC_CODES.get(exc.status_code, errors.INTERNAL_ERROR)
    return errors.ApiError(exc.status_code, code, str(exc.detail))


def _to_api_error(exc: Exception) -> errors.ApiError:
    if isinstance(exc, errors.ApiError):
        return exc
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    if isinstance(exc, exceptions.APIException):
        return _from_drf(exc)
    logger.error('Unhandled API error', exc_info=exc)
    return errors.ApiError(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        errors.INTERNAL_ERROR,
        'Internal server error',
    )


def exception_handler(exc: Exception, context: dict) -> Response:  # noqa: ARG001
    api_error = _to_api_error(exc)
    headers = {}
    if api_error.status_code == status.HTTP_401_UNAUTHORIZED:
        headers['WWW-Authenticate'] = 'Bearer'
    retry_after = getattr(exc, 'wait', None)
    if retry_after is not None:
        headers['Retry-After'] = str(int(retry_after))
    set_rollback()
    return Response(api_error.body(), status=api_error.status_code, headers=headers)
