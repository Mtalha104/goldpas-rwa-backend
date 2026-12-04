"""Bank payout rail used for automatic PKR settlement.

In production this adapter would call the bank's RAAST / IBFT API. For the
prototype it is a sandbox rail: it validates the request and returns a
deterministic transfer reference derived from the voucher and the on-chain
burn transaction, so the same voucher always gets the same reference and can
never be paid twice.
"""

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal

from backend.src.errors.exceptions import ValidationError

_IBAN = re.compile(r"^PK\d{2}[A-Z0-9]{4}\d{16}$")


@dataclass(frozen=True)
class PayoutResult:
    reference: str
    rail: str


def send_bank_payout(
    *,
    voucher_number: str,
    burn_tx_hash: str,
    iban: str,
    bank_code: str,
    amount_pkr: Decimal,
    rail: str = "RAAST_SANDBOX",
) -> PayoutResult:
    clean_iban = (iban or "").replace(" ", "").upper()
    if not _IBAN.match(clean_iban):
        raise ValidationError(f"Cannot pay out: '{iban}' is not a valid Pakistani IBAN")
    if amount_pkr <= 0:
        raise ValidationError("Cannot pay out a zero or negative amount")
    if not burn_tx_hash:
        raise ValidationError("Cannot pay out before the tokens are burned on-chain")
    digest = hashlib.sha256(f"{voucher_number}:{burn_tx_hash}:{clean_iban}".encode()).hexdigest()[:12].upper()
    return PayoutResult(reference=f"RAAST-{(bank_code or 'BANK').upper()[:6]}-{digest}", rail=rail)
