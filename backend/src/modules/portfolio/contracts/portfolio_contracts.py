"""Portfolio contracts & compliance state DTOs."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PortfolioTransferReceipt:
    from_user_id: int
    to_user_id: int
    grams: Decimal
    tx_hash: str
