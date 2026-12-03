from django.contrib import admin

from profiles.models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'goal',
        'level',
        'days_per_week',
        'meals_per_day',
        'updated_at',
    )
    search_fields = ('user__email',)
