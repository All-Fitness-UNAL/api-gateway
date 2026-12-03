"""Workout Logs: marking Exercises and finishing the Training Session of Today."""

import datetime as dt

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from api import dates, errors
from plans.models import Routine, RoutineDay
from plans.selectors import require_active_routine
from progress.models import WorkoutLog

MAX_RANGE_DAYS = 366


def log_json(day: dt.date, completed_ids: list[str], *, finished: bool) -> dict:
    return {
        'date': day.isoformat(),
        'completedExerciseIds': list(completed_ids),
        'sessionFinished': finished,
    }


def workout_log_json(log: WorkoutLog) -> dict:
    return log_json(log.date, log.completed_exercise_ids, finished=log.session_finished)


def _routine_day(routine: Routine, weekday: int) -> RoutineDay:
    return next(day for day in routine.days.all() if day.day_of_week == weekday)


def _require_today(day: dt.date) -> None:
    if not dates.is_today(day):
        raise errors.invalid_date('The date is not today')


def set_exercise_mark(
    user: User,
    day: dt.date,
    exercise_id: str,
    *,
    completed: bool,
) -> dict:
    """Mark or unmark an Exercise of Today's Routine Day. Idempotent."""
    _require_today(day)
    with transaction.atomic():
        log = WorkoutLog.objects.select_for_update().filter(user=user, date=day).first()
        if log is not None and log.session_finished:
            raise errors.invalid_date('The session is already finished')
        routine = require_active_routine(user)
        day_ids = {
            exercise.public_id
            for exercise in _routine_day(routine, day.weekday()).exercises.all()
        }
        if exercise_id not in day_ids:
            raise errors.not_found('The exercise is not part of this day')
        ids = list(log.completed_exercise_ids) if log is not None else []
        if completed and exercise_id not in ids:
            ids.append(exercise_id)
        elif not completed and exercise_id in ids:
            ids.remove(exercise_id)
        if log is None:
            if ids:
                WorkoutLog.objects.create(
                    user=user,
                    date=day,
                    completed_exercise_ids=ids,
                )
        elif ids:
            log.completed_exercise_ids = ids
            log.save(update_fields=('completed_exercise_ids',))
        else:
            # A day without activity has no Workout Log.
            log.delete()
    return log_json(day, ids, finished=False)


def finish_session(user: User, day: dt.date) -> WorkoutLog:
    """Finish Today's Training Session; finishing it again returns the same log."""
    _require_today(day)
    with transaction.atomic():
        log = WorkoutLog.objects.select_for_update().filter(user=user, date=day).first()
        if log is not None and log.session_finished:
            return log
        routine = require_active_routine(user)
        if _routine_day(routine, day.weekday()).type == RoutineDay.REST:
            raise errors.invalid_date('There is no training session on a rest day')
        if log is None:
            log = WorkoutLog(user=user, date=day)
        log.session_finished = True
        log.finished_at = timezone.now()
        log.save()
    return log


def list_logs(user: User, first: dt.date, last: dt.date) -> list[WorkoutLog]:
    if first > last:
        raise errors.validation_error('from must not be after to', ['from', 'to'])
    if (last - first).days >= MAX_RANGE_DAYS:
        raise errors.validation_error(
            'The range must be at most one year',
            ['from', 'to'],
        )
    logs = WorkoutLog.objects.filter(user=user, date__range=(first, last)).order_by(
        'date',
    )
    return [log for log in logs if log.has_activity]


def drop_stale_marks(user: User, routine: Routine) -> None:
    """
    Drop Today's marks of Exercises no longer on their Routine Day (FR-023a).

    Runs after a Regeneration or an accepted Alternative, for every date that
    can still be Today. Finished sessions are history and keep their marks.
    """
    first, last = dates.today_window()
    ids_by_weekday = {
        day.day_of_week: {exercise.public_id for exercise in day.exercises.all()}
        for day in routine.days.all()
    }
    logs = WorkoutLog.objects.select_for_update().filter(
        user=user,
        date__range=(first, last),
        session_finished=False,
    )
    for log in logs:
        valid = ids_by_weekday.get(log.date.weekday(), set())
        kept = [
            exercise_id
            for exercise_id in log.completed_exercise_ids
            if exercise_id in valid
        ]
        if kept == log.completed_exercise_ids:
            continue
        if kept:
            log.completed_exercise_ids = kept
            log.save(update_fields=('completed_exercise_ids',))
        else:
            log.delete()
