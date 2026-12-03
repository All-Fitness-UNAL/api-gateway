from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api import errors
from profiles import services
from profiles.serializers import ProfileSerializer, profile_json
from progress.services.weights import latest_weight_kg


class ProfileView(APIView):
    def get(self, request: Request) -> Response:
        profile = services.get_profile(request.user)
        if profile is None:
            raise errors.not_found('The profile does not exist yet')
        return Response(profile_json(profile, latest_weight_kg(request.user)))

    def put(self, request: Request) -> Response:
        serializer = ProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.save_profile(request.user, serializer.to_model_fields())
        return Response(profile_json(profile, latest_weight_kg(request.user)))
