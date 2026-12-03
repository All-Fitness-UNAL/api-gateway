"""Calendar rules shared by the API: Today, ISO dates, weeks and timestamps."""

import datetime as dt
import re

from django.utils import timezone

from api import errors

TODAY_TOLERANCE = dt.timedelta(days=1)
DAYS_IN_WEEK = 7
DAY_NAMES = (
    'MONDAY',
    'TUESDAY',
    'WEDNESDAY',
    'THURSDAY',
    'FRIDAY',
    'SATURDAY',
    'SUNDAY',
)

_ISO_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def server_today() -> dt.date:
    """The server's current UTC date."""
    return timezone.now().astimezone(dt.UTC).date()


def utc_date(moment: dt.datetime) -> dt.date:
    return moment.astimezone(dt.UTC).date()


def today_window() -> tuple[dt.date, dt.date]:
    """The range of dates accepted as Today (server UTC date -1 .. +1 day)."""
    today = server_today()
    return today - TODAY_TOLERANCE, today + TODAY_TOLERANCE


def is_today(day: dt.date) -> bool:
    first, last = today_window()
    return first <= day <= last


def is_future(day: dt.date) -> bool:
    """True for dates after the latest date that can still be Today."""
    return day > today_window()[1]


def parse_iso_date(value: object, field: str) -> dt.date:
    """Parse a `YYYY-MM-DD` string or raise VALIDATION_ERROR for `field`."""
    if isinstance(value, str) and _ISO_DATE.match(value):
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            pass
    message = f'{field} must be a date as YYYY-MM-DD'
    raise errors.validation_error(message, [field])


def week_start(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def week_dates(start: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=offset) for offset in range(DAYS_IN_WEEK)]


def format_instant(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
