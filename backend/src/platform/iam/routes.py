"""FastAPI routes for IAM, Auth, and KYC Compliance."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.platform.iam.controller import IAMController
from backend.src.platform.iam.schemas import (
    KYCReviewRequest,
    LoginRequest,
    RoleOut,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/iam", tags=["IAM & KYC"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
):
    return await IAMController.login(session, payload)


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/roles", response_model=List[RoleOut])
async def list_roles(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await IAMController.list_roles(session)


@router.get("/users", response_model=List[UserOut])
async def list_users(
    kyc_status: Optional[str] = Query(default=None),
    _: User = Depends(
        require_roles(
            RoleName.COMPLIANCE_CHECKER,
            RoleName.TREASURY_ADMIN,
            RoleName.SHARIAH_OFFICER,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
):
    return await IAMController.list_users(session, kyc_status=kyc_status)


@router.post("/kyc/submit", response_model=UserOut)
async def submit_kyc(
    cnic: str = Form(...),
    iban: str = Form(...),
    wallet_address: str = Form(...),
    kyc_file: Optional[UploadFile] = File(default=None),
    investor: User = Depends(require_roles(RoleName.INVESTOR)),
    session: AsyncSession = Depends(get_db_session),
):
    return await IAMController.submit_kyc(
        session,
        investor=investor,
        cnic=cnic,
        iban=iban,
        wallet_address=wallet_address,
        kyc_file=kyc_file,
    )


@router.get("/kyc/{user_id}/document")
async def get_kyc_document(
    user_id: int,
    _: User = Depends(require_roles(RoleName.COMPLIANCE_CHECKER, RoleName.SHARIAH_OFFICER)),
    session: AsyncSession = Depends(get_db_session),
):
    """Compliance only: stream the applicant's uploaded CNIC photo or scan."""
    return await IAMController.kyc_document(session, user_id=user_id)


@router.post("/kyc/{user_id}/review", response_model=UserOut)
async def review_kyc(
    user_id: int,
    payload: KYCReviewRequest,
    checker: User = Depends(require_roles(RoleName.COMPLIANCE_CHECKER)),
    session: AsyncSession = Depends(get_db_session),
):
    return await IAMController.review_kyc(
        session,
        checker=checker,
        target_user_id=user_id,
        payload=payload,
    )
