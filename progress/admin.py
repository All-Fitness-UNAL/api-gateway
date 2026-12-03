from django.contrib import admin

from progress.models import WeightEntry, WorkoutLog


@admin.register(WeightEntry)
class WeightEntryAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'weight_kg')
    search_fields = ('user__email',)


@admin.register(WorkoutLog)
class WorkoutLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'session_finished')
    search_fields = ('user__email',)
