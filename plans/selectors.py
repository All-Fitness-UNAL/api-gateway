"""Queries for Active Plans, with their content prefetched."""

from accounts.models import User
from api import errors
from plans.models import Diet, Routine

ROUTINE_PREFETCH = ('days__exercises',)
DIET_PREFETCH = ('days__meals__ingredients',)


def active_routine(user: User, *, for_update: bool = False) -> Routine | None:
    queryset = (
        Routine.objects.active().filter(user=user).prefetch_related(*ROUTINE_PREFETCH)
    )
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()


def require_active_routine(user: User, *, for_update: bool = False) -> Routine:
    routine = active_routine(user, for_update=for_update)
    if routine is None:
        raise errors.no_active_plan('There is no active routine')
    return routine


def active_diet(user: User, *, for_update: bool = False) -> Diet | None:
    queryset = Diet.objects.active().filter(user=user).prefetch_related(*DIET_PREFETCH)
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()


def require_active_diet(user: User, *, for_update: bool = False) -> Diet:
    diet = active_diet(user, for_update=for_update)
    if diet is None:
        raise errors.no_active_plan('There is no active diet')
    return diet
