"""Diet Regeneration and Recipe Alternatives."""

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from api import errors
from api.dates import DAY_NAMES
from api.ids import new_meal_id
from generation.schemas import parse_diet_day, parse_recipe_alternative
from generation.tasks import (
    DietDayRequest,
    GenerationContext,
    RecipeAlternativeRequest,
    diet_day_task,
    recipe_alternative_task,
)
from plans.models import Diet, DietDay, Ingredient, Meal, Proposal
from plans.selectors import DIET_PREFETCH, active_diet, require_active_diet
from plans.serializers import recipe_data
from plans.services import ai
from plans.services.nutrition import meal_slots, profile_nutrition_target
from plans.services.proposals import claim_proposal
from profiles.services import require_generation_inputs


def _load(diet: Diet) -> Diet:
    return Diet.objects.prefetch_related(*DIET_PREFETCH).get(pk=diet.pk)


def _write_recipe(meal: Meal, recipe: dict) -> None:
    """Store `recipe` on `meal`, replacing its ingredients."""
    nutrition = recipe['per_serving']
    meal.recipe_name = recipe['name']
    meal.steps = list(recipe['steps'])
    meal.prep_minutes = recipe['prep_minutes']
    meal.kcal = nutrition['kcal']
    meal.protein_g = nutrition['protein_g']
    meal.carbs_g = nutrition['carbs_g']
    meal.fat_g = nutrition['fat_g']
    meal.save()
    meal.ingredients.all().delete()
    Ingredient.objects.bulk_create(
        Ingredient(
            meal=meal,
            position=position,
            name=item['name'],
            amount=item['amount'],
            unit=item['unit'],
        )
        for position, item in enumerate(recipe['ingredients'])
    )


def recompute_totals(day: DietDay) -> None:
    """A Diet Day's totals are the sum of its Meals' nutrition per serving."""
    meals = list(Meal.objects.filter(day=day))
    day.kcal = sum(meal.kcal for meal in meals)
    day.protein_g = sum(meal.protein_g for meal in meals)
    day.carbs_g = sum(meal.carbs_g for meal in meals)
    day.fat_g = sum(meal.fat_g for meal in meals)
    day.save(update_fields=('kcal', 'protein_g', 'carbs_g', 'fat_g'))


def _recipe_names_by_day(diet: Diet | None) -> dict[int, list[str]]:
    if diet is None:
        return {}
    return {
        day.day_of_week: [meal.recipe_name for meal in day.meals.all()]
        for day in diet.days.all()
    }


def _create_diet(
    user: User,
    days: list[list[dict]],
    slots: list[dict],
    previous: Diet | None,
) -> Diet:
    now = timezone.now()
    if previous is not None:
        previous.superseded_at = now
        previous.save(update_fields=('superseded_at',))
    diet = Diet.objects.create(user=user, activated_at=now, updated_at=now)
    for day_of_week, meals in enumerate(days):
        diet_day = DietDay.objects.create(diet=diet, day_of_week=day_of_week)
        for position, data in enumerate(meals):
            meal = Meal(
                day=diet_day,
                public_id=new_meal_id(),
                position=position,
                type=data['type'],
                target_kcal=slots[position]['target_kcal'],
            )
            _write_recipe(meal, data['recipe'])
        recompute_totals(diet_day)
    return diet


def regenerate_diet(user: User, comment: str) -> Diet:
    """
    Generate a new Diet, one task per day in parallel, and make it the Active Diet.

    The previous Diet is superseded only after all seven days succeeded.
    """
    profile, weight = require_generation_inputs(user)
    context = GenerationContext(user.public_id, profile, weight)
    target = profile_nutrition_target(profile, weight)
    slots = meal_slots(profile.meals_per_day, target.kcal)
    meal_types = [slot['type'] for slot in slots]
    avoid = _recipe_names_by_day(active_diet(user))
    tasks = [
        diet_day_task(
            context,
            comment,
            DietDayRequest(
                day_of_week=name,
                nutrition_target=target.to_task(),
                meal_slots=slots,
                avoid_recipe_names=avoid.get(index, []),
            ),
        )
        for index, name in enumerate(DAY_NAMES)
    ]
    days = ai.generate(
        tasks,
        lambda index, data: parse_diet_day(data, DAY_NAMES[index], meal_types),
    )
    with transaction.atomic():
        previous = active_diet(user, for_update=True)
        diet = _create_diet(user, days, slots, previous)
    return _load(diet)


def _find_meal(diet: Diet, meal_id: str) -> tuple[Meal, DietDay] | None:
    for day in diet.days.all():
        for meal in day.meals.all():
            if meal.public_id == meal_id:
                return meal, day
    return None


def propose_recipe_alternative(
    user: User,
    meal_id: str,
    reason: str,
    comment: str,
) -> Proposal:
    diet = require_active_diet(user)
    found = _find_meal(diet, meal_id)
    if found is None:
        raise errors.not_found('The meal does not exist')
    meal, day = found
    profile, weight = require_generation_inputs(user)
    current = recipe_data(meal)
    request = RecipeAlternativeRequest(
        reason=reason,
        meal_type=meal.type,
        meal_target_kcal=meal.target_kcal,
        current_recipe=current,
        other_meals_today=[
            other.recipe_name for other in day.meals.all() if other.public_id != meal_id
        ],
    )
    task = recipe_alternative_task(
        GenerationContext(user.public_id, profile, weight),
        comment,
        request,
    )
    recipe = ai.generate(
        [task],
        lambda _, data: parse_recipe_alternative(data, current['name']),
    )[0]
    return Proposal.objects.create(
        user=user,
        kind=Proposal.RECIPE,
        diet=diet,
        plan_version=diet.version,
        target_id=meal_id,
        payload=recipe,
    )


def accept_recipe_alternative(user: User, meal_id: str, proposal_id: str) -> Diet:
    """Replace the Meal's Recipe, recompute that day's totals and bump the version."""
    with transaction.atomic():
        diet = active_diet(user, for_update=True)
        proposal = claim_proposal(
            user=user,
            proposal_id=proposal_id,
            kind=Proposal.RECIPE,
            target_id=meal_id,
            plan=diet,
        )
        found = _find_meal(diet, meal_id)
        if found is None:
            raise errors.proposal_expired('The meal no longer exists')
        meal, day = found
        _write_recipe(meal, proposal.payload)
        recompute_totals(day)
        diet.bump_version()
    return _load(diet)
