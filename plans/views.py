from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from plans import selectors
from plans.serializers import (
    ExerciseAlternativeSerializer,
    GenerateSerializer,
    RecipeAlternativeSerializer,
    diet_json,
    exercise_json,
    recipe_json,
    routine_json,
)
from plans.services import diets, routines


def _validated(serializer_class: type, request: Request) -> dict:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class RoutineView(APIView):
    def get(self, request: Request) -> Response:
        return Response(routine_json(selectors.require_active_routine(request.user)))


class RoutineGenerateView(APIView):
    def post(self, request: Request) -> Response:
        data = _validated(GenerateSerializer, request)
        routine = routines.regenerate_routine(request.user, data.get('comment', ''))
        return Response(routine_json(routine))


class ExerciseAlternativeView(APIView):
    def post(self, request: Request, exercise_id: str) -> Response:
        data = _validated(ExerciseAlternativeSerializer, request)
        proposal = routines.propose_exercise_alternative(
            request.user,
            exercise_id,
            data['reason'],
            data.get('comment', ''),
        )
        return Response(
            {
                'proposalId': proposal.public_id,
                'exercise': exercise_json(proposal.payload),
            },
        )


class ExerciseAlternativeAcceptView(APIView):
    def post(self, request: Request, exercise_id: str, proposal_id: str) -> Response:
        routine = routines.accept_exercise_alternative(
            request.user,
            exercise_id,
            proposal_id,
        )
        return Response(routine_json(routine))


class DietView(APIView):
    def get(self, request: Request) -> Response:
        return Response(diet_json(selectors.require_active_diet(request.user)))


class DietGenerateView(APIView):
    def post(self, request: Request) -> Response:
        data = _validated(GenerateSerializer, request)
        diet = diets.regenerate_diet(request.user, data.get('comment', ''))
        return Response(diet_json(diet))


class RecipeAlternativeView(APIView):
    def post(self, request: Request, meal_id: str) -> Response:
        data = _validated(RecipeAlternativeSerializer, request)
        proposal = diets.propose_recipe_alternative(
            request.user,
            meal_id,
            data['reason'],
            data.get('comment', ''),
        )
        return Response(
            {'proposalId': proposal.public_id, 'recipe': recipe_json(proposal.payload)},
        )


class RecipeAlternativeAcceptView(APIView):
    def post(self, request: Request, meal_id: str, proposal_id: str) -> Response:
        diet = diets.accept_recipe_alternative(request.user, meal_id, proposal_id)
        return Response(diet_json(diet))
