from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api.dates import parse_iso_date
from progress.serializers import ExerciseMarkSerializer, WeightSerializer
from progress.services import summary, weights, workouts


class WeightListView(APIView):
    def get(self, request: Request) -> Response:
        return Response(
            [
                weights.weight_json(entry)
                for entry in weights.list_weights(request.user)
            ],
        )


class WeightView(APIView):
    def put(self, request: Request, date: str) -> Response:
        day = parse_iso_date(date, 'date')
        serializer = WeightSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = weights.save_weight(
            request.user,
            day,
            serializer.validated_data['weightKg'],
        )
        return Response(weights.weight_json(entry))


class TrainingSummaryView(APIView):
    def get(self, request: Request) -> Response:
        week_start = parse_iso_date(request.query_params.get('weekStart'), 'weekStart')
        return Response(summary.training_summary(request.user, week_start))


class WorkoutLogListView(APIView):
    def get(self, request: Request) -> Response:
        first = parse_iso_date(request.query_params.get('from'), 'from')
        last = parse_iso_date(request.query_params.get('to'), 'to')
        logs = workouts.list_logs(request.user, first, last)
        return Response([workouts.workout_log_json(log) for log in logs])


class ExerciseMarkView(APIView):
    def put(self, request: Request, date: str, exercise_id: str) -> Response:
        day = parse_iso_date(date, 'date')
        serializer = ExerciseMarkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        body = workouts.set_exercise_mark(
            request.user,
            day,
            exercise_id,
            completed=serializer.validated_data['completed'],
        )
        return Response(body)


class FinishSessionView(APIView):
    def post(self, request: Request, date: str) -> Response:
        day = parse_iso_date(date, 'date')
        return Response(
            workouts.workout_log_json(workouts.finish_session(request.user, day)),
        )
