"""Service for core lookup master data and PKR/g reference price."""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldPriceRate, User
from backend.src.errors.exceptions import NotFoundError
from backend.src.platform.core_lookup.dao import CoreLookupDAO
from backend.src.platform.core_lookup.schemas import (
    MasterLookupBundleOut,
    UpdateGoldRateIn,
)
from backend.src.platform.system_logs.service import SystemLogService


class CoreLookupService:
    @staticmethod
    async def get_bundle(session: AsyncSession) -> MasterLookupBundleOut:
        vaults = await CoreLookupDAO.list_vaults(session)
        refiners = await CoreLookupDAO.list_refiners(session)
        purities = await CoreLookupDAO.list_purities(session)
        banks = await CoreLookupDAO.list_banks(session)
        rate = await CoreLookupDAO.get_latest_gold_rate(session)
        return MasterLookupBundleOut(
            vaults=list(vaults),
            refiners=list(refiners),
            purities=list(purities),
            banks=list(banks),
            current_gold_rate=rate,
        )

    @staticmethod
    async def get_current_pkr_rate(session: AsyncSession) -> GoldPriceRate:
        rate = await CoreLookupDAO.get_latest_gold_rate(session)
        if rate is None:
            raise NotFoundError("No gold PKR reference rate configured")
        return rate

    @staticmethod
    async def update_pkr_rate(
        session: AsyncSession, actor: User, payload: UpdateGoldRateIn
    ) -> GoldPriceRate:
        rate = await CoreLookupDAO.create_gold_rate(
            session,
            pkr_per_gram=payload.pkr_per_gram,
            source=payload.source,
            updated_by=actor.id,
        )
        await SystemLogService.record(
            session,
            actor=actor,
            action="GOLD_RATE_UPDATED",
            module="core_lookup",
            entity_type="GOLD_PRICE_RATE",
            entity_id=rate.id,
            metadata={"pkr_per_gram": str(rate.pkr_per_gram), "source": rate.source},
        )
        return rate
