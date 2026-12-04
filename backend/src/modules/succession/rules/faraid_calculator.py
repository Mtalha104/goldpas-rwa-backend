"""Islamic inheritance (Faraid) calculator — Hanafi school.

Supported heirs: husband, wife/wives, father, mother, sons, daughters,
full brothers and full sisters.
Shares are computed with exact fractions, then converted to basis points
(summing to exactly 10,000) and grams.

Rules (Qur'an 4:11-12 and standard Hanafi practice):
  * Husband 1/2, or 1/4 with children. Wives together 1/4, or 1/8 with children.
  * Mother 1/6 with children or with two or more siblings; otherwise 1/3 —
    except "Umariyyatayn":
    with a spouse and the father (no children) she takes 1/3 of what is left
    after the spouse.
  * Father 1/6 with a son; 1/6 + the remainder with only daughters;
    the whole remainder with no children.
  * Daughters with no son: one 1/2, two or more share 2/3.
  * Sons and daughters together take the remainder, a son twice a daughter.
  * Full brothers and sisters inherit only if there is no son and no father.
    Brothers (with any sisters) take the remainder 2:1. Sisters alone: one 1/2,
    two or more 2/3 — but with daughters they take the remainder instead.
    Siblings still reduce the mother to 1/6 even when they are excluded.
  * 'Awl: if fixed shares exceed the estate, all are reduced proportionally.
  * Radd: a remainder with no residuary heir returns to the fixed-share heirs
    in proportion to their shares — never to a spouse, unless the spouse is
    the only heir.
Half-siblings, grandparents and grandchildren are not modelled; such cases
must be referred to a mufti.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from fractions import Fraction
from typing import Dict, List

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


def compute_fractions(relationships: List[HeirRelationship]) -> List[Fraction]:
    """Return each heir's exact share of the whole estate (sums to 1)."""
    R = HeirRelationship
    idx: Dict[R, List[int]] = {r: [] for r in R}
    for i, r in enumerate(relationships):
        idx[R(r)].append(i)

    husbands, wives = idx[R.SPOUSE_HUSBAND], idx[R.SPOUSE_WIFE]
    fathers, mothers = idx[R.FATHER], idx[R.MOTHER]
    sons, daughters = idx[R.SON], idx[R.DAUGHTER]
    brothers, sisters = idx[R.BROTHER], idx[R.SISTER]

    if len(husbands) > 1:
        raise ValidationError("At most one husband can be listed")
    if husbands and wives:
        raise ValidationError("Cannot list both husband and wife as surviving spouses")
    if len(wives) > 4:
        raise ValidationError("At most four wives can be listed")
    if len(fathers) > 1 or len(mothers) > 1:
        raise ValidationError("At most one father and one mother can be listed")

    children = bool(sons or daughters)
    many_siblings = len(brothers) + len(sisters) >= 2
    siblings_inherit = not sons and not fathers
    share = [Fraction(0)] * len(relationships)
    spouse_total = Fraction(0)

    # 1. Fixed shares (ashab al-furud)
    if husbands:
        spouse_total = Fraction(1, 4) if children else Fraction(1, 2)
        share[husbands[0]] = spouse_total
    if wives:
        spouse_total = Fraction(1, 8) if children else Fraction(1, 4)
        for i in wives:
            share[i] = spouse_total / len(wives)
    if mothers:
        if children or many_siblings:
            share[mothers[0]] = Fraction(1, 6)
        elif fathers and spouse_total:
            share[mothers[0]] = (1 - spouse_total) / 3  # Umariyyatayn
        else:
            share[mothers[0]] = Fraction(1, 3)
    if fathers and children:
        share[fathers[0]] = Fraction(1, 6)
    if daughters and not sons:
        d_total = Fraction(1, 2) if len(daughters) == 1 else Fraction(2, 3)
        for i in daughters:
            share[i] = d_total / len(daughters)

    # Full sisters as fixed sharers: no son, no father, no brother, no daughter
    if siblings_inherit and sisters and not brothers and not daughters:
        s_total = Fraction(1, 2) if len(sisters) == 1 else Fraction(2, 3)
        for i in sisters:
            share[i] = s_total / len(sisters)

    fixed_total = sum(share, Fraction(0))

    # 2. 'Awl — fixed shares exceed the estate
    if fixed_total > 1:
        return [s / fixed_total for s in share]
    if fixed_total == 0 and not (sons or fathers or (siblings_inherit and (brothers or sisters))):
        raise ValidationError("None of the listed relatives inherits under the supported rules")

    remainder = 1 - fixed_total
    if remainder == 0:
        return share

    # 3. Residuary heirs ('asaba)
    if sons:
        units = 2 * len(sons) + len(daughters)
        for i in sons:
            share[i] += remainder * 2 / units
        for i in daughters:
            share[i] += remainder / units
        return share
    if fathers:
        share[fathers[0]] += remainder
        return share
    if siblings_inherit and brothers:
        units = 2 * len(brothers) + len(sisters)
        for i in brothers:
            share[i] += remainder * 2 / units
        for i in sisters:
            share[i] += remainder / units
        return share
    if siblings_inherit and sisters and daughters:
        # 'asaba ma'a al-ghayr: sisters take the remainder alongside daughters
        for i in sisters:
            share[i] += remainder / len(sisters)
        return share

    # 4. Radd — return the remainder to non-spouse sharers in proportion
    spouse_idx = set(husbands) | set(wives)
    pool = [i for i, s in enumerate(share) if s > 0 and i not in spouse_idx]
    if not pool:
        pool = [i for i, s in enumerate(share) if s > 0]  # spouse is the only heir
    pool_total = sum((share[i] for i in pool), Fraction(0))
    for i in pool:
        share[i] += remainder * share[i] / pool_total
    return share


def _to_bps(fractions: List[Fraction]) -> List[int]:
    """Largest-remainder rounding so the basis points sum to exactly 10,000."""
    raw = [f * TOTAL_BPS for f in fractions]
    bps = [int(r) for r in raw]
    leftover = TOTAL_BPS - sum(bps)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - bps[i]), reverse=True)
    for i in order[:leftover]:
        bps[i] += 1
    return bps


def calculate_faraid_shares(
    *, heirs: List[HeirInput], total_estate_grams: Decimal
) -> List[HeirAllocation]:
    """Compute Faraid shares in basis points (sum 10,000) and grams (sum = estate)."""
    if not heirs:
        raise ValidationError("At least one legal heir is required for Faraid calculation")
    if total_estate_grams < Decimal("0"):
        raise ValidationError("Estate grams cannot be negative")

    fractions = compute_fractions([h.relationship for h in heirs])
    bps = _to_bps(fractions)

    q = Decimal("0.0001")
    grams = [
        (total_estate_grams * Decimal(f.numerator) / Decimal(f.denominator)).quantize(q, rounding=ROUND_DOWN)
        for f in fractions
    ]
    dust = total_estate_grams.quantize(q, rounding=ROUND_DOWN) - sum(grams, Decimal("0"))
    if dust and grams:
        largest = max(range(len(grams)), key=lambda i: fractions[i])
        grams[largest] += dust

    return [
        HeirAllocation(
            heir_name=h.heir_name,
            relationship=h.relationship,
            heir_wallet=h.heir_wallet,
            share_bps=bps[i],
            allocated_grams=grams[i],
        )
        for i, h in enumerate(heirs)
    ]
