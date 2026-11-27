"""DAO for Shariah Faraid succession cases and heirs."""

from typing import Optional, Sequence

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import SuccessionCase, SuccessionHeir, User


class SuccessionDAO:
    @staticmethod
    async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
        return (
            await session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_user_by_wallet(session: AsyncSession, wallet: str) -> Optional[User]:
        return (
            await session.execute(select(User).where(User.wallet_address == wallet))
        ).scalar_one_or_none()

    @staticmethod
    async def create_case(
        session: AsyncSession, case: SuccessionCase
    ) -> SuccessionCase:
        session.add(case)
        await session.flush()
        return case

    @staticmethod
    async def get_case(
        session: AsyncSession, case_id: int
    ) -> Optional[SuccessionCase]:
        stmt = (
            select(SuccessionCase)
            .options(selectinload(SuccessionCase.heirs))
            .where(SuccessionCase.id == case_id)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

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
