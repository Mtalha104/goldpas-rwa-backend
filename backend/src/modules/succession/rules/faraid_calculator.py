"""Pure Islamic Faraid inheritance calculator producing exact basis points summing to 10000."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import List

from backend.src.constants.enums import HeirRelationship
from backend.src.errors.exceptions import ValidationError

TOTAL_BPS = 10000


@dataclass(frozen=True)
class HeirInput:
    heir_name: str
    relationship: HeirRelationship
    heir_wallet: str


@dataclass(frozen=True)
class HeirAllocation:
    heir_name: str
    relationship: HeirRelationship
    heir_wallet: str
    share_bps: int
    allocated_grams: Decimal


def calculate_faraid_shares(
    *, heirs: List[HeirInput], total_estate_grams: Decimal
) -> List[HeirAllocation]:
    """Compute Islamic Faraid inheritance shares in basis points summing to exactly 10000."""
    if not heirs:
        raise ValidationError("At least one legal heir is required for Faraid calculation")
    if total_estate_grams < Decimal("0"):
        raise ValidationError("Estate grams cannot be negative")

    husbands = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.SPOUSE_HUSBAND]
    wives = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.SPOUSE_WIFE]
    fathers = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.FATHER]
    mothers = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.MOTHER]
    sons = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.SON]
    daughters = [i for i, h in enumerate(heirs) if h.relationship == HeirRelationship.DAUGHTER]

    if len(husbands) > 1:
        raise ValidationError("At most one husband can be listed")
    if husbands and wives:
        raise ValidationError("Cannot list both husband and wife as surviving spouses")
    if len(fathers) > 1 or len(mothers) > 1:
        raise ValidationError("At most one father and one mother can be listed")

    has_children = bool(sons or daughters)
    bps = [0] * len(heirs)

    # 1. Fixed Quranic shares (Ashab al-Furud) using exact 10000 bps base
    if husbands:
        bps[husbands[0]] = 2500 if has_children else 5000

    if wives:
        total_wife_bps = 1250 if has_children else 2500
        per_wife = total_wife_bps // len(wives)
        rem = total_wife_bps - (per_wife * len(wives))
        for idx_pos, idx in enumerate(wives):
            bps[idx] = per_wife + (1 if idx_pos < rem else 0)

    if mothers:
        bps[mothers[0]] = 1667 if has_children else 3333

    if fathers and has_children:
        bps[fathers[0]] = 1667

    allocated_fixed = sum(bps)
    remainder = max(0, TOTAL_BPS - allocated_fixed)

    # 2. Residuary (Asaba) & Daughter fixed shares
    if sons:
        # Sons and daughters share residuary in 2:1 ratio
        total_units = 2 * len(sons) + len(daughters)
        unit_bps = remainder // total_units
        for idx in sons:
            bps[idx] += 2 * unit_bps
        for idx in daughters:
            bps[idx] += unit_bps
    elif daughters:
        # Daughters without sons: 1/2 for 1 daughter, 2/3 for 2+ daughters
        target_daughter_bps = 5000 if len(daughters) == 1 else 6667
        if fathers:
            # Father gets remaining residuary after daughters' fixed share
            actual_daughter_bps = min(target_daughter_bps, remainder)
            per_d = actual_daughter_bps // len(daughters)
            for idx in daughters:
                bps[idx] += per_d
            bps[fathers[0]] += max(0, remainder - (per_d * len(daughters)))
        else:
            # Radd to daughters (all remainder goes to daughters)
            per_d = remainder // len(daughters)
            for idx in daughters:
                bps[idx] += per_d
    elif fathers:
        # No children: father takes entire residuary
        bps[fathers[0]] += remainder
    elif remainder > 0:
        # Radd (proportional return) across existing heirs if no residuary exists
        current_sum = sum(bps)
        if current_sum > 0:
            for i in range(len(bps)):
                bps[i] = (bps[i] * TOTAL_BPS) // current_sum

    # 3. Guarantee exact sum == 10000 bps (assign rounding dust to largest share)
    diff = TOTAL_BPS - sum(bps)
    if diff != 0:
        largest_idx = max(range(len(bps)), key=lambda i: bps[i])
        bps[largest_idx] += diff

    # 4. Compute exact gram allocations
    allocations: List[HeirAllocation] = []
    allocated_grams_sum = Decimal("0.0000")
    for i, heir in enumerate(heirs):
        if i == len(heirs) - 1:
            grams = (total_estate_grams - allocated_grams_sum).quantize(
                Decimal("0.0001"), rounding=ROUND_DOWN
            )
        else:
            grams = (
                (total_estate_grams * Decimal(bps[i])) / Decimal(TOTAL_BPS)
            ).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
            allocated_grams_sum += grams

        allocations.append(
            HeirAllocation(
                heir_name=heir.heir_name,
                relationship=heir.relationship,
                heir_wallet=heir.heir_wallet,
                share_bps=bps[i],
                allocated_grams=grams,
            )
        )

    return allocations
