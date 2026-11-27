"""DAO for physical gold bars and related custody lookups."""

from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldBar, PurityMaster, Refiner, Vault
from backend.src.constants.enums import GoldBarStatus


class GoldCustodyDAO:
    @staticmethod
    async def get_bar_by_id(session: AsyncSession, bar_id: int) -> Optional[GoldBar]:
        return (
            await session.execute(select(GoldBar).where(GoldBar.id == bar_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_bar_by_serial(
        session: AsyncSession, serial_number: str
    ) -> Optional[GoldBar]:
        return (
            await session.execute(
                select(GoldBar).where(GoldBar.serial_number == serial_number)
            )
        ).scalar_one_or_none()

    @staticmethod
    async def get_vault(session: AsyncSession, vault_id: int) -> Optional[Vault]:
        return (
            await session.execute(select(Vault).where(Vault.id == vault_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_refiner(session: AsyncSession, refiner_id: int) -> Optional[Refiner]:
        return (
            await session.execute(select(Refiner).where(Refiner.id == refiner_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_purity(session: AsyncSession, purity_id: int) -> Optional[PurityMaster]:
        return (
            await session.execute(select(PurityMaster).where(PurityMaster.id == purity_id))
        ).scalar_one_or_none()

    @staticmethod
    async def create_bar(session: AsyncSession, bar: GoldBar) -> GoldBar:
        session.add(bar)
        await session.flush()
        return bar

    @staticmethod
    async def list_bars(
        session: AsyncSession, *, status: Optional[str] = None
    ) -> Sequence[GoldBar]:
        stmt = select(GoldBar).order_by(desc(GoldBar.created_at))
        if status:
            stmt = stmt.where(GoldBar.status == status)
        return (await session.execute(stmt)).scalars().all()

    @staticmethod
    async def total_verified_fine_grams(session: AsyncSession) -> Decimal:
        stmt = select(func.coalesce(func.sum(GoldBar.fine_weight_grams), 0)).where(
            GoldBar.status.in_(
                [GoldBarStatus.VERIFIED.value, GoldBarStatus.MINTED.value]
            ),
            GoldBar.is_encumbered.is_(False),
        )
        val = (await session.execute(stmt)).scalar_one()
        return Decimal(str(val))
