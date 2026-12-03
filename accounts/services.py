"""Account creation, login and deletion."""

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from accounts.models import AuthToken, User
from api import errors


def _email_taken() -> errors.ApiError:
    return errors.ApiError(
        status.HTTP_409_CONFLICT,
        errors.EMAIL_TAKEN,
        'Email already registered',
    )


def register(
    *,
    name: str,
    email: str,
    password: str,
    legal_version: str,
) -> tuple[User, str]:
    if User.objects.get_by_email(email) is not None:
        raise _email_taken()
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email,
                password,
                name=name.strip(),
                accepted_legal_version=legal_version.strip(),
                accepted_legal_at=timezone.now(),
            )
            _, key = AuthToken.objects.issue(user)
    except IntegrityError as exc:
        raise _email_taken() from exc
    return user, key


def login(*, email: str, password: str) -> tuple[User, str]:
    user = User.objects.get_by_email(email)
    if user is None or not user.is_active or not user.check_password(password):
        raise errors.ApiError(
            status.HTTP_401_UNAUTHORIZED,
            errors.INVALID_CREDENTIALS,
            'Invalid email or password',
        )
    _, key = AuthToken.objects.issue(user)
    return user, key


def delete_account(user: User) -> None:
    """Delete the User and, by cascade, every record they own and their tokens."""
    user.delete()
