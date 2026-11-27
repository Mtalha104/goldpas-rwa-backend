"""Unit tests for gold_custody/checks/purity_weight_check.py."""

from decimal import Decimal
import pytest

from backend.src.errors.exceptions import ValidationError
from backend.src.modules.gold_custody.checks.purity_weight_check import (
    compute_and_validate_fine_weight,
)


def test_compute_fine_weight_9999():
    fine = compute_and_validate_fine_weight(
        gross_weight_grams=Decimal("1000.0000"),
        fineness_bps=9999,
    )
    assert fine == Decimal("999.9000")


def test_compute_fine_weight_with_matching_declared_weight():
    fine = compute_and_validate_fine_weight(
        gross_weight_grams=Decimal("500.0000"),
        fineness_bps=9995,
        declared_fine_weight_grams=Decimal("499.7500"),
    )
    assert fine == Decimal("499.7500")


def test_rejects_declared_weight_outside_tolerance():
    with pytest.raises(ValidationError, match="deviates"):
        compute_and_validate_fine_weight(
            gross_weight_grams=Decimal("1000.0000"),
            fineness_bps=9999,
            declared_fine_weight_grams=Decimal("990.0000"),
        )


def test_rejects_below_minimum_mintable_fineness():
    with pytest.raises(ValidationError, match="below minimum mintable threshold"):
        compute_and_validate_fine_weight(
            gross_weight_grams=Decimal("100.0000"),
            fineness_bps=9167,  # 22K
        )


def test_rejects_non_positive_gross_weight():
    with pytest.raises(ValidationError, match="greater than 0"):
        compute_and_validate_fine_weight(
            gross_weight_grams=Decimal("0"),
            fineness_bps=9999,
        )
