"""Pure domain check for physical gold bar purity and fine weight calculation."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from backend.src.errors.exceptions import ValidationError

MIN_MINTABLE_FINENESS_BPS = 9950  # 99.50% (995.0)
MAX_FINENESS_BPS = 10000  # 100.00%
WEIGHT_TOLERANCE_GRAMS = Decimal("0.0500")


def compute_and_validate_fine_weight(
    *,
    gross_weight_grams: Decimal,
    fineness_bps: int,
    declared_fine_weight_grams: Optional[Decimal] = None,
) -> Decimal:
    """Validate gross weight & purity fineness, and compute fine gold grams."""
    if gross_weight_grams <= Decimal("0"):
        raise ValidationError("Gross weight must be greater than 0 grams")

    if fineness_bps < MIN_MINTABLE_FINENESS_BPS or fineness_bps > MAX_FINENESS_BPS:
        raise ValidationError(
            f"Purity fineness {fineness_bps} bps is below minimum mintable threshold "
            f"({MIN_MINTABLE_FINENESS_BPS} bps)"
        )

    computed_fine = (
        (gross_weight_grams * Decimal(fineness_bps)) / Decimal(10000)
    ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    if declared_fine_weight_grams is not None:
        if declared_fine_weight_grams <= Decimal("0"):
            raise ValidationError("Declared fine weight must be greater than 0 grams")
        diff = abs(computed_fine - declared_fine_weight_grams)
        if diff > WEIGHT_TOLERANCE_GRAMS:
            raise ValidationError(
                f"Declared fine weight ({declared_fine_weight_grams}g) deviates from "
                f"computed fine weight ({computed_fine}g) by {diff}g"
            )

    return computed_fine
