from django.test import SimpleTestCase

from plans.services.nutrition import (
    BodyData,
    activity_factor,
    basal_metabolic_rate,
    meal_slots,
    nutrition_target,
)


class NutritionTargetTests(SimpleTestCase):
    def test_bmr(self) -> None:
        self.assertEqual(basal_metabolic_rate(BodyData('MALE', 30, 180, 80)), 1780.0)
        self.assertEqual(
            basal_metabolic_rate(BodyData('FEMALE', 28, 165, 62.5)),
            1355.25,
        )

    def test_activity_factor(self) -> None:
        expected = {1: 1.375, 2: 1.375, 3: 1.55, 4: 1.55, 5: 1.725, 6: 1.725, 7: 1.725}
        for days, factor in expected.items():
            with self.subTest(days=days):
                self.assertEqual(activity_factor(days), factor)

    def test_gain_muscle_female(self) -> None:
        # 1355.25 * 1.55 * 1.1 = 2310.70 kcal; protein 1.8 g/kg; fat 25 %; carbs the rest.
        target = nutrition_target(BodyData('FEMALE', 28, 165, 62.5), 3, 'GAIN_MUSCLE')
        self.assertEqual(target.kcal, 2311)
        self.assertEqual(target.protein_g, 112.5)
        self.assertEqual(target.fat_g, 64.2)
        self.assertEqual(target.carbs_g, 320.8)

    def test_lose_fat_male(self) -> None:
        # 1780 * 1.725 * 0.8 = 2456.4 kcal; protein 2.0 g/kg.
        target = nutrition_target(BodyData('MALE', 30, 180, 80), 5, 'LOSE_FAT')
        self.assertEqual(target.kcal, 2456)
        self.assertEqual(target.protein_g, 160.0)
        self.assertEqual(target.fat_g, 68.2)
        self.assertEqual(target.carbs_g, 300.5)

    def test_general_fitness(self) -> None:
        # 1780 * 1.375 * 1.0 = 2447.5 -> 2448 (half up); protein 1.6 g/kg.
        target = nutrition_target(BodyData('MALE', 30, 180, 80), 1, 'GENERAL_FITNESS')
        self.assertEqual(target.kcal, 2448)
        self.assertEqual(target.protein_g, 128.0)

    def test_carbs_floor_at_zero(self) -> None:
        target = nutrition_target(BodyData('FEMALE', 200, 100, 300), 1, 'LOSE_FAT')
        self.assertEqual(target.carbs_g, 0.0)

    def test_meal_slots(self) -> None:
        self.assertEqual(
            meal_slots(3, 2000),
            [
                {'type': 'BREAKFAST', 'target_kcal': 600},
                {'type': 'LUNCH', 'target_kcal': 800},
                {'type': 'DINNER', 'target_kcal': 600},
            ],
        )
        self.assertEqual(
            [(slot['type'], slot['target_kcal']) for slot in meal_slots(4, 2311)],
            [('BREAKFAST', 578), ('LUNCH', 809), ('SNACK', 347), ('DINNER', 578)],
        )
        self.assertEqual(
            [slot['type'] for slot in meal_slots(5, 2000)],
            ['BREAKFAST', 'SNACK', 'LUNCH', 'SNACK', 'DINNER'],
        )
        self.assertEqual(
            [slot['target_kcal'] for slot in meal_slots(5, 2000)],
            [500, 200, 600, 200, 500],
        )
