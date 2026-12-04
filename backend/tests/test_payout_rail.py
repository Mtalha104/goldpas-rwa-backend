"""Unit tests for the automatic bank payout rail."""

from decimal import Decimal

import pytest

from backend.src.errors.exceptions import ValidationError
from backend.src.modules.settlement.rules.payout_rail import send_bank_payout

OK = dict(voucher_number="GPAS-RED-1", burn_tx_hash="0xabc", iban="PK36MEZN0002100101234567", bank_code="MEZN", amount_pkr=Decimal("24377.50"))


def test_reference_is_deterministic_so_a_voucher_cannot_be_paid_twice():
    a = send_bank_payout(**OK)
    b = send_bank_payout(**OK)
    assert a.reference == b.reference
    assert a.reference.startswith("RAAST-MEZN-")


def test_rejects_bad_iban_zero_amount_and_missing_burn():
    with pytest.raises(ValidationError):
        send_bank_payout(**{**OK, "iban": "12345"})
    with pytest.raises(ValidationError):
        send_bank_payout(**{**OK, "amount_pkr": Decimal("0")})
    with pytest.raises(ValidationError):
        send_bank_payout(**{**OK, "burn_tx_hash": ""})
