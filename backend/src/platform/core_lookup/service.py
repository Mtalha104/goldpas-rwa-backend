"""Service for core lookup master data and PKR/g reference price."""

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.settings import get_settings
from backend.db.models import GoldPriceRate, User
from backend.src.errors.exceptions import NotFoundError
from backend.src.platform.core_lookup.dao import CoreLookupDAO
from backend.src.platform.core_lookup.market_feed import LiveGoldQuote, fetch_live_quote
from backend.src.platform.core_lookup.schemas import (
    LiveGoldQuoteOut,
    MasterLookupBundleOut,
    UpdateGoldRateIn,
)
from backend.src.platform.system_logs.service import SystemLogService

logger = logging.getLogger(__name__)

LIVE_SOURCE_PREFIX = "LIVE_MARKET"


def _age_seconds(rate: GoldPriceRate) -> float:
    eff = rate.effective_at
    if eff.tzinfo is None:
        eff = eff.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - eff).total_seconds()


def needs_live_refresh(rate: Optional[GoldPriceRate]) -> bool:
    """Decide whether the stored reference rate should be replaced by a live quote.

    - No rate yet                          -> refresh
    - Manual Treasury rate younger than the hold window -> keep it
    - Anything older than the refresh window -> refresh
    """
    s = get_settings()
    if s.GOLD_RATE_MODE.lower() != "live":
        return False
    if rate is None:
        return True
    age = _age_seconds(rate)
    is_live = (rate.source or "").startswith(LIVE_SOURCE_PREFIX)
    if not is_live and age < s.GOLD_RATE_MANUAL_HOLD_SECONDS:
        return False
    return age >= s.GOLD_RATE_REFRESH_SECONDS


def quote_out(q: LiveGoldQuote) -> LiveGoldQuoteOut:
    s = get_settings()
    return LiveGoldQuoteOut(
        pkr_per_gram=q.pkr_per_gram,
        pkr_per_tola=q.pkr_per_tola,
        pkr_per_ounce=q.pkr_per_ounce,
        xau_usd=q.xau_usd,
        usd_pkr=q.usd_pkr,
        premium_pct=q.premium_pct,
        provider=q.provider,
        market_time=q.market_time,
        fetched_at=q.fetched_at,
        mode=s.GOLD_RATE_MODE.lower(),
        refresh_seconds=s.GOLD_RATE_REFRESH_SECONDS,
    )


class CoreLookupService:
    @staticmethod
    async def get_bundle(session: AsyncSession) -> MasterLookupBundleOut:
        vaults = await CoreLookupDAO.list_vaults(session)
        refiners = await CoreLookupDAO.list_refiners(session)
        purities = await CoreLookupDAO.list_purities(session)
        banks = await CoreLookupDAO.list_banks(session)
        rate = await CoreLookupService.get_current_pkr_rate(session, required=False)
        return MasterLookupBundleOut(
            vaults=list(vaults),
            refiners=list(refiners),
            purities=list(purities),
            banks=list(banks),
            current_gold_rate=rate,
        )

    @staticmethod
    async def _store_live(
        session: AsyncSession, quote: LiveGoldQuote, actor: Optional[User] = None
    ) -> GoldPriceRate:
        rate = await CoreLookupDAO.create_gold_rate(
            session,
            pkr_per_gram=quote.pkr_per_gram,
            source=f"{LIVE_SOURCE_PREFIX}:{quote.provider}"[:128],
            updated_by=actor.id if actor else None,
        )
        if actor is None:
            # Automatic refreshes are frequent; only Treasury-triggered syncs go to the audit log.
            return rate
        await SystemLogService.record(
            session,
            actor=actor,
            action="GOLD_RATE_LIVE_SYNC",
            module="core_lookup",
            entity_type="GOLD_PRICE_RATE",
            entity_id=rate.id,
            metadata={
                "pkr_per_gram": str(quote.pkr_per_gram),
                "xau_usd": str(quote.xau_usd),
                "usd_pkr": str(quote.usd_pkr),
                "provider": quote.provider,
            },
        )
        return rate

    @staticmethod
    async def get_current_pkr_rate(session: AsyncSession, *, required: bool = True):
        """Reference PKR/g used by buy, redeem, valuation and dashboards.

        In live mode a stale rate is transparently replaced with the current
        world-market price. If every market feed is down, the last stored rate
        is used so trading keeps working.
        """
        rate = await CoreLookupDAO.get_latest_gold_rate(session)
        if needs_live_refresh(rate):
            try:
                quote = await fetch_live_quote()
                rate = await CoreLookupService._store_live(session, quote)
            except Exception as exc:
                logger.warning("Live gold refresh failed, using last stored rate: %s", exc)
        if rate is None and required:
            raise NotFoundError("No gold PKR reference rate configured")
        return rate

    @staticmethod
    async def get_live_quote(*, force: bool = False) -> LiveGoldQuoteOut:
        return quote_out(await fetch_live_quote(force=force))

    @staticmethod
    async def sync_live_rate(session: AsyncSession, actor: User) -> GoldPriceRate:
        """Treasury action: pull the market price now and make it the reference rate."""
        quote = await fetch_live_quote(force=True)
        return await CoreLookupService._store_live(session, quote, actor)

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
