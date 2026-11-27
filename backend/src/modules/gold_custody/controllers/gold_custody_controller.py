"""Controller for Gold Custody endpoints."""

from decimal import Decimal
from typing import Optional, Sequence

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldBar, User
from backend.src.modules.gold_custody.schemas.gold_custody_schemas import (
    GoldBarDecisionIn,
)
from backend.src.modules.gold_custody.services.gold_custody_service import (
    GoldCustodyService,
)


class GoldCustodyController:
    @staticmethod
    async def register_bar(
        session: AsyncSession,
        *,
        maker: User,
        serial_number: str,
        vault_id: int,
        refiner_id: int,
        purity_id: int,
        gross_weight_grams: Decimal,
        declared_fine_weight_grams: Optional[Decimal],
        is_encumbered: bool,
        assay_file: Optional[UploadFile],
    ) -> GoldBar:
        return await GoldCustodyService.register_bar(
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

    @staticmethod
    async def verify_bar(
        session: AsyncSession,
        *,
        bar_id: int,
        checker: User,
        payload: GoldBarDecisionIn,
    ) -> GoldBar:
        return await GoldCustodyService.verify_bar(
            session, bar_id=bar_id, checker=checker, payload=payload
        )

    @staticmethod
    async def list_bars(
        session: AsyncSession, *, status: Optional[str] = None
    ) -> Sequence[GoldBar]:
        return await GoldCustodyService.list_bars(session, status=status)
