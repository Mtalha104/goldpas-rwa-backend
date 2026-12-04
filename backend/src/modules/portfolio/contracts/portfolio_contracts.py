"""Portfolio contracts & on-chain transfer adapter."""

from dataclasses import dataclass
from decimal import Decimal

from backend.src.platform.chain_gateway.gateway import chain_gateway


@dataclass(frozen=True)
class PortfolioTransferReceipt:
    from_user_id: int
    to_user_id: int
    grams: Decimal
    tx_hash: str


class PortfolioTokenContract:
    @staticmethod
    def transfer_igld(*, from_wallet: str, to_wallet: str, grams: Decimal) -> str:
        return chain_gateway.transfer_igld(
            from_wallet=from_wallet,
            to_wallet=to_wallet,
            grams=grams,
        )
