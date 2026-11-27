"""Unit tests for succession/rules/faraid_calculator.py."""

from decimal import Decimal
import pytest

from backend.src.constants.enums import HeirRelationship
from backend.src.errors.exceptions import ValidationError
from backend.src.modules.succession.rules.faraid_calculator import (
    HeirInput,
    calculate_faraid_shares,
)


def test_faraid_wife_son_daughter_sums_to_10000():
    heirs = [
        HeirInput("Amina", HeirRelationship.SPOUSE_WIFE, "0x" + "1" * 40),
        HeirInput("Ali", HeirRelationship.SON, "0x" + "2" * 40),
        HeirInput("Fatima", HeirRelationship.DAUGHTER, "0x" + "3" * 40),
    ]
    allocs = calculate_faraid_shares(
        heirs=heirs, total_estate_grams=Decimal("100.0000")
    )
    assert sum(a.share_bps for a in allocs) == 10000
    assert allocs[0].share_bps == 1250  # Wife 1/8
    # Son gets 2x daughter from remaining 8750 bps
    assert allocs[1].share_bps > allocs[2].share_bps
    assert sum(a.allocated_grams for a in allocs) == Decimal("100.0000")


def test_faraid_husband_mother_two_daughters_sums_to_10000():
    heirs = [
        HeirInput("Omar", HeirRelationship.SPOUSE_HUSBAND, "0x" + "1" * 40),
        HeirInput("Khadija", HeirRelationship.MOTHER, "0x" + "2" * 40),
        HeirInput("Sara", HeirRelationship.DAUGHTER, "0x" + "3" * 40),
        HeirInput("Zara", HeirRelationship.DAUGHTER, "0x" + "4" * 40),
    ]
    allocs = calculate_faraid_shares(
        heirs=heirs, total_estate_grams=Decimal("80.0000")
    )
    assert sum(a.share_bps for a in allocs) == 10000
    assert allocs[0].share_bps == 2500  # Husband 1/4
    assert allocs[1].share_bps == 1667  # Mother 1/6
    assert sum(a.allocated_grams for a in allocs) == Decimal("80.0000")


def test_faraid_father_mother_two_sons_sums_to_10000():
    heirs = [
        HeirInput("Father", HeirRelationship.FATHER, "0x" + "1" * 40),
        HeirInput("Mother", HeirRelationship.MOTHER, "0x" + "2" * 40),
        HeirInput("Son1", HeirRelationship.SON, "0x" + "3" * 40),
        HeirInput("Son2", HeirRelationship.SON, "0x" + "4" * 40),
    ]
    allocs = calculate_faraid_shares(
        heirs=heirs, total_estate_grams=Decimal("60.0000")
    )
    assert sum(a.share_bps for a in allocs) == 10000
    assert sum(a.allocated_grams for a in allocs) == Decimal("60.0000")


def test_faraid_rejects_empty_heirs():
    with pytest.raises(ValidationError):
        calculate_faraid_shares(heirs=[], total_estate_grams=Decimal("10.0000"))
