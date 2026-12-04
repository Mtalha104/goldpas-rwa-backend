"""Unit tests for the live gold PKR price feed and refresh rules."""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from backend.config.settings import get_settings
from backend.src.errors.exceptions import AppError, ValidationError
from backend.src.platform.core_lookup import market_feed
from backend.src.platform.core_lookup.market_feed import compute_pkr_per_gram, fetch_live_quote
from backend.src.platform.core_lookup.service import needs_live_refresh

S = get_settings()


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_compute_converts_ounce_usd_to_gram_pkr():
    # 3110.34768 USD/oz == exactly 100 USD/g; x 280 PKR/USD == 28,000 PKR/g
    got = compute_pkr_per_gram(xau_usd=Decimal("3110.34768"), usd_pkr=Decimal("280"))
    assert got == Decimal("28000.00")


def test_compute_applies_local_premium():
    got = compute_pkr_per_gram(
        xau_usd=Decimal("3110.34768"), usd_pkr=Decimal("280"), premium_pct=Decimal("2")
    )
    assert got == Decimal("28560.00")


def test_compute_rejects_bad_inputs():
    with pytest.raises(ValidationError):
        compute_pkr_per_gram(xau_usd=Decimal("0"), usd_pkr=Decimal("280"))


def test_primary_feed_combines_gold_and_fx():
    market_feed.clear_cache()

    def handler(req: httpx.Request):
        if str(req.url) == S.GOLD_SPOT_USD_URL:
            return httpx.Response(200, json={"price": 3110.34768, "updatedAt": "2026-01-01T00:00:00Z"})
        if str(req.url) == S.USD_PKR_FX_URL:
            return httpx.Response(200, json={"rates": {"PKR": 280}})
        return httpx.Response(404)

    async def run():
        async with _client(handler) as c:
            return await fetch_live_quote(force=True, client=c)

    q = asyncio.run(run())
    assert q.pkr_per_gram == Decimal("28000.00")
    assert q.pkr_per_tola == Decimal("326586.51")
    assert q.usd_pkr == Decimal("280")
    assert "gold-api" in q.provider


def test_falls_back_when_primary_is_down():
    market_feed.clear_cache()

    def handler(req: httpx.Request):
        if str(req.url) == S.GOLD_PKR_FALLBACK_URL:
            return httpx.Response(200, json={"date": "2026-01-01", "xau": {"pkr": 870897.35, "usd": 3110.34768}})
        return httpx.Response(503)

    async def run():
        async with _client(handler) as c:
            return await fetch_live_quote(force=True, client=c)

    q = asyncio.run(run())
    assert q.pkr_per_gram == Decimal("28000.00")
    assert "fawazahmed0" in q.provider


def test_raises_when_every_feed_fails():
    market_feed.clear_cache()

    async def run():
        async with _client(lambda req: httpx.Response(500)) as c:
            return await fetch_live_quote(force=True, client=c)

    with pytest.raises(AppError) as err:
        asyncio.run(run())
    assert err.value.status_code == 503


def _rate(source: str, age_s: int):
    return SimpleNamespace(source=source, effective_at=datetime.now(timezone.utc) - timedelta(seconds=age_s))


def test_refresh_rules():
    assert needs_live_refresh(None) is True
    assert needs_live_refresh(_rate("LIVE_MARKET:x", S.GOLD_RATE_REFRESH_SECONDS + 5)) is True
    assert needs_live_refresh(_rate("LIVE_MARKET:x", 10)) is False
    # A fresh manual Treasury rate is respected during the hold window
    assert needs_live_refresh(_rate("TREASURY_MANUAL_ORACLE", S.GOLD_RATE_REFRESH_SECONDS + 5)) is False
    assert needs_live_refresh(_rate("TREASURY_MANUAL_ORACLE", S.GOLD_RATE_MANUAL_HOLD_SECONDS + 5)) is True
