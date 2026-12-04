"""DAO for IGLD token minting records and supply metrics."""

from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldBar, MintRecord, RedemptionRequest
from backend.src.constants.enums import RedemptionStatus


class TokenizationDAO:
    @staticmethod
    async def get_bar(session: AsyncSession, bar_id: int, *, lock: bool = False) -> Optional[GoldBar]:
        stmt = select(GoldBar).where(GoldBar.id == bar_id)
        if lock:
            stmt = stmt.with_for_update()
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_bar_minted_grams(session: AsyncSession, bar_id: int) -> Decimal:
        stmt = select(func.coalesce(func.sum(MintRecord.minted_grams), 0)).where(
            MintRecord.gold_bar_id == bar_id
        )
        return Decimal(str((await session.execute(stmt)).scalar_one()))

    @staticmethod
    async def total_minted_grams(session: AsyncSession) -> Decimal:
        stmt = select(func.coalesce(func.sum(MintRecord.minted_grams), 0))
        return Decimal(str((await session.execute(stmt)).scalar_one()))

    @staticmethod
    async def total_burned_grams(session: AsyncSession) -> Decimal:
        stmt = select(func.coalesce(func.sum(RedemptionRequest.grams_redeemed), 0)).where(
            RedemptionRequest.status.in_(
                [RedemptionStatus.BURNED_ON_CHAIN.value, RedemptionStatus.CLEARED.value]
            )
        )
        return Decimal(str((await session.execute(stmt)).scalar_one()))

    @staticmethod
    async def create_mint_record(session: AsyncSession, record: MintRecord) -> MintRecord:
        session.add(record)
        await session.flush()
        return record

    @staticmethod
    async def list_mints(session: AsyncSession, limit: int = 50) -> Sequence[MintRecord]:
        stmt = select(MintRecord).order_by(desc(MintRecord.created_at)).limit(limit)
        return (await session.execute(stmt)).scalars().all()
