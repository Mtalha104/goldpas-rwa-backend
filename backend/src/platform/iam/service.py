"""Service for authentication, user profiles, and KYC + EVM whitelisting."""

import hashlib
from datetime import datetime, timezone
from typing import Optional, Sequence

from fastapi import UploadFile
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import Role, User
from backend.src.constants.enums import KYCStatus
from backend.src.errors.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    SelfApprovalForbiddenError,
    ValidationError,
)
from backend.src.middlewares.auth import create_access_token
from backend.src.middlewares.upload import save_upload_with_sha256
from backend.src.platform.chain_gateway.gateway import chain_gateway
from backend.src.platform.iam.dao import IAMDAO
from backend.src.platform.iam.schemas import KYCReviewRequest, TokenResponse, UserOut
from backend.src.platform.system_logs.service import SystemLogService
from backend.src.realtime.sse import event_bus

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class IAMService:
    @staticmethod
    async def login(session: AsyncSession, email: str, password: str) -> TokenResponse:
        user = await IAMDAO.get_user_by_email(session, email)
        if user is None or not pwd_context.verify(password, user.password_hash):
            raise AuthenticationError("Invalid email or password")
        if not user.is_active:
            raise AuthenticationError("User account is disabled")

        token = create_access_token(
            subject=user.email,
            role=user.role.name,
            user_id=user.id,
        )
        await SystemLogService.record(
            session,
            actor=user,
            action="USER_LOGIN",
            module="iam",
            entity_type="USER",
            entity_id=user.id,
        )
        return TokenResponse(access_token=token, user=UserOut.model_validate(user))

    @staticmethod
    async def list_users(
        session: AsyncSession, kyc_status: Optional[str] = None
    ) -> Sequence[User]:
        return await IAMDAO.list_users(session, kyc_status=kyc_status)

    @staticmethod
    async def list_roles(session: AsyncSession) -> Sequence[Role]:
        return await IAMDAO.list_roles(session)

    @staticmethod
    async def submit_kyc(
        session: AsyncSession,
        *,
        investor: User,
        cnic: str,
        iban: str,
        wallet_address: str,
        kyc_file: Optional[UploadFile] = None,
    ) -> User:
        if not wallet_address.startswith("0x") or len(wallet_address) != 42:
            raise ValidationError("Invalid EVM wallet address format")

        existing_wallet = await IAMDAO.get_user_by_wallet(session, wallet_address)
        if existing_wallet is not None and existing_wallet.id != investor.id:
            raise ConflictError("Wallet address is already linked to another user")

        doc_path: Optional[str] = investor.kyc_doc_path
        doc_hash: str = hashlib.sha256(f"{cnic}:{iban}:{wallet_address}".encode()).hexdigest()

        if kyc_file is not None:
            doc_path, doc_hash = await save_upload_with_sha256(kyc_file, "kyc")

        investor.cnic = cnic.strip()
        investor.iban = iban.strip().upper()
        investor.wallet_address = wallet_address
        investor.kyc_doc_path = doc_path
        investor.kyc_doc_hash = doc_hash
        investor.kyc_status = KYCStatus.PENDING.value
        await session.flush()

        await SystemLogService.record(
            session,
            actor=investor,
            action="KYC_SUBMITTED",
            module="iam",
            entity_type="USER",
            entity_id=investor.id,
            metadata={"wallet_address": wallet_address, "doc_hash": doc_hash},
        )
        await event_bus.publish(
            "kyc.submitted",
            {"user_id": investor.id, "email": investor.email, "wallet": wallet_address},
        )
        return investor

    @staticmethod
    async def review_kyc(
        session: AsyncSession,
        *,
        checker: User,
        target_user_id: int,
        payload: KYCReviewRequest,
    ) -> User:
        if checker.id == target_user_id:
            raise SelfApprovalForbiddenError("Compliance Checker cannot approve own KYC")

        target = await IAMDAO.get_user_by_id(session, target_user_id)
        if target is None:
            raise NotFoundError(f"User {target_user_id} not found")
        if not target.wallet_address:
            raise ValidationError("Target user has not submitted an EVM wallet address")

        tx_hash: Optional[str] = None
        if payload.approved:
            doc_hash = target.kyc_doc_hash or hashlib.sha256(
                target.email.encode("utf-8")
            ).hexdigest()
            tx_hash = chain_gateway.whitelist_account(target.wallet_address, doc_hash)
            target.kyc_status = KYCStatus.APPROVED.value
            target.kyc_tx_hash = tx_hash
        else:
            target.kyc_status = KYCStatus.REJECTED.value

        target.kyc_reviewed_by = checker.id
        target.kyc_reviewed_at = datetime.now(timezone.utc)
        await session.flush()

        await SystemLogService.record(
            session,
            actor=checker,
            action="KYC_APPROVED" if payload.approved else "KYC_REJECTED",
            module="iam",
            entity_type="USER",
            entity_id=target.id,
            tx_hash=tx_hash,
            metadata={"notes": payload.notes, "wallet_address": target.wallet_address},
        )
        await event_bus.publish(
            "kyc.reviewed",
            {
                "user_id": target.id,
                "status": target.kyc_status,
                "tx_hash": tx_hash,
            },
        )
        return target
