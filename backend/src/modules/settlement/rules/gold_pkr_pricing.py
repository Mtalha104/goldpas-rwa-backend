"""Pure domain rule for valuing redeemed IGLD grams in PKR."""

from decimal import Decimal, ROUND_HALF_UP

from backend.src.errors.exceptions import ValidationError


def compute_gross_pkr_value(
    *, grams: Decimal, rate_pkr_per_gram: Decimal
) -> Decimal:
    """Compute gross PKR redemption value rounded to 2 decimal places."""
    if grams <= Decimal("0"):
        raise ValidationError("Redemption grams must be greater than 0")
    if rate_pkr_per_gram <= Decimal("0"):
        raise ValidationError("PKR per gram rate must be positive")
    return (grams * rate_pkr_per_gram).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
