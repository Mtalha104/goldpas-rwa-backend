"""Compare on-chain IGLD balances with the database and surface orphaned chain transactions.

The blockchain is the source of truth for who owns tokens. The database keeps
a working copy for fast reads. This service finds where the two disagree and
lets Treasury correct the database from the chain.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import PortfolioHolding, SystemLog, User
from backend.db.web3_client import web3_client
from backend.src.errors.exceptions import NotFoundError, ValidationError
from backend.src.platform.chain_gateway.gateway import WEI_PER_GRAM, chain_gateway
from backend.src.platform.system_logs.service import SystemLogService

TOLERANCE = Decimal("0.0001")
Q4 = Decimal("0.0001")


@dataclass
class HoldingCheck:
    user_id: int
    email: str
    role: str
    wallet: str
    db_grams: Decimal
    chain_grams: Decimal
    difference: Decimal  # chain - db

    @property
    def matches(self) -> bool:
        return abs(self.difference) < TOLERANCE


@dataclass
class OrphanTx:
    tx_hash: str
    error: Optional[str]
    recorded_at: str


async def _chain_grams(wallet: str) -> Decimal:
    return (Decimal(chain_gateway.get_igld_balance_wei(wallet)) / WEI_PER_GRAM).quantize(Q4)


async def check_holdings(session: AsyncSession) -> List[HoldingCheck]:
    if not web3_client.is_connected():
        raise ValidationError("Blockchain node is offline — reconciliation needs a live chain")
    users = (
        await session.execute(
            select(User).options(selectinload(User.role)).where(User.wallet_address.is_not(None)).order_by(User.id)
        )
    ).scalars().all()
    holdings = {
        h.user_id: Decimal(str(h.igld_balance_grams))
        for h in (await session.execute(select(PortfolioHolding))).scalars().all()
    }
    out: List[HoldingCheck] = []
    for u in users:
        db = holdings.get(u.id, Decimal("0")).quantize(Q4)
        chain = await _chain_grams(u.wallet_address)
        out.append(
            HoldingCheck(
                user_id=u.id,
                email=u.email,
                role=u.role.name if u.role else "",
                wallet=u.wallet_address,
                db_grams=db,
                chain_grams=chain,
                difference=(chain - db).quantize(Q4),
            )
        )
    return out


async def list_orphans(session: AsyncSession) -> List[OrphanTx]:
    logs = (
        await session.execute(
            select(SystemLog)
            .where(SystemLog.action.in_(["CHAIN_TX_ORPHANED", "CHAIN_TX_ORPHAN_RESOLVED"]))
            .order_by(SystemLog.created_at)
        )
    ).scalars().all()
    open_: dict[str, OrphanTx] = {}
    for log in logs:
        if not log.tx_hash:
            continue
        if log.action == "CHAIN_TX_ORPHANED":
            open_[log.tx_hash] = OrphanTx(
                tx_hash=log.tx_hash,
                error=(log.metadata_json or {}).get("error"),
                recorded_at=log.created_at.isoformat() if log.created_at else "",
            )
        else:
            open_.pop(log.tx_hash, None)
    return list(open_.values())


async def sync_holding_from_chain(session: AsyncSession, *, user_id: int, actor: User) -> HoldingCheck:
    user = (
        await session.execute(select(User).options(selectinload(User.role)).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None or not user.wallet_address:
        raise NotFoundError("User or wallet not found")
    if not web3_client.is_connected():
        raise ValidationError("Blockchain node is offline")
    holding = (
        await session.execute(select(PortfolioHolding).where(PortfolioHolding.user_id == user_id).with_for_update())
    ).scalar_one_or_none()
    if holding is None:
        holding = PortfolioHolding(user_id=user_id, igld_balance_grams=Decimal("0"), pkr_invested=Decimal("0"))
        session.add(holding)
    before = Decimal(str(holding.igld_balance_grams)).quantize(Q4)
    chain = await _chain_grams(user.wallet_address)
    holding.igld_balance_grams = chain
    await session.flush()
    await SystemLogService.record(
        session,
        actor=actor,
        action="HOLDING_SYNCED_FROM_CHAIN",
        module="reconciliation",
        entity_type="USER",
        entity_id=user.id,
        metadata={"before_grams": str(before), "chain_grams": str(chain)},
    )
    return HoldingCheck(user.id, user.email, user.role.name if user.role else "", user.wallet_address, chain, chain, Decimal("0"))


async def resolve_orphan(session: AsyncSession, *, tx_hash: str, note: str, actor: User) -> None:
    if tx_hash not in {o.tx_hash for o in await list_orphans(session)}:
        raise NotFoundError("No open orphaned transaction with that hash")
    await SystemLogService.record(
        session,
        actor=actor,
        action="CHAIN_TX_ORPHAN_RESOLVED",
        module="reconciliation",
        entity_type="CHAIN_TX",
        tx_hash=tx_hash,
        metadata={"note": note},
    )
