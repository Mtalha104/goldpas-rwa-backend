"""Controller for Settlement endpoints."""

from typing import Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import RedemptionRequest, User
from backend.src.modules.settlement.schemas.settlement_schemas import (
    BankClearingCallbackIn,
    RedeemRequestIn,
)
from backend.src.modules.settlement.services.settlement_service import SettlementService


class SettlementController:
    @staticmethod
    async def request_redemption(
        session: AsyncSession, *, investor: User, payload: RedeemRequestIn
    ) -> RedemptionRequest:
        return await SettlementService.request_redemption(
            session, investor=investor, payload=payload
        )

    @staticmethod
    async def clear_payout(
        session: AsyncSession,
        *,
        redemption_id: int,
        treasury_admin: User,
        payload: BankClearingCallbackIn,
    ) -> RedemptionRequest:
        return await SettlementService.clear_bank_payout(
            session,
            redemption_id=redemption_id,
            treasury_admin=treasury_admin,
            payload=payload,
        )

    @staticmethod
    async def list_redemptions(
        session: AsyncSession,
        *,
        user_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> Sequence[RedemptionRequest]:
        return await SettlementService.list_redemptions(
            session, user_id=user_id, status=status
        )
