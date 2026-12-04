"""Pure domain rule for PKR redemption settlement fee calculation."""

from decimal import Decimal, ROUND_HALF_UP

from backend.src.errors.exceptions import ValidationError

REDEMPTION_FEE_BPS = 50  # 0.50%
MIN_FEE_PKR = Decimal("100.00")


def compute_redemption_fee_and_net(
    *, gross_pkr: Decimal, fee_bps: int = REDEMPTION_FEE_BPS
) -> tuple[Decimal, Decimal]:
    """Return (fee_pkr, net_pkr_payout) after applying percentage fee with floor."""
    pct_fee = (
        (gross_pkr * Decimal(fee_bps)) / Decimal(10000)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    fee_pkr = max(pct_fee, MIN_FEE_PKR)
    net_pkr = (gross_pkr - fee_pkr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if net_pkr <= Decimal("0"):
        raise ValidationError(
            f"Cash-out too small: the minimum fee is Rs. {MIN_FEE_PKR}, so the gold must be worth more than that."
        )
    return fee_pkr, net_pkr
