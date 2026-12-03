from django.conf import settings
from django.db import models


class WeightEntry(models.Model):
    """A User's body weight on a date; at most one per date."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='weight_entries',
    )
    date = models.DateField()
    weight_kg = models.DecimalField(max_digits=4, decimal_places=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-date',)
        constraints = (
            models.UniqueConstraint(
                fields=('user', 'date'),
                name='progress_weight_one_per_date',
            ),
        )

    def __str__(self) -> str:
        return f'{self.user} {self.date}: {self.weight_kg} kg'


class WorkoutLog(models.Model):
    """The record of one date's Training Session."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workout_logs',
    )
    date = models.DateField()
    completed_exercise_ids = models.JSONField(default=list, blank=True)
    session_finished = models.BooleanField(default=False)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('date',)
        constraints = (
            models.UniqueConstraint(
                fields=('user', 'date'),
                name='progress_workout_log_one_per_date',
            ),
        )

    def __str__(self) -> str:
        return f'{self.user} {self.date}'

    @property
    def has_activity(self) -> bool:
        return self.session_finished or bool(self.completed_exercise_ids)
