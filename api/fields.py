"""Strict serializer fields for JSON input."""

from decimal import Decimal

from rest_framework import serializers


class StrictIntegerField(serializers.IntegerField):
    """An integer that must arrive as a JSON number, never as a string or boolean."""

    def to_internal_value(self, data: object) -> int:
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            self.fail('invalid')
        if isinstance(data, float) and not data.is_integer():
            self.fail('invalid')
        return super().to_internal_value(data)


class StrictBooleanField(serializers.BooleanField):
    """A boolean that must arrive as JSON `true` or `false`."""

    def to_internal_value(self, data: object) -> bool:
        if not isinstance(data, bool):
            self.fail('invalid', input=data)
        return data


class OptionalTextField(serializers.CharField):
    """Free text that may be omitted, null or blank; stored as '' when empty."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault('required', False)
        kwargs.setdefault('allow_null', True)
        kwargs.setdefault('allow_blank', True)
        super().__init__(**kwargs)

    def to_internal_value(self, data: object) -> str:
        return super().to_internal_value(data).strip()

    def validate_empty_values(self, data: object) -> tuple[bool, object]:
        if data is None:
            return True, ''
        return super().validate_empty_values(data)


class OneDecimalField(serializers.Field):
    """A JSON number with at most one decimal place, within a range."""

    default_error_messages = {  # noqa: RUF012
        'invalid': 'A number is required.',
        'precision': 'At most one decimal place is allowed.',
        'range': 'Must be between {min_value} and {max_value}.',
    }

    def __init__(
        self,
        *,
        min_value: Decimal,
        max_value: Decimal,
        **kwargs: object,
    ) -> None:
        super().__init__(**kwargs)
        self.min_value = min_value
        self.max_value = max_value

    def to_internal_value(self, data: object) -> Decimal:
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            self.fail('invalid')
        value = Decimal(str(data))
        if not value.is_finite():
            self.fail('invalid')
        exponent = value.normalize().as_tuple().exponent
        if isinstance(exponent, int) and exponent < -1:
            self.fail('precision')
        if not self.min_value <= value <= self.max_value:
            self.fail('range', min_value=self.min_value, max_value=self.max_value)
        return value.quantize(Decimal('0.1'))

    def to_representation(self, value: Decimal) -> float:
        return float(value)
