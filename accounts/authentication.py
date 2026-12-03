from rest_framework import exceptions
from rest_framework.authentication import TokenAuthentication

from accounts.models import AuthToken, User, hash_token_key


class BearerTokenAuthentication(TokenAuthentication):
    """`Authorization: Bearer <token>` against hashed Auth Tokens."""

    keyword = 'Bearer'
    model = AuthToken

    def authenticate_credentials(self, key: str) -> tuple[User, AuthToken]:
        token = (
            AuthToken.objects.select_related('user')
            .filter(key_hash=hash_token_key(key))
            .first()
        )
        if token is None or not token.user.is_active:
            raise exceptions.AuthenticationFailed('Invalid token.')
        return token.user, token
