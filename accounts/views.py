from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import services
from accounts.serializers import (
    LoginSerializer,
    RegisterSerializer,
    me_json,
    session_json,
)


class RegisterView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user, key = services.register(
            name=data['name'],
            email=data['email'],
            password=data['password'],
            legal_version=data['acceptedLegalVersion'],
        )
        return Response(session_json(user, key), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, key = services.login(**serializer.validated_data)
        return Response(session_json(user, key))


class LogoutView(APIView):
    def post(self, request: Request) -> Response:
        if request.auth is not None:
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request: Request) -> Response:
        return Response(me_json(request.user))

    def delete(self, request: Request) -> Response:
        services.delete_account(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
