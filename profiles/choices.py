from django.db import models


class Sex(models.TextChoices):
    MALE = 'MALE'
    FEMALE = 'FEMALE'


class Goal(models.TextChoices):
    LOSE_FAT = 'LOSE_FAT'
    GAIN_MUSCLE = 'GAIN_MUSCLE'
    GENERAL_FITNESS = 'GENERAL_FITNESS'


class Level(models.TextChoices):
    BEGINNER = 'BEGINNER'
    INTERMEDIATE = 'INTERMEDIATE'
    ADVANCED = 'ADVANCED'


class Location(models.TextChoices):
    HOME = 'HOME'
    GYM = 'GYM'


class Equipment(models.TextChoices):
    BODYWEIGHT = 'BODYWEIGHT'
    DUMBBELLS = 'DUMBBELLS'
    BARBELL = 'BARBELL'
    KETTLEBELL = 'KETTLEBELL'
    RESISTANCE_BANDS = 'RESISTANCE_BANDS'
    BENCH = 'BENCH'
    PULL_UP_BAR = 'PULL_UP_BAR'
    GYM_MACHINES = 'GYM_MACHINES'


class DietType(models.TextChoices):
    OMNIVORE = 'OMNIVORE'
    VEGETARIAN = 'VEGETARIAN'
    VEGAN = 'VEGAN'


class Allergy(models.TextChoices):
    GLUTEN = 'GLUTEN'
    LACTOSE = 'LACTOSE'
    TREE_NUTS = 'TREE_NUTS'
    PEANUTS = 'PEANUTS'
    SHELLFISH = 'SHELLFISH'
    EGG = 'EGG'
    SOY = 'SOY'
    OTHER = 'OTHER'
