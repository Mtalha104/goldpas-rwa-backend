"""Routes for Shariah Faraid inheritance & wallet freeze."""

from typing import List, Optional

from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import HeirRelationship, RoleName
from backend.src.modules.succession.rules.faraid_calculator import HeirInput, calculate_faraid_shares
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.succession.controllers.succession_controller import (
    SuccessionController,
)
from backend.src.modules.succession.schemas.succession_schemas import (
    ExecuteSuccessionIn,
    SuccessionCaseOut,
)

router = APIRouter(prefix="/api/succession", tags=["Shariah Succession (Faraid)"])


class SharePreviewIn(BaseModel):
    relationships: List[HeirRelationship] = Field(..., min_length=1, max_length=40)
    total_estate_grams: Decimal = Field(default=Decimal("0"), ge=0)


class SharePreviewOut(BaseModel):
    share_bps: List[int]
    allocated_grams: List[Decimal]


@router.post("/preview", response_model=SharePreviewOut)
async def preview_shares(
    payload: SharePreviewIn,
    _: User = Depends(require_roles(RoleName.SHARIAH_OFFICER, RoleName.COMPLIANCE_CHECKER)),
):
    """Live share preview using the same calculator that executes the case."""
    allocs = calculate_faraid_shares(
        heirs=[HeirInput(heir_name=f"heir{i}", relationship=r, heir_wallet="") for i, r in enumerate(payload.relationships)],
        total_estate_grams=payload.total_estate_grams,
    )
    return SharePreviewOut(share_bps=[a.share_bps for a in allocs], allocated_grams=[a.allocated_grams for a in allocs])


@router.get("/cases", response_model=List[SuccessionCaseOut])
async def list_succession_cases(
    _: User = Depends(
        require_roles(RoleName.SHARIAH_OFFICER, RoleName.COMPLIANCE_CHECKER, RoleName.TREASURY_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
):
    return await SuccessionController.list_cases(session)


@router.post("/freeze", response_model=SuccessionCaseOut)
async def initiate_deceased_freeze(
    deceased_user_id: int = Form(...),
    death_cert_file: Optional[UploadFile] = File(default=None),
    frc_doc_file: Optional[UploadFile] = File(default=None),
    shariah_officer: User = Depends(require_roles(RoleName.SHARIAH_OFFICER)),
    session: AsyncSession = Depends(get_db_session),
):
    return await SuccessionController.initiate_freeze(
        session,
        shariah_officer=shariah_officer,
        deceased_user_id=deceased_user_id,
        death_cert_file=death_cert_file,
        frc_doc_file=frc_doc_file,
    )


@router.post("/cases/{case_id}/execute", response_model=SuccessionCaseOut)
async def execute_faraid_split(
    case_id: int,
    payload: ExecuteSuccessionIn,
    shariah_officer: User = Depends(require_roles(RoleName.SHARIAH_OFFICER)),
    session: AsyncSession = Depends(get_db_session),
):
    return await SuccessionController.execute_split(
        session,
        case_id=case_id,
        shariah_officer=shariah_officer,
        payload=payload,
    )
