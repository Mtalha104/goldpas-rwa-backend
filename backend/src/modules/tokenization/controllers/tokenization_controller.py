"""Controller for Tokenization endpoints."""

from typing import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import MintRecord, User
from backend.src.modules.tokenization.schemas.tokenization_schemas import MintRequestIn
from backend.src.modules.tokenization.services.tokenization_service import (
    TokenizationService,
)


class TokenizationController:
    @staticmethod
    async def mint(
        session: AsyncSession, *, treasury_admin: User, payload: MintRequestIn
    ) -> MintRecord:
        return await TokenizationService.mint_against_bar(
            session, treasury_admin=treasury_admin, payload=payload
        )

    @staticmethod
    async def list_mints(session: AsyncSession, limit: int = 50) -> Sequence[MintRecord]:
        return await TokenizationService.list_mints(session, limit=limit)
