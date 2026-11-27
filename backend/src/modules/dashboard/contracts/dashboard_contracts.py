"""Dashboard contracts & DTOs."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class WallboardSnapshot:
    verified_vault_grams: Decimal
    circulating_igld_grams: Decimal
    backing_ratio_pct: Decimal
