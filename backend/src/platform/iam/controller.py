"""Controller for IAM endpoints."""

from typing import Optional, Sequence

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import Role, User
from backend.src.platform.iam.schemas import KYCReviewRequest, LoginRequest, TokenResponse
from backend.src.platform.iam.service import IAMService


class IAMController:
    @staticmethod
    async def login(session: AsyncSession, payload: LoginRequest) -> TokenResponse:
        return await IAMService.login(session, payload.email, payload.password)

    @staticmethod
    async def list_users(
        session: AsyncSession, kyc_status: Optional[str] = None
    ) -> Sequence[User]:
        return await IAMService.list_users(session, kyc_status=kyc_status)

    @staticmethod
    async def list_roles(session: AsyncSession) -> Sequence[Role]:
        return await IAMService.list_roles(session)

    @staticmethod
    async def submit_kyc(
        session: AsyncSession,
        *,
        investor: User,
        cnic: str,
        iban: str,
        wallet_address: str,
        kyc_file: Optional[UploadFile],
    ) -> User:
        return await IAMService.submit_kyc(
            session,
            investor=investor,
            cnic=cnic,
            iban=iban,
            wallet_address=wallet_address,
            kyc_file=kyc_file,
        )

    @staticmethod
    async def review_kyc(
        session: AsyncSession,
        *,
        checker: User,
        target_user_id: int,
        payload: KYCReviewRequest,
    ) -> User:
        return await IAMService.review_kyc(
            session,
            checker=checker,
            target_user_id=target_user_id,
            payload=payload,
        )

    @staticmethod
    async def kyc_document(session: AsyncSession, *, user_id: int):
        return await IAMService.kyc_document(session, user_id=user_id)
