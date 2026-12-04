"""DAO for investor portfolio holdings and transactions."""

from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import PortfolioHolding, PortfolioTransaction, Role, User
from backend.src.constants.enums import RoleName


class PortfolioDAO:
    @staticmethod
    async def get_or_create_holding(
        session: AsyncSession, user_id: int, *, lock: bool = False
    ) -> PortfolioHolding:
        stmt = select(PortfolioHolding).where(PortfolioHolding.user_id == user_id)
        if lock:
            stmt = stmt.with_for_update()
        holding = (await session.execute(stmt)).scalar_one_or_none()
        if holding is None:
            holding = PortfolioHolding(
                user_id=user_id,
                igld_balance_grams=Decimal("0.0000"),
                pkr_invested=Decimal("0.00"),
            )
            session.add(holding)
            await session.flush()
        return holding

    @staticmethod
    async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
        return (
            await session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_user_by_email(session: AsyncSession, email: str) -> Optional[User]:
        return (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

    @staticmethod
    async def get_user_by_wallet(session: AsyncSession, wallet: str) -> Optional[User]:
        stmt = select(User).where(func.lower(User.wallet_address) == wallet.lower())
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_treasury_admin(session: AsyncSession) -> Optional[User]:
        stmt = (
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == RoleName.TREASURY_ADMIN.value, User.is_active.is_(True))
            .order_by(User.id.asc())
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def record_transaction(
        session: AsyncSession, tx: PortfolioTransaction
    ) -> PortfolioTransaction:
        session.add(tx)
        await session.flush()
        return tx

    @staticmethod
    async def list_user_transactions(
        session: AsyncSession, user_id: int, limit: int = 50
    ) -> Sequence[PortfolioTransaction]:
        stmt = (
            select(PortfolioTransaction)
            .where(
                or_(
                    PortfolioTransaction.from_user_id == user_id,
                    PortfolioTransaction.to_user_id == user_id,
                )
            )
            .order_by(desc(PortfolioTransaction.created_at))
            .limit(limit)
        )
        return (await session.execute(stmt)).scalars().all()
