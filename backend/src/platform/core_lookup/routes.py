"""Routes for core master lookups and gold PKR/g rate."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.platform.core_lookup.schemas import (
    GoldPriceRateOut,
    MasterLookupBundleOut,
    UpdateGoldRateIn,
)
from backend.src.platform.core_lookup.service import CoreLookupService

router = APIRouter(prefix="/api/lookups", tags=["Core Lookups"])


@router.get("/master", response_model=MasterLookupBundleOut)
async def get_master_lookups(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await CoreLookupService.get_bundle(session)


@router.get("/gold-rate", response_model=GoldPriceRateOut)
async def get_current_gold_rate(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await CoreLookupService.get_current_pkr_rate(session)


@router.post("/gold-rate", response_model=GoldPriceRateOut)
async def update_gold_rate(
    payload: UpdateGoldRateIn,
    actor: User = Depends(require_roles(RoleName.TREASURY_ADMIN)),
    session: AsyncSession = Depends(get_db_session),
):
    return await CoreLookupService.update_pkr_rate(session, actor, payload)
