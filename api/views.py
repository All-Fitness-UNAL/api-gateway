"""Django-level JSON error views, used outside DRF views."""

from django.http import HttpRequest, JsonResponse

from api import errors


def _error(code: str, message: str, status: int) -> JsonResponse:
    return JsonResponse(errors.error_body(code, message), status=status)


def not_found(*_args: object, **_kwargs: object) -> JsonResponse:
    """Handler for unknown routes (`handler404` and the API catch-all)."""
    return _error(errors.NOT_FOUND, 'Resource not found', 404)


def bad_request(*_args: object, **_kwargs: object) -> JsonResponse:
    return _error(errors.VALIDATION_ERROR, 'Bad request', 400)


def server_error(request: HttpRequest) -> JsonResponse:  # noqa: ARG001
    return _error(errors.INTERNAL_ERROR, 'Internal server error', 500)
