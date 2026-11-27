"""Pure domain rule enforcing 1:1 physical gold reserve parity on IGLD minting."""

from decimal import Decimal

from backend.src.errors.exceptions import InsufficientReserveError, ValidationError


def enforce_supply_parity(
    *,
    requested_mint_grams: Decimal,
    bar_fine_weight_grams: Decimal,
    bar_already_minted_grams: Decimal,
    total_verified_vault_grams: Decimal,
    total_circulating_igld_grams: Decimal,
) -> None:
    """Ensure every minted IGLD gram is 1:1 backed by unencumbered verified vault gold."""
    if requested_mint_grams <= Decimal("0"):
        raise ValidationError("Requested mint amount must be greater than 0 grams")

    bar_remaining = bar_fine_weight_grams - bar_already_minted_grams
    if requested_mint_grams > bar_remaining:
        raise InsufficientReserveError(
            f"Requested {requested_mint_grams}g exceeds bar's remaining unminted capacity "
            f"({bar_remaining}g)"
        )

    projected_supply = total_circulating_igld_grams + requested_mint_grams
    if projected_supply > total_verified_vault_grams:
        raise InsufficientReserveError(
            f"Supply parity violation: projected circulating IGLD ({projected_supply}g) "
            f"exceeds verified vault reserves ({total_verified_vault_grams}g)"
        )
