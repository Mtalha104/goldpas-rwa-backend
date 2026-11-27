"""Routes for physical gold custody registration & Maker-Checker verification."""

from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.gold_custody.controllers.gold_custody_controller import (
    GoldCustodyController,
)
from backend.src.modules.gold_custody.schemas.gold_custody_schemas import (
    GoldBarDecisionIn,
    GoldBarOut,
)

router = APIRouter(prefix="/api/custody", tags=["Gold Custody"])


@router.get("/bars", response_model=List[GoldBarOut])
async def list_gold_bars(
    status: Optional[str] = Query(default=None),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await GoldCustodyController.list_bars(session, status=status)


@router.post("/bars", response_model=GoldBarOut)
async def register_gold_bar(
    serial_number: str = Form(...),
    vault_id: int = Form(...),
    refiner_id: int = Form(...),
    purity_id: int = Form(...),
    gross_weight_grams: Decimal = Form(...),
    declared_fine_weight_grams: Optional[Decimal] = Form(default=None),
    is_encumbered: bool = Form(default=False),
    assay_file: Optional[UploadFile] = File(default=None),
    maker: User = Depends(require_roles(RoleName.VAULT_MAKER)),
    session: AsyncSession = Depends(get_db_session),
):
    return await GoldCustodyController.register_bar(
        session,
        maker=maker,
        serial_number=serial_number,
        vault_id=vault_id,
        refiner_id=refiner_id,
        purity_id=purity_id,
        gross_weight_grams=gross_weight_grams,
        declared_fine_weight_grams=declared_fine_weight_grams,
        is_encumbered=is_encumbered,
        assay_file=assay_file,
    )


@router.post("/bars/{bar_id}/verify", response_model=GoldBarOut)
async def verify_gold_bar(
    bar_id: int,
    payload: GoldBarDecisionIn,
    checker: User = Depends(require_roles(RoleName.COMPLIANCE_CHECKER)),
    session: AsyncSession = Depends(get_db_session),
):
    return await GoldCustodyController.verify_bar(
        session, bar_id=bar_id, checker=checker, payload=payload
    )
