"""Pure KPI calculation rules for the Wallboard dashboard."""

from decimal import Decimal, ROUND_HALF_UP


def compute_backing_ratio_percent(
    *, verified_vault_grams: Decimal, circulating_igld_grams: Decimal
) -> Decimal:
    """Compute physical gold backing ratio percentage (100.00% when fully backed)."""
    if circulating_igld_grams <= Decimal("0"):
        return Decimal("100.00") if verified_vault_grams >= Decimal("0") else Decimal("0.00")
    ratio = (verified_vault_grams / circulating_igld_grams) * Decimal("100")
    return ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
