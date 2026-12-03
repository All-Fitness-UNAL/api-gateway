from django.conf import settings
from django.db import models

from profiles.choices import DietType, Goal, Level, Location, Sex


class Profile(models.Model):
    """A User's physical data, goal and training and nutrition preferences."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    age = models.PositiveSmallIntegerField()
    sex = models.CharField(max_length=16, choices=Sex.choices)
    height_cm = models.PositiveSmallIntegerField()
    goal = models.CharField(max_length=32, choices=Goal.choices)
    level = models.CharField(max_length=32, choices=Level.choices)
    days_per_week = models.PositiveSmallIntegerField()
    session_minutes = models.PositiveSmallIntegerField()
    location = models.CharField(max_length=16, choices=Location.choices)
    equipment = models.JSONField(default=list)
    injuries = models.TextField(blank=True)
    diet_type = models.CharField(max_length=16, choices=DietType.choices)
    allergies = models.JSONField(default=list, blank=True)
    other_allergy = models.CharField(max_length=100, blank=True)
    disliked_foods = models.TextField(blank=True)
    meals_per_day = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'Profile of {self.user}'
