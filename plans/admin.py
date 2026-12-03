from django.contrib import admin

from plans.models import Diet, Proposal, Routine


@admin.register(Routine)
class RoutineAdmin(admin.ModelAdmin):
    list_display = ('public_id', 'user', 'version', 'activated_at', 'superseded_at')
    search_fields = ('public_id', 'user__email')


@admin.register(Diet)
class DietAdmin(admin.ModelAdmin):
    list_display = ('public_id', 'user', 'version', 'activated_at', 'superseded_at')
    search_fields = ('public_id', 'user__email')


@admin.register(Proposal)
class ProposalAdmin(admin.ModelAdmin):
    list_display = (
        'public_id',
        'user',
        'kind',
        'target_id',
        'created_at',
        'accepted_at',
    )
    search_fields = ('public_id', 'user__email')
