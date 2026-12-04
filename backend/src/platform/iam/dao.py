"""DAO for IAM users, roles, and KYC records."""

from typing import Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import Role, User
from backend.src.constants.enums import KYCStatus


class IAMDAO:
    @staticmethod
    async def get_user_by_email(session: AsyncSession, email: str) -> Optional[User]:
        stmt = select(User).options(selectinload(User.role)).where(User.email == email)
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
        stmt = select(User).options(selectinload(User.role)).where(User.id == user_id)
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_user_by_wallet(session: AsyncSession, wallet_address: str) -> Optional[User]:
        stmt = (
            select(User)
            .options(selectinload(User.role))
            .where(func.lower(User.wallet_address) == (wallet_address or "").lower())
        )
        return (await session.execute(stmt)).scalars().first()

    @staticmethod
    async def list_users(
        session: AsyncSession, kyc_status: Optional[str] = None
    ) -> Sequence[User]:
        stmt = select(User).options(selectinload(User.role)).order_by(User.id)
        if kyc_status:
            stmt = stmt.where(User.kyc_status == kyc_status)
        return (await session.execute(stmt)).scalars().all()

    @staticmethod
    async def list_roles(session: AsyncSession) -> Sequence[Role]:
        return (await session.execute(select(Role).order_by(Role.id))).scalars().all()

    @staticmethod
    async def list_pending_kyc(session: AsyncSession) -> Sequence[User]:
        return await IAMDAO.list_users(session, kyc_status=KYCStatus.PENDING.value)
