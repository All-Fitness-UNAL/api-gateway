"""Plan JSON: camelCase for the app, snake_case for Generation Tasks."""

from rest_framework import serializers

from api.dates import DAY_NAMES, format_instant
from api.fields import OptionalTextField
from plans.models import Diet, DietDay, Exercise, Meal, Routine, RoutineDay
from plans.services.nutrition import round_grams

COMMENT_MAX_LENGTH = 300
EXERCISE_REASONS = ('DISLIKE', 'NO_EQUIPMENT', 'PAIN', 'TOO_HARD', 'TOO_EASY')
RECIPE_REASONS = ('DISLIKE', 'NO_INGREDIENTS', 'TOO_ELABORATE', 'DIET_MISMATCH')


class GenerateSerializer(serializers.Serializer):
    comment = OptionalTextField(max_length=COMMENT_MAX_LENGTH)


class ExerciseAlternativeSerializer(GenerateSerializer):
    reason = serializers.ChoiceField(choices=EXERCISE_REASONS)


class RecipeAlternativeSerializer(GenerateSerializer):
    reason = serializers.ChoiceField(choices=RECIPE_REASONS)


# App JSON


def exercise_json(data: dict) -> dict:
    """An Exercise from its snake_case dict (see `exercise_data`)."""
    return {
        'id': data['id'],
        'name': data['name'],
        'muscleGroup': data['muscle_group'],
        'sets': data['sets'],
        'reps': data['reps'],
        'durationSeconds': data['duration_seconds'],
        'restSeconds': data['rest_seconds'],
        'suggestedWeightKg': data['suggested_weight_kg'],
        'instructions': data['instructions'],
        'imageUrl': data.get('image_url') or None,
    }


def routine_day_json(day: RoutineDay) -> dict:
    return {
        'dayOfWeek': DAY_NAMES[day.day_of_week],
        'type': day.type,
        'title': day.title or None,
        'exercises': [
            exercise_json(exercise_data(exercise)) for exercise in day.exercises.all()
        ],
    }


def routine_json(routine: Routine) -> dict:
    return {
        'id': routine.public_id,
        'version': routine.version,
        'updatedAt': format_instant(routine.updated_at),
        'days': [routine_day_json(day) for day in routine.days.all()],
    }


def nutrition_json(data: dict) -> dict:
    return {
        'kcal': data['kcal'],
        'proteinG': round_grams(data['protein_g']),
        'carbsG': round_grams(data['carbs_g']),
        'fatG': round_grams(data['fat_g']),
    }


def recipe_json(data: dict) -> dict:
    """A Recipe from its snake_case dict (see `recipe_data`)."""
    return {
        'name': data['name'],
        'ingredients': [
            {'name': item['name'], 'amount': item['amount'], 'unit': item['unit']}
            for item in data['ingredients']
        ],
        'steps': list(data['steps']),
        'prepMinutes': data['prep_minutes'],
        'perServing': nutrition_json(data['per_serving']),
    }


def meal_json(meal: Meal) -> dict:
    return {
        'id': meal.public_id,
        'type': meal.type,
        'recipe': recipe_json(recipe_data(meal)),
    }


def diet_day_json(day: DietDay) -> dict:
    totals = {
        'kcal': day.kcal,
        'protein_g': day.protein_g,
        'carbs_g': day.carbs_g,
        'fat_g': day.fat_g,
    }
    return {
        'dayOfWeek': DAY_NAMES[day.day_of_week],
        'totals': nutrition_json(totals),
        'meals': [meal_json(meal) for meal in day.meals.all()],
    }


def diet_json(diet: Diet) -> dict:
    return {
        'id': diet.public_id,
        'version': diet.version,
        'updatedAt': format_instant(diet.updated_at),
        'days': [diet_day_json(day) for day in diet.days.all()],
    }


# Snake_case dicts, the Generation Task shape


def exercise_data(exercise: Exercise) -> dict:
    return {
        'id': exercise.public_id,
        'name': exercise.name,
        'muscle_group': exercise.muscle_group,
        'sets': exercise.sets,
        'reps': exercise.reps,
        'duration_seconds': exercise.duration_seconds,
        'rest_seconds': exercise.rest_seconds,
        'suggested_weight_kg': exercise.suggested_weight_kg,
        'instructions': exercise.instructions,
        'image_url': exercise.image_url,
    }


def exercise_task_json(exercise: Exercise) -> dict:
    data = exercise_data(exercise)
    del data['id'], data['image_url']
    return data


def recipe_data(meal: Meal) -> dict:
    return {
        'name': meal.recipe_name,
        'ingredients': [
            {'name': item.name, 'amount': item.amount, 'unit': item.unit}
            for item in meal.ingredients.all()
        ],
        'steps': list(meal.steps),
        'prep_minutes': meal.prep_minutes,
        'per_serving': {
            'kcal': meal.kcal,
            'protein_g': meal.protein_g,
            'carbs_g': meal.carbs_g,
            'fat_g': meal.fat_g,
        },
    }
