"""Routes for Shariah Faraid inheritance & wallet freeze."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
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


@router.get("/cases", response_model=List[SuccessionCaseOut])
async def list_succession_cases(
    _: User = Depends(get_current_user),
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
