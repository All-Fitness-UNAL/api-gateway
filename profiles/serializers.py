from rest_framework import serializers

from api.fields import OptionalTextField, StrictIntegerField
from profiles.choices import Allergy, DietType, Equipment, Goal, Level, Location, Sex
from profiles.models import Profile

FREE_TEXT_MAX_LENGTH = 300
OTHER_ALLERGY_MAX_LENGTH = 100


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


class ProfileSerializer(serializers.Serializer):
    """The Profile as the contract sends it (camelCase); `currentWeightKg` is ignored."""

    age = StrictIntegerField(min_value=16, max_value=100)
    sex = serializers.ChoiceField(choices=Sex.choices)
    heightCm = StrictIntegerField(min_value=100, max_value=250)  # noqa: N815
    goal = serializers.ChoiceField(choices=Goal.choices)
    level = serializers.ChoiceField(choices=Level.choices)
    daysPerWeek = StrictIntegerField(min_value=1, max_value=7)  # noqa: N815
    sessionMinutes = StrictIntegerField(min_value=15, max_value=120)  # noqa: N815
    location = serializers.ChoiceField(choices=Location.choices)
    equipment = serializers.ListField(
        child=serializers.ChoiceField(choices=Equipment.choices),
        min_length=1,
    )
    injuries = OptionalTextField(max_length=FREE_TEXT_MAX_LENGTH)
    dietType = serializers.ChoiceField(choices=DietType.choices)  # noqa: N815
    allergies = serializers.ListField(
        child=serializers.ChoiceField(choices=Allergy.choices),
        required=False,
        allow_empty=True,
    )
    otherAllergy = OptionalTextField(max_length=OTHER_ALLERGY_MAX_LENGTH)  # noqa: N815
    dislikedFoods = OptionalTextField(max_length=FREE_TEXT_MAX_LENGTH)  # noqa: N815
    mealsPerDay = StrictIntegerField(min_value=3, max_value=5)  # noqa: N815

    def validate(self, attrs: dict) -> dict:
        attrs['equipment'] = _unique(attrs['equipment'])
        attrs['allergies'] = _unique(attrs.get('allergies') or [])
        other = attrs.get('otherAllergy', '')
        if Allergy.OTHER in attrs['allergies']:
            if not other:
                raise serializers.ValidationError(
                    {'otherAllergy': 'Required when allergies include OTHER.'},
                )
        else:
            other = ''
        attrs['otherAllergy'] = other
        return attrs

    def to_model_fields(self) -> dict:
        data = self.validated_data
        return {
            'age': data['age'],
            'sex': data['sex'],
            'height_cm': data['heightCm'],
            'goal': data['goal'],
            'level': data['level'],
            'days_per_week': data['daysPerWeek'],
            'session_minutes': data['sessionMinutes'],
            'location': data['location'],
            'equipment': data['equipment'],
            'injuries': data.get('injuries', ''),
            'diet_type': data['dietType'],
            'allergies': data['allergies'],
            'other_allergy': data['otherAllergy'],
            'disliked_foods': data.get('dislikedFoods', ''),
            'meals_per_day': data['mealsPerDay'],
        }


def profile_json(profile: Profile, current_weight_kg: float | None) -> dict:
    return {
        'age': profile.age,
        'sex': profile.sex,
        'heightCm': profile.height_cm,
        'currentWeightKg': current_weight_kg,
        'goal': profile.goal,
        'level': profile.level,
        'daysPerWeek': profile.days_per_week,
        'sessionMinutes': profile.session_minutes,
        'location': profile.location,
        'equipment': list(profile.equipment),
        'injuries': profile.injuries or None,
        'dietType': profile.diet_type,
        'allergies': list(profile.allergies),
        'otherAllergy': profile.other_allergy or None,
        'dislikedFoods': profile.disliked_foods or None,
        'mealsPerDay': profile.meals_per_day,
    }
