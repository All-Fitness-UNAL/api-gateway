"""Training Summary: finished sessions against Scheduled Sessions, and the Week Streak."""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass

from accounts.models import User
from api import dates, errors
from plans.models import Routine, RoutineDay
from progress.models import WorkoutLog

ONE_WEEK = dt.timedelta(days=7)


@dataclass(frozen=True)
class RoutineSpan:
    """The UTC dates during which a Routine was the Active Routine."""

    activated_at: dt.datetime
    superseded_at: dt.datetime | None
    training_weekdays: frozenset[int]

    def covers(self, day: dt.date) -> bool:
        """Active on `day`: activated by then and not superseded on or before it."""
        if dates.utc_date(self.activated_at) > day:
            return False
        return self.superseded_at is None or day < dates.utc_date(self.superseded_at)


def routine_on(spans: Iterable[RoutineSpan], day: dt.date) -> RoutineSpan | None:
    """The Routine in force at the end of `day`."""
    candidates = [span for span in spans if span.covers(day)]
    return max(candidates, key=lambda span: span.activated_at, default=None)


@dataclass(frozen=True)
class TrainingHistory:
    spans: tuple[RoutineSpan, ...]
    finished_dates: frozenset[dt.date]

    def scheduled_sessions(self, week_start: dt.date) -> int:
        count = 0
        for day in dates.week_dates(week_start):
            span = routine_on(self.spans, day)
            if span is not None and day.weekday() in span.training_weekdays:
                count += 1
        return count

    def completed_sessions(self, week_start: dt.date) -> int:
        return sum(
            1 for day in dates.week_dates(week_start) if day in self.finished_dates
        )

    def week_met(self, week_start: dt.date) -> bool:
        scheduled = self.scheduled_sessions(week_start)
        return scheduled > 0 and self.completed_sessions(week_start) >= scheduled

    def week_streak(self, week_start: dt.date) -> int:
        """Consecutive met weeks up to the previous one, plus 1 if this week is met."""
        if not self.spans:
            return 0
        earliest = min(dates.utc_date(span.activated_at) for span in self.spans)
        streak = 0
        start = week_start - ONE_WEEK
        while start + ONE_WEEK > earliest and self.week_met(start):
            streak += 1
            start -= ONE_WEEK
        if self.week_met(week_start):
            streak += 1
        return streak


def load_history(user: User) -> TrainingHistory:
    routines = Routine.objects.filter(user=user).prefetch_related('days')
    spans = tuple(
        RoutineSpan(
            activated_at=routine.activated_at,
            superseded_at=routine.superseded_at,
            training_weekdays=frozenset(
                day.day_of_week
                for day in routine.days.all()
                if day.type == RoutineDay.TRAINING
            ),
        )
        for routine in routines
    )
    finished = WorkoutLog.objects.filter(user=user, session_finished=True).values_list(
        'date',
        flat=True,
    )
    return TrainingHistory(spans=spans, finished_dates=frozenset(finished))


def training_summary(user: User, week_start: dt.date) -> dict:
    if week_start.weekday() != 0:
        raise errors.validation_error('weekStart must be a Monday', ['weekStart'])
    history = load_history(user)
    return {
        'weekStart': week_start.isoformat(),
        'completedSessions': history.completed_sessions(week_start),
        'scheduledSessions': history.scheduled_sessions(week_start),
        'weekStreak': history.week_streak(week_start),
    }
