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
    # 1/4 + 1/6 + 2/3 = 13/12 > 1, so Hanafi 'awl reduces every share by 12/13
    assert allocs[0].share_bps == 2308  # Husband 3/13
    assert allocs[1].share_bps == 1538  # Mother 2/13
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


# --- Hanafi cases verified against classical rules ------------------------------------
from backend.src.modules.succession.rules.faraid_calculator import compute_fractions  # noqa: E402
from fractions import Fraction  # noqa: E402

R = HeirRelationship


def _bps(rels):
    return [a.share_bps for a in calculate_faraid_shares(
        heirs=[HeirInput(heir_name=f"h{i}", relationship=r, heir_wallet="0x" + "1" * 40) for i, r in enumerate(rels)],
        total_estate_grams=Decimal("100"),
    )]


def test_binori_fatwa_widow_son_two_daughters():
    # Jamia Binori Town fatwa 144610101465: 32 shares -> 4 / 14 / 7 / 7
    assert compute_fractions([R.SPOUSE_WIFE, R.SON, R.DAUGHTER, R.DAUGHTER]) == [
        Fraction(4, 32), Fraction(14, 32), Fraction(7, 32), Fraction(7, 32)]


def test_deoband_fatwa_four_sons_two_daughters():
    # Darul Uloom Deoband 786/655/H=05/1435: 10 shares -> 2 per son, 1 per daughter
    assert _bps([R.SON] * 4 + [R.DAUGHTER] * 2) == [2000] * 4 + [1000] * 2


def test_radd_never_goes_to_spouse():
    assert _bps([R.SPOUSE_HUSBAND, R.MOTHER]) == [5000, 5000]


def test_radd_includes_mother_with_daughter():
    assert _bps([R.MOTHER, R.DAUGHTER]) == [2500, 7500]
    assert _bps([R.SPOUSE_WIFE, R.MOTHER, R.DAUGHTER]) == [1250, 2188, 6562]


def test_awl_reduces_all_shares():
    assert _bps([R.SPOUSE_HUSBAND, R.FATHER, R.MOTHER, R.DAUGHTER, R.DAUGHTER]) == [2000, 1333, 1333, 2667, 2667]


def test_umariyyatayn():
    assert _bps([R.SPOUSE_HUSBAND, R.MOTHER, R.FATHER]) == [5000, 1667, 3333]
    assert _bps([R.SPOUSE_WIFE, R.MOTHER, R.FATHER]) == [2500, 2500, 5000]


def test_father_takes_sixth_plus_remainder_with_only_daughters():
    assert compute_fractions([R.FATHER, R.DAUGHTER]) == [Fraction(1, 2), Fraction(1, 2)]


def test_wife_and_brother():
    assert _bps([R.SPOUSE_WIFE, R.BROTHER]) == [2500, 7500]


def test_husband_and_sister():
    assert _bps([R.SPOUSE_HUSBAND, R.SISTER]) == [5000, 5000]


def test_daughter_and_sister_take_remainder_together():
    assert _bps([R.DAUGHTER, R.SISTER]) == [5000, 5000]


def test_brothers_and_sisters_share_two_to_one():
    assert _bps([R.SPOUSE_WIFE, R.BROTHER, R.SISTER]) == [2500, 5000, 2500]


def test_son_or_father_excludes_siblings():
    assert _bps([R.SON, R.BROTHER])[1] == 0
    assert _bps([R.FATHER, R.BROTHER, R.SISTER])[1:] == [0, 0]


def test_two_siblings_reduce_mother_even_when_excluded():
    # mother 1/6, father takes the rest; the brothers inherit nothing
    assert _bps([R.MOTHER, R.FATHER, R.BROTHER, R.BROTHER]) == [1667, 8333, 0, 0]
