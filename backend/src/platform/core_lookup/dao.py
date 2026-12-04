"""DAO for master lookup entities."""

from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import BankMaster, GoldPriceRate, PurityMaster, Refiner, Vault


class CoreLookupDAO:
    @staticmethod
    async def list_vaults(session: AsyncSession) -> Sequence[Vault]:
        return (await session.execute(select(Vault).where(Vault.is_active.is_(True)))).scalars().all()

    @staticmethod
    async def list_refiners(session: AsyncSession) -> Sequence[Refiner]:
        return (await session.execute(select(Refiner).where(Refiner.is_active.is_(True)))).scalars().all()

    @staticmethod
    async def list_purities(session: AsyncSession) -> Sequence[PurityMaster]:
        return (await session.execute(select(PurityMaster))).scalars().all()

    @staticmethod
    async def list_banks(session: AsyncSession) -> Sequence[BankMaster]:
        return (await session.execute(select(BankMaster).where(BankMaster.is_active.is_(True)))).scalars().all()

    @staticmethod
    async def get_latest_gold_rate(session: AsyncSession) -> Optional[GoldPriceRate]:
        stmt = select(GoldPriceRate).order_by(desc(GoldPriceRate.effective_at), desc(GoldPriceRate.id)).limit(1)
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def create_gold_rate(
        session: AsyncSession, *, pkr_per_gram: Decimal, source: str, updated_by: Optional[int]
    ) -> GoldPriceRate:
        rate = GoldPriceRate(pkr_per_gram=pkr_per_gram, source=source, updated_by=updated_by)
        session.add(rate)
        await session.flush()
        return rate
