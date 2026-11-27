"""Controller for Portfolio endpoints."""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import PortfolioTransaction, User
from backend.src.modules.portfolio.schemas.portfolio_schemas import (
    BuyFractionalGoldIn,
    P2PTransferIn,
    PortfolioSummaryOut,
)
from backend.src.modules.portfolio.services.portfolio_service import PortfolioService


class PortfolioController:
    @staticmethod
    async def get_summary(session: AsyncSession, *, user: User) -> PortfolioSummaryOut:
        return await PortfolioService.get_summary(session, user=user)

    @staticmethod
    async def buy(
        session: AsyncSession, *, investor: User, payload: BuyFractionalGoldIn
    ) -> PortfolioTransaction:
        return await PortfolioService.buy_fractional_gold(
            session, investor=investor, payload=payload
        )

    @staticmethod
    async def transfer(
        session: AsyncSession, *, sender: User, payload: P2PTransferIn
    ) -> PortfolioTransaction:
        return await PortfolioService.p2p_transfer(
            session, sender=sender, payload=payload
        )
