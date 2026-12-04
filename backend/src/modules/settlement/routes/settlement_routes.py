"""Routes for IGLD PKR redemption & simulated bank clearing."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.errors.exceptions import AuthorizationError
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.settlement.controllers.settlement_controller import (
    SettlementController,
)
from backend.src.modules.settlement.schemas.settlement_schemas import (
    BankClearingCallbackIn,
    RedeemRequestIn,
    RedemptionOut,
)

router = APIRouter(prefix="/api/settlement", tags=["PKR Settlement"])


@router.get("/redemptions", response_model=List[RedemptionOut])
async def list_redemptions(
    status: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    if user.role.name not in {RoleName.INVESTOR.value, RoleName.TREASURY_ADMIN.value, RoleName.COMPLIANCE_CHECKER.value}:
        raise AuthorizationError("Only investors, Treasury and Compliance can view cash-outs")
    uid = user.id if user.role.name == RoleName.INVESTOR.value else None
    return await SettlementController.list_redemptions(
        session, user_id=uid, status=status
    )


@router.post("/redeem", response_model=RedemptionOut)
async def redeem_igld_for_pkr(
    payload: RedeemRequestIn,
    investor: User = Depends(require_roles(RoleName.INVESTOR)),
    session: AsyncSession = Depends(get_db_session),
):
    return await SettlementController.request_redemption(
        session, investor=investor, payload=payload
    )


@router.post("/redemptions/{redemption_id}/clear", response_model=RedemptionOut)
async def clear_pkr_payout(
    redemption_id: int,
    payload: BankClearingCallbackIn,
    treasury_admin: User = Depends(require_roles(RoleName.TREASURY_ADMIN)),
    session: AsyncSession = Depends(get_db_session),
):
    return await SettlementController.clear_payout(
        session,
        redemption_id=redemption_id,
        treasury_admin=treasury_admin,
        payload=payload,
    )
