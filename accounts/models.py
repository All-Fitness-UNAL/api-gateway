from __future__ import annotations

import hashlib
import secrets

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from api.ids import PUBLIC_ID_LENGTH, new_user_id


class UserManager(BaseUserManager):
    use_in_migrations = True

    def get_by_email(self, email: str) -> User | None:
        return self.filter(email__iexact=email.strip()).first()

    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra: object,
    ) -> User:
        if not email:
            raise ValueError('The email must be set')
        user = self.model(email=self.normalize_email(email.strip()), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        **extra: object,
    ) -> User:
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """A person with an account, identified by email."""

    public_id = models.CharField(
        max_length=PUBLIC_ID_LENGTH,
        unique=True,
        default=new_user_id,
        editable=False,
    )
    email = models.EmailField(max_length=254, unique=True)
    name = models.CharField(max_length=150)
    accepted_legal_version = models.CharField(max_length=32, blank=True)
    accepted_legal_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS = ('name',)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                Lower('email'),
                name='accounts_user_email_ci_unique',
            ),
        )

    def __str__(self) -> str:
        return self.email

    @property
    def onboarding_completed(self) -> bool:
        return hasattr(self, 'profile')


def hash_token_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class AuthTokenManager(models.Manager):
    def issue(self, user: User) -> tuple[AuthToken, str]:
        """Create a token for `user` and return it with its raw key (shown once)."""
        key = secrets.token_urlsafe(32)
        token = self.create(user=user, key_hash=hash_token_key(key))
        return token, key


class AuthToken(models.Model):
    """The opaque credential a User presents on every request; one per login."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='auth_tokens')
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    objects = AuthTokenManager()

    def __str__(self) -> str:
        return f'Auth Token of {self.user}'
