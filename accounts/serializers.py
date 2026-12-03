from django.conf import settings
from rest_framework import serializers

from accounts.models import User


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(
        min_length=settings.PASSWORD_MIN_LENGTH,
        max_length=128,
        trim_whitespace=False,
    )
    acceptedLegalVersion = serializers.CharField(max_length=32)  # noqa: N815


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


def user_json(user: User) -> dict:
    return {'id': user.public_id, 'name': user.name, 'email': user.email}


def session_json(user: User, token: str) -> dict:
    return {
        'token': token,
        'user': user_json(user),
        'onboardingCompleted': user.onboarding_completed,
    }


def me_json(user: User) -> dict:
    return {'user': user_json(user), 'onboardingCompleted': user.onboarding_completed}
