"""Pure domain rule for PKR redemption settlement fee calculation."""

from decimal import Decimal, ROUND_HALF_UP

REDEMPTION_FEE_BPS = 50  # 0.50%
MIN_FEE_PKR = Decimal("100.00")


def compute_redemption_fee_and_net(
    *, gross_pkr: Decimal, fee_bps: int = REDEMPTION_FEE_BPS
) -> tuple[Decimal, Decimal]:
    """Return (fee_pkr, net_pkr_payout) after applying percentage fee with floor."""
    pct_fee = (
        (gross_pkr * Decimal(fee_bps)) / Decimal(10000)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    fee_pkr = max(pct_fee, MIN_FEE_PKR) if gross_pkr > MIN_FEE_PKR else Decimal("0.00")
    net_pkr = (gross_pkr - fee_pkr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return fee_pkr, net_pkr
