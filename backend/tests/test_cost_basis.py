"""Unit tests for average-cost gain/loss accounting."""

from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from backend.src.modules.portfolio.rules.cost_basis import compute_cost_basis

T0 = datetime(2026, 1, 1)
ME, OTHER = 5, 6


def tx(i, kind, grams, pkr, rate, frm=ME, to=None):
    return SimpleNamespace(id=i, tx_type=kind, grams=Decimal(grams), pkr_amount=Decimal(pkr),
                           rate_pkr_per_gram=Decimal(rate), from_user_id=frm, to_user_id=to,
                           created_at=T0 + timedelta(minutes=i))


def test_sell_everything_then_buy_again_is_not_a_loss():
    txs = [
        tx(1, "BUY", "10", "250000", "25000"),
        tx(2, "REDEEM", "10", "330000", "33000"),  # sold all at a profit
        tx(3, "BUY", "1.5", "50000", "33333.33"),  # bought again
    ]
    cb = compute_cost_basis(txs, user_id=ME, balance_grams=Decimal("1.5"), current_rate=Decimal("33333.33"))
    assert cb.cost_basis_pkr == Decimal("50000.00")  # only the gold still held
    assert cb.realized_pnl_pkr == Decimal("80000.00")  # 330,000 - 250,000
    assert cb.total_bought_pkr == Decimal("300000.00")


def test_partial_cash_out_uses_average_cost():
    txs = [
        tx(1, "BUY", "10", "200000", "20000"),
        tx(2, "BUY", "10", "300000", "30000"),  # avg 25,000/g
        tx(3, "REDEEM", "4", "112000", "28000"),
    ]
    cb = compute_cost_basis(txs, user_id=ME, balance_grams=Decimal("16"), current_rate=Decimal("28000"))
    assert cb.cost_basis_pkr == Decimal("400000.00")  # 16 g x 25,000
    assert cb.realized_pnl_pkr == Decimal("12000.00")  # 112,000 - 4 x 25,000


def test_transfers_move_cost_without_gain():
    txs = [
        tx(1, "BUY", "10", "250000", "25000"),
        tx(2, "P2P_TRANSFER", "2", "0", "26000", frm=ME, to=OTHER),  # sent
        tx(3, "P2P_TRANSFER", "1", "0", "30000", frm=OTHER, to=ME),  # received, valued at 30,000
    ]
    cb = compute_cost_basis(txs, user_id=ME, balance_grams=Decimal("9"), current_rate=Decimal("30000"))
    assert cb.cost_basis_pkr == Decimal("230000.00")  # 8 x 25,000 + 30,000
    assert cb.realized_pnl_pkr == Decimal("0.00")
