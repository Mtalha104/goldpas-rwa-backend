"""DAO for Wallboard KPIs and recent on-chain audit transactions."""

from decimal import Decimal
from typing import Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldBar, MintRecord, RedemptionRequest, SystemLog
from backend.src.constants.enums import GoldBarStatus, RedemptionStatus


class DashboardDAO:
    @staticmethod
    async def get_verified_vault_grams(session: AsyncSession) -> Decimal:
        stmt = select(func.coalesce(func.sum(GoldBar.fine_weight_grams), 0)).where(
            GoldBar.status.in_([GoldBarStatus.VERIFIED.value, GoldBarStatus.MINTED.value]),
            GoldBar.is_encumbered.is_(False),
        )
        return Decimal(str((await session.execute(stmt)).scalar_one()))

    @staticmethod
    async def get_circulating_igld_grams(session: AsyncSession) -> Decimal:
        minted_stmt = select(func.coalesce(func.sum(MintRecord.minted_grams), 0))
        burned_stmt = select(
            func.coalesce(func.sum(RedemptionRequest.grams_redeemed), 0)
        ).where(
            RedemptionRequest.status.in_(
                [RedemptionStatus.BURNED_ON_CHAIN.value, RedemptionStatus.CLEARED.value]
            )
        )
        minted = Decimal(str((await session.execute(minted_stmt)).scalar_one()))
        burned = Decimal(str((await session.execute(burned_stmt)).scalar_one()))
        return max(Decimal("0.0000"), minted - burned)

    @staticmethod
    async def get_recent_tx_logs(
        session: AsyncSession, limit: int = 15
    ) -> Sequence[SystemLog]:
        stmt = (
            select(SystemLog)
            .where(SystemLog.tx_hash.is_not(None))
            .order_by(desc(SystemLog.created_at))
            .limit(limit)
        )
        return (await session.execute(stmt)).scalars().all()
