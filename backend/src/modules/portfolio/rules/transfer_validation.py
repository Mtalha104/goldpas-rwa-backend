"""Pure domain rules for fractional gold buy and P2P transfer compliance."""

from decimal import Decimal, ROUND_DOWN

from backend.src.constants.enums import KYCStatus
from backend.src.errors.exceptions import ComplianceBlockedError, ValidationError


def compute_fractional_grams_from_pkr(
    *, pkr_amount: Decimal, rate_pkr_per_gram: Decimal
) -> Decimal:
    """Convert PKR investment amount into fractional IGLD grams (4 decimal precision)."""
    if pkr_amount <= Decimal("0"):
        raise ValidationError("PKR purchase amount must be greater than 0")
    if rate_pkr_per_gram <= Decimal("0"):
        raise ValidationError("Gold PKR/gram rate must be positive")

    grams = (pkr_amount / rate_pkr_per_gram).quantize(
        Decimal("0.0001"), rounding=ROUND_DOWN
    )
    if grams <= Decimal("0"):
        raise ValidationError("PKR amount is too small to purchase fractional gold")
    return grams


def validate_p2p_transfer(
    *,
    sender_id: int,
    sender_kyc_status: str,
    sender_frozen: bool,
    sender_balance_grams: Decimal,
    receiver_id: int,
    receiver_kyc_status: str,
    receiver_frozen: bool,
    transfer_grams: Decimal,
) -> None:
    """Validate sender & receiver KYC/freeze status and balance for P2P IGLD transfer."""
    if sender_id == receiver_id:
        raise ValidationError("Cannot transfer IGLD to your own account")
    if transfer_grams <= Decimal("0"):
        raise ValidationError("Transfer grams must be greater than 0")
    if sender_frozen:
        raise ComplianceBlockedError("Sender account is frozen")
    if receiver_frozen:
        raise ComplianceBlockedError("Receiver account is frozen")
    if sender_kyc_status != KYCStatus.APPROVED.value:
        raise ComplianceBlockedError("Sender KYC is not approved")
    if receiver_kyc_status != KYCStatus.APPROVED.value:
        raise ComplianceBlockedError("Receiver KYC is not approved")
    if sender_balance_grams < transfer_grams:
        raise ValidationError(
            f"Insufficient IGLD balance: have {sender_balance_grams}g, need {transfer_grams}g"
        )
