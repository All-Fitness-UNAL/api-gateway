from decimal import Decimal

from rest_framework import serializers

from api.fields import OneDecimalField, StrictBooleanField


class WeightSerializer(serializers.Serializer):
    weightKg = OneDecimalField(min_value=Decimal(30), max_value=Decimal(300))  # noqa: N815


class ExerciseMarkSerializer(serializers.Serializer):
    completed = StrictBooleanField()
