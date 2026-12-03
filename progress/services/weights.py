import datetime as dt
from decimal import Decimal

from rest_framework import status

from accounts.models import User
from api import dates, errors
from progress.models import WeightEntry


def latest_weight_kg(user: User) -> float | None:
    entry = WeightEntry.objects.filter(user=user).order_by('-date').first()
    return float(entry.weight_kg) if entry else None


def list_weights(user: User) -> list[WeightEntry]:
    return list(WeightEntry.objects.filter(user=user).order_by('-date'))


def save_weight(user: User, day: dt.date, weight_kg: Decimal) -> WeightEntry:
    """Create or update the single Weight Entry of `day`."""
    if dates.is_future(day):
        raise errors.ApiError(
            status.HTTP_400_BAD_REQUEST,
            errors.FUTURE_DATE,
            'The date is after today',
            ['date'],
        )
    entry, _ = WeightEntry.objects.update_or_create(
        user=user,
        date=day,
        defaults={'weight_kg': weight_kg},
    )
    return entry


def weight_json(entry: WeightEntry) -> dict:
    return {'date': entry.date.isoformat(), 'weightKg': float(entry.weight_kg)}
