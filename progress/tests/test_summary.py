import datetime as dt

import time_machine
from django.test import SimpleTestCase

from api.testing import ApiTestCase, utc
from generation import client
from generation.fake import FakeGenerationClient, fake_weekly_routine
from progress.services.summary import RoutineSpan, TrainingHistory, routine_on

MON_WED_FRI = frozenset({0, 2, 4})
TUE_THU_SAT = frozenset({1, 3, 5})


def span(
    start: dt.datetime,
    end: dt.datetime | None,
    weekdays: frozenset[int],
) -> RoutineSpan:
    return RoutineSpan(
        activated_at=start,
        superseded_at=end,
        training_weekdays=weekdays,
    )


class TrainingHistoryTests(SimpleTestCase):
    def test_mid_week_regeneration_counts_each_day_under_its_routine(self) -> None:
        # A (Mon/Wed/Fri) until Wednesday 10:00, then B (Tue/Thu/Sat).
        spans = (
            span(utc(2026, 10, 1, 8), utc(2026, 11, 4, 10), MON_WED_FRI),
            span(utc(2026, 11, 4, 10), None, TUE_THU_SAT),
        )
        history = TrainingHistory(spans=spans, finished_dates=frozenset())
        # Mon (A) + Thu (B) + Sat (B); Tuesday was A's rest day, Wednesday is B's.
        self.assertEqual(history.scheduled_sessions(dt.date(2026, 11, 2)), 3)
        self.assertEqual(history.scheduled_sessions(dt.date(2026, 10, 26)), 3)
        self.assertEqual(history.scheduled_sessions(dt.date(2026, 11, 9)), 3)

    def test_routine_replaced_twice_in_one_day(self) -> None:
        a = span(utc(2026, 11, 1), utc(2026, 11, 2, 9), MON_WED_FRI)
        b = span(utc(2026, 11, 2, 9), utc(2026, 11, 2, 18), TUE_THU_SAT)
        c = span(utc(2026, 11, 2, 18), None, frozenset({0}))
        self.assertIs(routine_on((a, b, c), dt.date(2026, 11, 2)), c)
        self.assertIs(routine_on((a, b, c), dt.date(2026, 11, 1)), a)
        self.assertIsNone(routine_on((a, b, c), dt.date(2026, 10, 31)))

    def test_streak(self) -> None:
        spans = (span(utc(2026, 10, 5, 8), None, MON_WED_FRI),)
        finished = frozenset(
            dt.date(2026, 10, day)
            for day in (
                5,
                7,
                9,
                12,
                14,
                16,
                19,
            )  # weeks of Oct 5 and 12 met; Oct 19 not
        ) | frozenset(
            {
                dt.date(2026, 10, 26),
                dt.date(2026, 10, 28),
                dt.date(2026, 10, 30),
                dt.date(2026, 10, 31),
            },
        )
        history = TrainingHistory(spans=spans, finished_dates=finished)
        self.assertEqual(history.week_streak(dt.date(2026, 10, 5)), 1)
        self.assertEqual(history.week_streak(dt.date(2026, 10, 12)), 2)
        self.assertEqual(history.week_streak(dt.date(2026, 10, 19)), 2)
        self.assertEqual(history.week_streak(dt.date(2026, 10, 26)), 1)
        self.assertEqual(history.week_streak(dt.date(2026, 11, 2)), 1)
        self.assertEqual(history.completed_sessions(dt.date(2026, 10, 26)), 4)

    def test_no_routine(self) -> None:
        history = TrainingHistory(spans=(), finished_dates=frozenset())
        self.assertEqual(history.scheduled_sessions(dt.date(2026, 11, 2)), 0)
        self.assertEqual(history.week_streak(dt.date(2026, 11, 2)), 0)


class SummaryApiTests(ApiTestCase):
    def summary(self, week_start: str) -> dict:
        response = self.get('/progress/summary', weekStart=week_start)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def finish_on(self, *days: dt.datetime) -> None:
        for moment in days:
            with time_machine.travel(moment, tick=False):
                response = self.post(
                    f'/workout-logs/{moment.date().isoformat()}/finish',
                )
                self.assertEqual(response.status_code, 200, response.content)

    def test_validation(self) -> None:
        self.register()
        self.assert_error(
            self.get('/progress/summary', weekStart='2026-10-27'),
            400,
            'VALIDATION_ERROR',
            ['weekStart'],
        )
        self.assert_error(
            self.get('/progress/summary'),
            400,
            'VALIDATION_ERROR',
            ['weekStart'],
        )

    def test_zeros_without_sessions(self) -> None:
        self.register()
        self.assertEqual(
            self.summary('2026-10-26'),
            {
                'weekStart': '2026-10-26',
                'completedSessions': 0,
                'scheduledSessions': 0,
                'weekStreak': 0,
            },
        )

    def test_weeks_streak_and_mid_week_regeneration(self) -> None:
        with time_machine.travel(utc(2026, 10, 12, 7), tick=False):
            self.register()
            self.onboard()
            self.generate_routine()  # Monday, Wednesday, Friday
            self.assertEqual(
                self.summary('2026-10-12')['scheduledSessions'],
                3,
            )  # future days count

        self.finish_on(utc(2026, 10, 12, 9), utc(2026, 10, 14, 9), utc(2026, 10, 16, 9))
        self.finish_on(utc(2026, 10, 19, 9), utc(2026, 10, 21, 9), utc(2026, 10, 23, 9))
        self.finish_on(utc(2026, 10, 26, 9))
        self.finish_on(utc(2026, 11, 2, 9), utc(2026, 11, 4, 9), utc(2026, 11, 6, 9))

        with time_machine.travel(utc(2026, 11, 7, 9), tick=False):
            self.assertEqual(
                self.summary('2026-11-02'),
                {
                    'weekStart': '2026-11-02',
                    'completedSessions': 3,
                    'scheduledSessions': 3,
                    'weekStreak': 1,
                },
            )
            self.assertEqual(self.summary('2026-10-19')['weekStreak'], 2)
            self.assertEqual(
                self.summary('2026-10-26'),
                {
                    'weekStart': '2026-10-26',
                    'completedSessions': 1,
                    'scheduledSessions': 3,
                    'weekStreak': 2,
                },
            )
            self.assertEqual(self.summary('2026-10-05')['scheduledSessions'], 0)

        # Wednesday Nov 11: regenerate to Tuesday, Thursday, Saturday.
        def tue_thu_sat(task: client.GenerationTask) -> dict:
            data = fake_weekly_routine(task)
            days = data['days']
            days[0], days[1] = (
                {**days[1], 'day_of_week': 'MONDAY'},
                {**days[0], 'day_of_week': 'TUESDAY'},
            )
            days[2], days[3] = (
                {**days[3], 'day_of_week': 'WEDNESDAY'},
                {**days[2], 'day_of_week': 'THURSDAY'},
            )
            days[4], days[5] = (
                {**days[5], 'day_of_week': 'FRIDAY'},
                {**days[4], 'day_of_week': 'SATURDAY'},
            )
            return data

        self.finish_on(utc(2026, 11, 9, 9))
        with time_machine.travel(utc(2026, 11, 11, 10), tick=False):
            FakeGenerationClient.responders[client.WEEKLY_ROUTINE] = tue_thu_sat
            self.generate_routine()
            # Monday (old routine) + Thursday + Saturday (new routine).
            self.assertEqual(self.summary('2026-11-09')['scheduledSessions'], 3)
            # Past weeks keep the routine that was active then.
            self.assertEqual(self.summary('2026-11-02')['scheduledSessions'], 3)
        self.finish_on(utc(2026, 11, 12, 9), utc(2026, 11, 14, 9))
        with time_machine.travel(utc(2026, 11, 15, 9), tick=False):
            self.assertEqual(
                self.summary('2026-11-09'),
                {
                    'weekStart': '2026-11-09',
                    'completedSessions': 3,
                    'scheduledSessions': 3,
                    'weekStreak': 2,
                },
            )
