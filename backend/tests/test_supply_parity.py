"""Unit tests for tokenization/rules/supply_parity.py."""

from decimal import Decimal
import pytest

from backend.src.errors.exceptions import InsufficientReserveError, ValidationError
from backend.src.modules.tokenization.rules.supply_parity import enforce_supply_parity


def test_supply_parity_allows_exact_1_to_1_mint():
    enforce_supply_parity(
        requested_mint_grams=Decimal("999.9000"),
        bar_fine_weight_grams=Decimal("999.9000"),
        bar_already_minted_grams=Decimal("0.0000"),
        total_verified_vault_grams=Decimal("999.9000"),
        total_circulating_igld_grams=Decimal("0.0000"),
    )


def test_supply_parity_blocks_exceeding_bar_capacity():
    with pytest.raises(InsufficientReserveError, match="exceeds bar's remaining"):
        enforce_supply_parity(
            requested_mint_grams=Decimal("500.0000"),
            bar_fine_weight_grams=Decimal("999.9000"),
            bar_already_minted_grams=Decimal("600.0000"),
            total_verified_vault_grams=Decimal("2000.0000"),
            total_circulating_igld_grams=Decimal("600.0000"),
        )


def test_supply_parity_blocks_exceeding_total_verified_vault_grams():
    with pytest.raises(InsufficientReserveError, match="Supply parity violation"):
        enforce_supply_parity(
            requested_mint_grams=Decimal("500.0000"),
            bar_fine_weight_grams=Decimal("500.0000"),
            bar_already_minted_grams=Decimal("0.0000"),
            total_verified_vault_grams=Decimal("1000.0000"),
            total_circulating_igld_grams=Decimal("600.0000"),
        )


def test_supply_parity_rejects_zero_mint():
    with pytest.raises(ValidationError, match="greater than 0"):
        enforce_supply_parity(
            requested_mint_grams=Decimal("0"),
            bar_fine_weight_grams=Decimal("500.0000"),
            bar_already_minted_grams=Decimal("0"),
            total_verified_vault_grams=Decimal("500.0000"),
            total_circulating_igld_grams=Decimal("0"),
        )
