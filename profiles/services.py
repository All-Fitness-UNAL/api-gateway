from accounts.models import User
from api import errors
from profiles.models import Profile
from progress.services.weights import latest_weight_kg


def get_profile(user: User) -> Profile | None:
    return Profile.objects.filter(user=user).first()


def save_profile(user: User, fields: dict) -> Profile:
    """Create or fully replace the Profile; never regenerates plans (FR-030)."""
    profile, _ = Profile.objects.update_or_create(user=user, defaults=fields)
    return profile


def require_generation_inputs(user: User) -> tuple[Profile, float]:
    """The Profile and current weight needed to generate a Plan, or VALIDATION_ERROR."""
    profile = get_profile(user)
    if profile is None:
        raise errors.validation_error(
            'A profile is required to generate plans',
            ['profile'],
        )
    weight = latest_weight_kg(user)
    if weight is None:
        raise errors.validation_error(
            'A weight entry is required to generate plans',
            ['currentWeightKg'],
        )
    return profile, weight
