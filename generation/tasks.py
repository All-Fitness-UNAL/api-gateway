"""Builders that map gateway data to Generation Task payloads."""

from dataclasses import dataclass

from generation import client

LANGUAGE = 'es-CO'


@dataclass(frozen=True)
class GenerationContext:
    """What every Generation Task needs to know about the User."""

    user_public_id: str
    profile: object  # profiles.models.Profile
    weight_kg: float

    def user_profile(self) -> dict:
        profile = self.profile
        return {
            'user_id': self.user_public_id,
            'age': profile.age,
            'height': float(profile.height_cm),
            'weight': float(self.weight_kg),
            'experience_level': profile.level,
            'goal': profile.goal,
            'time_availability': profile.session_minutes,
            'diet_description': '',
            'objective_description': '',
            'sex': profile.sex,
            'days_per_week': profile.days_per_week,
            'location': profile.location,
            'injuries': profile.injuries,
            'diet_type': profile.diet_type,
            'allergies': list(profile.allergies),
            'other_allergy': profile.other_allergy,
            'disliked_foods': profile.disliked_foods,
            'meals_per_day': profile.meals_per_day,
        }

    def task(
        self,
        request_type: str,
        comment: str,
        **parameters: object,
    ) -> client.GenerationTask:
        params = {'language': LANGUAGE, **parameters}
        if comment:
            params['comment'] = comment
        return client.GenerationTask(
            request_type=request_type,
            user_profile=self.user_profile(),
            available_equipment=list(self.profile.equipment),
            parameters=params,
        )


def weekly_routine_task(
    context: GenerationContext,
    comment: str,
) -> client.GenerationTask:
    return context.task(client.WEEKLY_ROUTINE, comment)


@dataclass(frozen=True)
class DietDayRequest:
    day_of_week: str
    nutrition_target: dict
    meal_slots: list[dict]
    avoid_recipe_names: list[str]


def diet_day_task(
    context: GenerationContext,
    comment: str,
    request: DietDayRequest,
) -> client.GenerationTask:
    return context.task(
        client.DIET_DAY,
        comment,
        day_of_week=request.day_of_week,
        nutrition_target=request.nutrition_target,
        meal_slots=request.meal_slots,
        avoid_recipe_names=request.avoid_recipe_names,
    )


@dataclass(frozen=True)
class ExerciseAlternativeRequest:
    reason: str
    day_title: str | None
    current_exercise: dict
    other_exercises_today: list[str]


def exercise_alternative_task(
    context: GenerationContext,
    comment: str,
    request: ExerciseAlternativeRequest,
) -> client.GenerationTask:
    return context.task(
        client.EXERCISE_ALTERNATIVE,
        comment,
        reason=request.reason,
        day_title=request.day_title,
        current_exercise=request.current_exercise,
        other_exercises_today=request.other_exercises_today,
    )


@dataclass(frozen=True)
class RecipeAlternativeRequest:
    reason: str
    meal_type: str
    meal_target_kcal: int
    current_recipe: dict
    other_meals_today: list[str]


def recipe_alternative_task(
    context: GenerationContext,
    comment: str,
    request: RecipeAlternativeRequest,
) -> client.GenerationTask:
    return context.task(
        client.RECIPE_ALTERNATIVE,
        comment,
        reason=request.reason,
        meal_type=request.meal_type,
        meal_target_kcal=request.meal_target_kcal,
        current_recipe=request.current_recipe,
        other_meals_today=request.other_meals_today,
    )
