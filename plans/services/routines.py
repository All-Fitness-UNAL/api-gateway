"""Routine Regeneration and Exercise Alternatives."""

import unicodedata

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from api import errors
from api.ids import new_exercise_id
from generation.schemas import parse_exercise_alternative, parse_weekly_routine
from generation.tasks import (
    ExerciseAlternativeRequest,
    GenerationContext,
    exercise_alternative_task,
    weekly_routine_task,
)
from plans.models import Exercise, Proposal, Routine, RoutineDay
from plans.selectors import ROUTINE_PREFETCH, active_routine, require_active_routine
from plans.serializers import exercise_task_json
from plans.services import ai
from plans.services.proposals import claim_proposal
from profiles.services import require_generation_inputs
from progress.services.workouts import drop_stale_marks

EXERCISE_FIELDS = (
    'name',
    'muscle_group',
    'sets',
    'reps',
    'duration_seconds',
    'rest_seconds',
    'suggested_weight_kg',
    'instructions',
)


def normalize_name(name: str) -> str:
    """Compare names ignoring case and accents."""
    decomposed = unicodedata.normalize('NFKD', name)
    stripped = ''.join(char for char in decomposed if not unicodedata.combining(char))
    return stripped.casefold().strip()


def _fresh_exercise_id(taken: set[str]) -> str:
    while True:
        public_id = new_exercise_id()
        if public_id not in taken:
            return public_id


def _routine_ids(routine: Routine) -> set[str]:
    return {
        exercise.public_id
        for day in routine.days.all()
        for exercise in day.exercises.all()
    }


def _reusable_ids(routine: Routine | None) -> dict[tuple[int, str], str]:
    """Exercise ids of the old Routine, by (day of week, normalized name)."""
    reusable: dict[tuple[int, str], str] = {}
    if routine is None:
        return reusable
    for day in routine.days.all():
        for exercise in day.exercises.all():
            reusable.setdefault(
                (day.day_of_week, normalize_name(exercise.name)),
                exercise.public_id,
            )
    return reusable


def _load(routine: Routine) -> Routine:
    return Routine.objects.prefetch_related(*ROUTINE_PREFETCH).get(pk=routine.pk)


def _create_routine(user: User, days: list[dict], previous: Routine | None) -> Routine:
    now = timezone.now()
    if previous is not None:
        previous.superseded_at = now
        previous.save(update_fields=('superseded_at',))
    routine = Routine.objects.create(user=user, activated_at=now, updated_at=now)
    reusable = _reusable_ids(previous)
    taken = set(reusable.values())
    used: set[str] = set()
    for day_of_week, day in enumerate(days):
        routine_day = RoutineDay.objects.create(
            routine=routine,
            day_of_week=day_of_week,
            type=day['type'],
            title=day['title'] or '',
        )
        for position, data in enumerate(day['exercises']):
            public_id = reusable.get((day_of_week, normalize_name(data['name'])))
            if public_id is None or public_id in used:
                public_id = _fresh_exercise_id(taken | used)
            used.add(public_id)
            Exercise.objects.create(
                day=routine_day,
                public_id=public_id,
                position=position,
                **{field: data[field] for field in EXERCISE_FIELDS},
            )
    return routine


def regenerate_routine(user: User, comment: str) -> Routine:
    """
    Generate a new Routine and make it the Active Routine.

    The previous Routine is superseded only after the generation succeeded.
    Exercises keep the old id when their day and normalized name match.
    """
    profile, weight = require_generation_inputs(user)
    context = GenerationContext(user.public_id, profile, weight)
    days = ai.generate(
        [weekly_routine_task(context, comment)],
        lambda _, data: parse_weekly_routine(data, profile.days_per_week),
    )[0]
    with transaction.atomic():
        previous = active_routine(user, for_update=True)
        routine = _load(_create_routine(user, days, previous))
        drop_stale_marks(user, routine)
    return routine


def _find_exercise(
    routine: Routine,
    exercise_id: str,
) -> tuple[Exercise, RoutineDay] | None:
    for day in routine.days.all():
        for exercise in day.exercises.all():
            if exercise.public_id == exercise_id:
                return exercise, day
    return None


def propose_exercise_alternative(
    user: User,
    exercise_id: str,
    reason: str,
    comment: str,
) -> Proposal:
    routine = require_active_routine(user)
    found = _find_exercise(routine, exercise_id)
    if found is None:
        raise errors.not_found('The exercise does not exist')
    exercise, day = found
    profile, weight = require_generation_inputs(user)
    request = ExerciseAlternativeRequest(
        reason=reason,
        day_title=day.title or None,
        current_exercise=exercise_task_json(exercise),
        other_exercises_today=[
            other.name
            for other in day.exercises.all()
            if other.public_id != exercise_id
        ],
    )
    task = exercise_alternative_task(
        GenerationContext(user.public_id, profile, weight),
        comment,
        request,
    )
    alternative = ai.generate(
        [task],
        lambda _, data: parse_exercise_alternative(data, exercise.name),
    )[0]
    alternative['id'] = _fresh_exercise_id(_routine_ids(routine))
    return Proposal.objects.create(
        user=user,
        kind=Proposal.EXERCISE,
        routine=routine,
        plan_version=routine.version,
        target_id=exercise_id,
        payload=alternative,
    )


def accept_exercise_alternative(
    user: User,
    exercise_id: str,
    proposal_id: str,
) -> Routine:
    """Replace the Exercise in the Active Routine and bump its version."""
    with transaction.atomic():
        routine = active_routine(user, for_update=True)
        proposal = claim_proposal(
            user=user,
            proposal_id=proposal_id,
            kind=Proposal.EXERCISE,
            target_id=exercise_id,
            plan=routine,
        )
        found = _find_exercise(routine, exercise_id)
        if found is None:
            raise errors.proposal_expired('The exercise no longer exists')
        exercise, _ = found
        others = _routine_ids(routine) - {exercise_id}
        new_id = proposal.payload['id']
        exercise.public_id = (
            new_id if new_id not in others else _fresh_exercise_id(others)
        )
        for field in EXERCISE_FIELDS:
            setattr(exercise, field, proposal.payload[field])
        exercise.image_url = ''
        exercise.save()
        routine.bump_version()
        routine = _load(routine)
        drop_stale_marks(user, routine)
    return routine
