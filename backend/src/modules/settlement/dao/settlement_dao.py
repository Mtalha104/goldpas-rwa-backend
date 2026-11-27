"""DAO for PKR redemption & settlement requests."""

from typing import Optional, Sequence

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import RedemptionRequest


class SettlementDAO:
    @staticmethod
    async def create_redemption(
        session: AsyncSession, req: RedemptionRequest
    ) -> RedemptionRequest:
        session.add(req)
        await session.flush()
        return req

    @staticmethod
    async def get_by_id(
        session: AsyncSession, redemption_id: int
    ) -> Optional[RedemptionRequest]:
        return (
            await session.execute(
                select(RedemptionRequest).where(RedemptionRequest.id == redemption_id)
            )
        ).scalar_one_or_none()

    @staticmethod
    async def get_by_voucher(
        session: AsyncSession, voucher_number: str
    ) -> Optional[RedemptionRequest]:
        return (
            await session.execute(
                select(RedemptionRequest).where(
                    RedemptionRequest.voucher_number == voucher_number
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def list_redemptions(
        session: AsyncSession,
        *,
        user_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> Sequence[RedemptionRequest]:
        stmt = select(RedemptionRequest).order_by(desc(RedemptionRequest.created_at))
        if user_id is not None:
            stmt = stmt.where(RedemptionRequest.user_id == user_id)
        if status:
            stmt = stmt.where(RedemptionRequest.status == status)
        return (await session.execute(stmt)).scalars().all()
