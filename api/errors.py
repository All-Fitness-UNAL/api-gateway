"""Contract error codes and the exception that carries them."""

from collections.abc import Sequence

from rest_framework import status
from rest_framework.exceptions import APIException

VALIDATION_ERROR = 'VALIDATION_ERROR'
FUTURE_DATE = 'FUTURE_DATE'
INVALID_DATE = 'INVALID_DATE'
INVALID_CREDENTIALS = 'INVALID_CREDENTIALS'
UNAUTHORIZED = 'UNAUTHORIZED'
NO_ACTIVE_PLAN = 'NO_ACTIVE_PLAN'
NOT_FOUND = 'NOT_FOUND'
EMAIL_TAKEN = 'EMAIL_TAKEN'
PROPOSAL_EXPIRED = 'PROPOSAL_EXPIRED'
AI_UNAVAILABLE = 'AI_UNAVAILABLE'
AI_TIMEOUT = 'AI_TIMEOUT'
INTERNAL_ERROR = 'INTERNAL_ERROR'

# Codes outside the contract, only for generic HTTP failures.
METHOD_NOT_ALLOWED = 'METHOD_NOT_ALLOWED'
UNSUPPORTED_MEDIA_TYPE = 'UNSUPPORTED_MEDIA_TYPE'
NOT_ACCEPTABLE = 'NOT_ACCEPTABLE'
FORBIDDEN = 'FORBIDDEN'
THROTTLED = 'THROTTLED'


def error_body(code: str, message: str, fields: Sequence[str] = ()) -> dict:
    return {'code': code, 'message': message, 'fields': list(fields)}


class ApiError(APIException):
    """An error answered with the contract body `{code, message, fields}`."""

    def __init__(
        self,
        http_status: int,
        code: str,
        message: str,
        fields: Sequence[str] = (),
    ) -> None:
        super().__init__(detail=message, code=code)
        self.status_code = http_status
        self.code = code
        self.message = message
        self.fields = list(fields)

    def body(self) -> dict:
        return error_body(self.code, self.message, self.fields)


def validation_error(message: str, fields: Sequence[str] = ()) -> ApiError:
    return ApiError(status.HTTP_400_BAD_REQUEST, VALIDATION_ERROR, message, fields)


def not_found(message: str = 'Resource not found') -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, NOT_FOUND, message)


def no_active_plan(message: str = 'There is no active plan') -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, NO_ACTIVE_PLAN, message)


def invalid_date(message: str) -> ApiError:
    return ApiError(status.HTTP_400_BAD_REQUEST, INVALID_DATE, message)


def proposal_expired(message: str = 'The proposal is no longer valid') -> ApiError:
    return ApiError(status.HTTP_409_CONFLICT, PROPOSAL_EXPIRED, message)
