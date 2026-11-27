"""Pure domain check ensuring physical gold bar is free of liens/encumbrances."""

from backend.src.errors.exceptions import ValidationError


def validate_unencumbered(*, is_encumbered: bool, serial_number: str) -> None:
    """Reject encumbered/pledged gold bars from custody verification or minting."""
    if is_encumbered:
        raise ValidationError(
            f"Gold bar '{serial_number}' is encumbered and cannot be verified or tokenized."
        )
