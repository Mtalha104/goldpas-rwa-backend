"""Routes for chain vs database reconciliation (Treasury & Compliance)."""

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.rbac import require_roles
from backend.src.platform.reconciliation import service

router = APIRouter(prefix="/api/reconciliation", tags=["Reconciliation"])


class HoldingCheckOut(BaseModel):
    user_id: int
    email: str
    role: str
    wallet: str
    db_grams: Decimal
    chain_grams: Decimal
    difference: Decimal
    matches: bool


class OrphanOut(BaseModel):
    tx_hash: str
    error: Optional[str]
    recorded_at: str


class ReportOut(BaseModel):
    holdings: List[HoldingCheckOut]
    mismatches: int
    orphans: List[OrphanOut]


class ResolveIn(BaseModel):
    note: str = Field(..., min_length=3, max_length=500)


def _out(c: service.HoldingCheck) -> HoldingCheckOut:
    return HoldingCheckOut(
        user_id=c.user_id,
        email=c.email,
        role=c.role,
        wallet=c.wallet,
        db_grams=c.db_grams,
        chain_grams=c.chain_grams,
        difference=c.difference,
        matches=c.matches,
    )


@router.get("/report", response_model=ReportOut)
async def reconciliation_report(
    _: User = Depends(require_roles(RoleName.TREASURY_ADMIN, RoleName.COMPLIANCE_CHECKER)),
    session: AsyncSession = Depends(get_db_session),
):
    checks = await service.check_holdings(session)
    orphans = await service.list_orphans(session)
    return ReportOut(
        holdings=[_out(c) for c in checks],
        mismatches=sum(1 for c in checks if not c.matches),
        orphans=[OrphanOut(**o.__dict__) for o in orphans],
    )


@router.post("/holdings/{user_id}/sync", response_model=HoldingCheckOut)
async def sync_holding(
    user_id: int,
    actor: User = Depends(require_roles(RoleName.TREASURY_ADMIN)),
    session: AsyncSession = Depends(get_db_session),
):
    return _out(await service.sync_holding_from_chain(session, user_id=user_id, actor=actor))


@router.post("/orphans/{tx_hash}/resolve")
async def resolve_orphan(
    tx_hash: str,
    payload: ResolveIn,
    actor: User = Depends(require_roles(RoleName.TREASURY_ADMIN)),
    session: AsyncSession = Depends(get_db_session),
):
    await service.resolve_orphan(session, tx_hash=tx_hash, note=payload.note, actor=actor)
    return {"resolved": tx_hash}
