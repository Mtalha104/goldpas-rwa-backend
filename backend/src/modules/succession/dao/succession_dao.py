"""DAO for Shariah Faraid succession cases and heirs."""

from typing import Optional, Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import SuccessionCase, SuccessionHeir, User


class SuccessionDAO:
    @staticmethod
    async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
        return (
            await session.execute(select(User).options(selectinload(User.role)).where(User.id == user_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_user_by_wallet(session: AsyncSession, wallet: str) -> Optional[User]:
        return (
            await session.execute(select(User).where(func.lower(User.wallet_address) == (wallet or "").lower()))
        ).scalars().first()

    @staticmethod
    async def create_case(
        session: AsyncSession, case: SuccessionCase
    ) -> SuccessionCase:
        session.add(case)
        await session.flush()
        return case

    @staticmethod
    async def get_case(
        session: AsyncSession, case_id: int, *, lock: bool = False
    ) -> Optional[SuccessionCase]:
        stmt = (
            select(SuccessionCase)
            .options(selectinload(SuccessionCase.heirs))
            .where(SuccessionCase.id == case_id)
        )
        if lock:
            stmt = stmt.with_for_update()
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def open_case_for(session: AsyncSession, user_id: int) -> Optional[SuccessionCase]:
        """An existing case that is not rejected for this person, if any."""
        stmt = select(SuccessionCase).where(
            SuccessionCase.deceased_user_id == user_id, SuccessionCase.status != "REJECTED"
        )
        return (await session.execute(stmt)).scalars().first()

    @staticmethod
    async def add_heir(session: AsyncSession, heir: SuccessionHeir) -> SuccessionHeir:
        session.add(heir)
        await session.flush()
        return heir

    @staticmethod
    async def list_cases(session: AsyncSession) -> Sequence[SuccessionCase]:
        stmt = (
            select(SuccessionCase)
            .options(selectinload(SuccessionCase.heirs))
            .order_by(desc(SuccessionCase.created_at))
        )
        return (await session.execute(stmt)).scalars().all()
