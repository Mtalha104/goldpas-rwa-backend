"""Average-cost accounting for an investor's gold.

Walks the transaction history oldest-first and keeps a running cost of the
grams still held:

- BUY            adds the grams and the rupees paid.
- Transfer in    adds the grams at their market value on the day received.
- Transfer out   removes grams at the current average cost (no gain or loss).
- Cash-out       removes grams at the average cost; the payout minus that cost
                 is a *realised* gain or loss.

So selling gold and buying again never shows the old money as a loss: only
gold you still hold is compared with what it cost you.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional

ZERO = Decimal("0")
Q2 = Decimal("0.01")


@dataclass(frozen=True)
class CostBasis:
    cost_basis_pkr: Decimal  # what the gold you still hold cost you
    realized_pnl_pkr: Decimal  # gain/loss already locked in by cash-outs
    total_bought_pkr: Decimal  # all rupees ever spent buying
    total_cashed_out_pkr: Decimal  # all rupees ever received from cash-outs


def compute_cost_basis(
    txs: Iterable,
    *,
    user_id: int,
    balance_grams: Decimal,
    current_rate: Decimal,
) -> CostBasis:
    ordered = sorted(txs, key=lambda t: (getattr(t, "created_at", None) or 0, getattr(t, "id", 0) or 0))
    grams = ZERO
    cost = ZERO
    realized = ZERO
    bought = ZERO
    cashed = ZERO

    def avg() -> Decimal:
        return cost / grams if grams > 0 else ZERO

    for t in ordered:
        g = Decimal(str(t.grams or 0))
        pkr = Decimal(str(t.pkr_amount or 0))
        rate = Decimal(str(getattr(t, "rate_pkr_per_gram", 0) or 0))
        kind = str(t.tx_type)
        out_of_mine = getattr(t, "from_user_id", None) == user_id

        if kind == "BUY":
            grams += g
            cost += pkr
            bought += pkr
        elif kind == "REDEEM":
            taken = min(g, grams)
            basis = avg() * taken
            realized += pkr - basis
            cashed += pkr
            cost -= basis
            grams -= taken
        elif kind == "P2P_TRANSFER":
            if out_of_mine:
                taken = min(g, grams)
                cost -= avg() * taken
                grams -= taken
            else:
                grams += g
                cost += g * rate
        grams = max(grams, ZERO)
        cost = max(cost, ZERO)

    # History can differ slightly from the ledger balance (e.g. seeded data):
    # value the real balance at the running average cost.
    unit: Optional[Decimal] = avg() if grams > 0 else (current_rate if balance_grams > 0 else ZERO)
    basis = (unit * balance_grams) if balance_grams > 0 else ZERO

    return CostBasis(
        cost_basis_pkr=basis.quantize(Q2),
        realized_pnl_pkr=realized.quantize(Q2),
        total_bought_pkr=bought.quantize(Q2),
        total_cashed_out_pkr=cashed.quantize(Q2),
    )
