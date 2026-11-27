"""Controller for Shariah Succession endpoints."""

from typing import Optional, Sequence

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import SuccessionCase, User
from backend.src.modules.succession.schemas.succession_schemas import (
    ExecuteSuccessionIn,
)
from backend.src.modules.succession.services.succession_service import SuccessionService


class SuccessionController:
    @staticmethod
    async def initiate_freeze(
        session: AsyncSession,
        *,
        shariah_officer: User,
        deceased_user_id: int,
        death_cert_file: Optional[UploadFile],
        frc_doc_file: Optional[UploadFile],
    ) -> SuccessionCase:
        return await SuccessionService.initiate_freeze(
            session,
            shariah_officer=shariah_officer,
            deceased_user_id=deceased_user_id,
            death_cert_file=death_cert_file,
            frc_doc_file=frc_doc_file,
        )

    @staticmethod
    async def execute_split(
        session: AsyncSession,
        *,
        case_id: int,
        shariah_officer: User,
        payload: ExecuteSuccessionIn,
    ) -> SuccessionCase:
        return await SuccessionService.execute_split(
            session,
            case_id=case_id,
            shariah_officer=shariah_officer,
            payload=payload,
        )

    @staticmethod
    async def list_cases(session: AsyncSession) -> Sequence[SuccessionCase]:
        return await SuccessionService.list_cases(session)
