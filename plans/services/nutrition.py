"""Nutrition Target and meal slots, derived from the Profile and current weight."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from profiles.choices import Goal, Sex

KCAL_PER_G_PROTEIN = 4
KCAL_PER_G_CARBS = 4
KCAL_PER_G_FAT = 9
FAT_SHARE = 0.25

GOAL_FACTOR = {Goal.LOSE_FAT: 0.8, Goal.GAIN_MUSCLE: 1.1, Goal.GENERAL_FITNESS: 1.0}
PROTEIN_G_PER_KG = {
    Goal.LOSE_FAT: 2.0,
    Goal.GAIN_MUSCLE: 1.8,
    Goal.GENERAL_FITNESS: 1.6,
}

LIGHT_ACTIVITY_MAX_DAYS = 2
MODERATE_ACTIVITY_MAX_DAYS = 4

# Meal types and their share of the day's kcal, by meals per day.
MEAL_SPLITS = {
    3: (('BREAKFAST', 0.30), ('LUNCH', 0.40), ('DINNER', 0.30)),
    4: (('BREAKFAST', 0.25), ('LUNCH', 0.35), ('SNACK', 0.15), ('DINNER', 0.25)),
    5: (
        ('BREAKFAST', 0.25),
        ('SNACK', 0.10),
        ('LUNCH', 0.30),
        ('SNACK', 0.10),
        ('DINNER', 0.25),
    ),
}


def round_half_up(value: float, digits: int = 0) -> Decimal:
    exponent = Decimal(1).scaleb(-digits)
    return Decimal(str(value)).quantize(exponent, rounding=ROUND_HALF_UP)


def round_kcal(value: float) -> int:
    return int(round_half_up(value))


def round_grams(value: float) -> float:
    return float(round_half_up(value, 1))


@dataclass(frozen=True)
class NutritionTarget:
    kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float

    def to_task(self) -> dict:
        return {
            'kcal': self.kcal,
            'protein_g': self.protein_g,
            'carbs_g': self.carbs_g,
            'fat_g': self.fat_g,
        }


@dataclass(frozen=True)
class BodyData:
    sex: str
    age: int
    height_cm: float
    weight_kg: float


def basal_metabolic_rate(body: BodyData) -> float:
    """Mifflin-St Jeor equation."""
    base = 10 * body.weight_kg + 6.25 * body.height_cm - 5 * body.age
    return base + (5 if body.sex == Sex.MALE else -161)


def activity_factor(days_per_week: int) -> float:
    if days_per_week <= LIGHT_ACTIVITY_MAX_DAYS:
        return 1.375
    if days_per_week <= MODERATE_ACTIVITY_MAX_DAYS:
        return 1.55
    return 1.725


def nutrition_target(body: BodyData, days_per_week: int, goal: str) -> NutritionTarget:
    kcal = round_kcal(
        basal_metabolic_rate(body) * activity_factor(days_per_week) * GOAL_FACTOR[goal],
    )
    protein_g = PROTEIN_G_PER_KG[goal] * body.weight_kg
    fat_g = kcal * FAT_SHARE / KCAL_PER_G_FAT
    carbs_kcal = kcal - protein_g * KCAL_PER_G_PROTEIN - fat_g * KCAL_PER_G_FAT
    carbs_g = max(0.0, carbs_kcal / KCAL_PER_G_CARBS)
    return NutritionTarget(
        kcal=kcal,
        protein_g=round_grams(protein_g),
        carbs_g=round_grams(carbs_g),
        fat_g=round_grams(fat_g),
    )


def profile_nutrition_target(profile: object, weight_kg: float) -> NutritionTarget:
    body = BodyData(
        sex=profile.sex,
        age=profile.age,
        height_cm=float(profile.height_cm),
        weight_kg=float(weight_kg),
    )
    return nutrition_target(body, profile.days_per_week, profile.goal)


def meal_slots(meals_per_day: int, kcal: int) -> list[dict]:
    return [
        {'type': meal_type, 'target_kcal': round_kcal(kcal * share)}
        for meal_type, share in MEAL_SPLITS[meals_per_day]
    ]
