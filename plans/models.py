from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from api.dates import DAY_NAMES
from api.ids import PUBLIC_ID_LENGTH, new_diet_id, new_proposal_id, new_routine_id

DAY_OF_WEEK_CHOICES = tuple(enumerate(DAY_NAMES))


class PlanQuerySet(models.QuerySet):
    def active(self) -> PlanQuerySet:
        return self.filter(superseded_at__isnull=True)


class Plan(models.Model):
    """
    A weekly template (Routine or Diet) owned by a User.

    The Active Plan is the one whose `superseded_at` is null. Superseded Plans
    are kept because Scheduled Sessions of past weeks depend on them.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(default=timezone.now)
    activated_at = models.DateTimeField(default=timezone.now)
    superseded_at = models.DateTimeField(null=True, blank=True)

    objects = PlanQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ('activated_at',)
        constraints = (
            models.UniqueConstraint(
                fields=('user',),
                condition=models.Q(superseded_at__isnull=True),
                name='%(app_label)s_%(class)s_one_active_per_user',
            ),
        )

    def __str__(self) -> str:
        return f'{self.public_id} v{self.version}'

    @property
    def is_active(self) -> bool:
        return self.superseded_at is None

    def bump_version(self) -> None:
        self.version += 1
        self.updated_at = timezone.now()
        self.save(update_fields=('version', 'updated_at'))


class Routine(Plan):
    """The Plan of training: seven Routine Days."""

    public_id = models.CharField(
        max_length=PUBLIC_ID_LENGTH,
        unique=True,
        default=new_routine_id,
        editable=False,
    )

    class Meta(Plan.Meta):
        default_related_name = 'routines'


class RoutineDay(models.Model):
    TRAINING = 'TRAINING'
    REST = 'REST'
    TYPE_CHOICES = ((TRAINING, 'Training'), (REST, 'Rest'))

    routine = models.ForeignKey(Routine, on_delete=models.CASCADE, related_name='days')
    day_of_week = models.PositiveSmallIntegerField(choices=DAY_OF_WEEK_CHOICES)
    type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    title = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ('day_of_week',)
        constraints = (
            models.UniqueConstraint(
                fields=('routine', 'day_of_week'),
                name='plans_routine_day_unique',
            ),
        )

    def __str__(self) -> str:
        return f'{self.routine} {DAY_NAMES[self.day_of_week]}'


class Exercise(models.Model):
    """One movement on a Routine Day. Its public id is unique within its Routine."""

    day = models.ForeignKey(
        RoutineDay,
        on_delete=models.CASCADE,
        related_name='exercises',
    )
    public_id = models.CharField(max_length=PUBLIC_ID_LENGTH)
    position = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=200)
    muscle_group = models.CharField(max_length=100)
    sets = models.PositiveSmallIntegerField()
    reps = models.PositiveSmallIntegerField(null=True, blank=True)
    duration_seconds = models.PositiveSmallIntegerField(null=True, blank=True)
    rest_seconds = models.PositiveSmallIntegerField()
    suggested_weight_kg = models.FloatField(null=True, blank=True)
    instructions = models.TextField()
    image_url = models.URLField(blank=True)

    class Meta:
        ordering = ('position',)
        indexes = (models.Index(fields=('public_id',)),)

    def __str__(self) -> str:
        return f'{self.public_id} {self.name}'


class Diet(Plan):
    """The Plan of meals: seven Diet Days."""

    public_id = models.CharField(
        max_length=PUBLIC_ID_LENGTH,
        unique=True,
        default=new_diet_id,
        editable=False,
    )

    class Meta(Plan.Meta):
        default_related_name = 'diets'


class DietDay(models.Model):
    """One day of a Diet; its totals are the sum of its Meals' nutrition."""

    diet = models.ForeignKey(Diet, on_delete=models.CASCADE, related_name='days')
    day_of_week = models.PositiveSmallIntegerField(choices=DAY_OF_WEEK_CHOICES)
    kcal = models.PositiveIntegerField(default=0)
    protein_g = models.FloatField(default=0)
    carbs_g = models.FloatField(default=0)
    fat_g = models.FloatField(default=0)

    class Meta:
        ordering = ('day_of_week',)
        constraints = (
            models.UniqueConstraint(
                fields=('diet', 'day_of_week'),
                name='plans_diet_day_unique',
            ),
        )

    def __str__(self) -> str:
        return f'{self.diet} {DAY_NAMES[self.day_of_week]}'


class Meal(models.Model):
    """One eating occasion on a Diet Day, with its Recipe embedded."""

    BREAKFAST = 'BREAKFAST'
    LUNCH = 'LUNCH'
    DINNER = 'DINNER'
    SNACK = 'SNACK'
    TYPE_CHOICES = (
        (BREAKFAST, 'Breakfast'),
        (LUNCH, 'Lunch'),
        (DINNER, 'Dinner'),
        (SNACK, 'Snack'),
    )

    day = models.ForeignKey(DietDay, on_delete=models.CASCADE, related_name='meals')
    public_id = models.CharField(max_length=PUBLIC_ID_LENGTH, unique=True)
    position = models.PositiveSmallIntegerField()
    type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    target_kcal = models.PositiveIntegerField()
    recipe_name = models.CharField(max_length=200)
    steps = models.JSONField(default=list)
    prep_minutes = models.PositiveSmallIntegerField()
    kcal = models.PositiveIntegerField()
    protein_g = models.FloatField()
    carbs_g = models.FloatField()
    fat_g = models.FloatField()

    class Meta:
        ordering = ('position',)

    def __str__(self) -> str:
        return f'{self.public_id} {self.recipe_name}'


class Ingredient(models.Model):
    G = 'G'
    ML = 'ML'
    UNIT_CHOICES = ((G, 'Grams'), (ML, 'Millilitres'))

    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, related_name='ingredients')
    position = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=200)
    amount = models.FloatField()
    unit = models.CharField(max_length=2, choices=UNIT_CHOICES)

    class Meta:
        ordering = ('position',)

    def __str__(self) -> str:
        return f'{self.name} {self.amount} {self.unit}'


class Proposal(models.Model):
    """A generated Alternative not accepted yet."""

    EXERCISE = 'EXERCISE'
    RECIPE = 'RECIPE'
    KIND_CHOICES = ((EXERCISE, 'Exercise'), (RECIPE, 'Recipe'))

    public_id = models.CharField(
        max_length=PUBLIC_ID_LENGTH,
        unique=True,
        default=new_proposal_id,
        editable=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='proposals',
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    routine = models.ForeignKey(
        Routine,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='proposals',
    )
    diet = models.ForeignKey(
        Diet,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='proposals',
    )
    plan_version = models.PositiveIntegerField()
    target_id = models.CharField(max_length=PUBLIC_ID_LENGTH)
    payload = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=(
                    models.Q(kind='EXERCISE', routine__isnull=False, diet__isnull=True)
                    | models.Q(kind='RECIPE', diet__isnull=False, routine__isnull=True)
                ),
                name='plans_proposal_kind_matches_plan',
            ),
        )

    def __str__(self) -> str:
        return f'{self.public_id} {self.kind} for {self.target_id}'
