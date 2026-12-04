"""Live 24K gold price in PKR from public market data (no API keys).

Primary:  international spot gold in USD per troy ounce  x  USD->PKR exchange rate.
Fallback: a single XAU->PKR cross rate feed.

Results are cached in memory for GOLD_RATE_REFRESH_SECONDS so the upstream
APIs are hit at most once per window regardless of traffic.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

import httpx

from backend.config.settings import get_settings
from backend.src.errors.exceptions import AppError, ValidationError

logger = logging.getLogger(__name__)

GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")
GRAMS_PER_TOLA = Decimal("11.6638038")  # Pakistani market unit


@dataclass(frozen=True)
class LiveGoldQuote:
    pkr_per_gram: Decimal
    pkr_per_tola: Decimal
    pkr_per_ounce: Decimal
    xau_usd: Optional[Decimal]
    usd_pkr: Optional[Decimal]
    premium_pct: Decimal
    provider: str
    market_time: Optional[str]
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def compute_pkr_per_gram(
    *, xau_usd: Decimal, usd_pkr: Decimal, premium_pct: Decimal = Decimal("0")
) -> Decimal:
    """Convert USD/troy-ounce spot into PKR per gram of pure (24K) gold."""
    if xau_usd <= 0 or usd_pkr <= 0:
        raise ValidationError("Gold spot and USD/PKR rate must be positive")
    per_gram = (xau_usd * usd_pkr) / GRAMS_PER_TROY_OUNCE
    return _with_premium(per_gram, premium_pct)


def _with_premium(per_gram: Decimal, premium_pct: Decimal) -> Decimal:
    if premium_pct < 0:
        raise ValidationError("Local premium cannot be negative")
    adjusted = per_gram * (Decimal("1") + premium_pct / Decimal("100"))
    return adjusted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _build_quote(
    per_gram: Decimal,
    *,
    xau_usd: Optional[Decimal],
    usd_pkr: Optional[Decimal],
    premium_pct: Decimal,
    provider: str,
    market_time: Optional[str],
) -> LiveGoldQuote:
    q2 = Decimal("0.01")
    return LiveGoldQuote(
        pkr_per_gram=per_gram,
        pkr_per_tola=(per_gram * GRAMS_PER_TOLA).quantize(q2, rounding=ROUND_HALF_UP),
        pkr_per_ounce=(per_gram * GRAMS_PER_TROY_OUNCE).quantize(q2, rounding=ROUND_HALF_UP),
        xau_usd=xau_usd,
        usd_pkr=usd_pkr,
        premium_pct=premium_pct,
        provider=provider,
        market_time=market_time,
    )


async def _fetch_primary(client: httpx.AsyncClient, premium: Decimal) -> LiveGoldQuote:
    s = get_settings()
    gold_res, fx_res = await asyncio.gather(
        client.get(s.GOLD_SPOT_USD_URL), client.get(s.USD_PKR_FX_URL)
    )
    gold_res.raise_for_status()
    fx_res.raise_for_status()
    gold = gold_res.json()
    fx = fx_res.json()
    xau_usd = Decimal(str(gold["price"]))
    usd_pkr = Decimal(str(fx["rates"]["PKR"]))
    per_gram = compute_pkr_per_gram(xau_usd=xau_usd, usd_pkr=usd_pkr, premium_pct=premium)
    return _build_quote(
        per_gram,
        xau_usd=xau_usd,
        usd_pkr=usd_pkr,
        premium_pct=premium,
        provider="gold-api.com + open.er-api.com",
        market_time=gold.get("updatedAt"),
    )


async def _fetch_fallback(client: httpx.AsyncClient, premium: Decimal) -> LiveGoldQuote:
    s = get_settings()
    res = await client.get(s.GOLD_PKR_FALLBACK_URL)
    res.raise_for_status()
    data = res.json()
    xau_pkr = Decimal(str(data["xau"]["pkr"]))
    xau_usd = Decimal(str(data["xau"]["usd"])) if data["xau"].get("usd") else None
    if xau_pkr <= 0:
        raise ValidationError("Fallback feed returned a non-positive price")
    per_gram = _with_premium(xau_pkr / GRAMS_PER_TROY_OUNCE, premium)
    usd_pkr = (xau_pkr / xau_usd).quantize(Decimal("0.0001")) if xau_usd else None
    return _build_quote(
        per_gram,
        xau_usd=xau_usd,
        usd_pkr=usd_pkr,
        premium_pct=premium,
        provider="fawazahmed0 currency-api",
        market_time=data.get("date"),
    )


_cache: Optional[LiveGoldQuote] = None
_cache_at: float = 0.0
_lock = asyncio.Lock()


def clear_cache() -> None:
    global _cache, _cache_at
    _cache, _cache_at = None, 0.0


async def fetch_live_quote(
    *, force: bool = False, client: Optional[httpx.AsyncClient] = None
) -> LiveGoldQuote:
    """Return a cached-or-fresh market quote. Raises if every provider fails."""
    global _cache, _cache_at
    s = get_settings()
    if not force and _cache and time.monotonic() - _cache_at < s.GOLD_RATE_REFRESH_SECONDS:
        return _cache

    async with _lock:
        if not force and _cache and time.monotonic() - _cache_at < s.GOLD_RATE_REFRESH_SECONDS:
            return _cache
        premium = Decimal(str(s.GOLD_RATE_LOCAL_PREMIUM_PCT))
        owns_client = client is None
        client = client or httpx.AsyncClient(
            timeout=s.GOLD_RATE_HTTP_TIMEOUT_SECONDS,
            headers={"User-Agent": "Amanat-RWA/1.0"},
            follow_redirects=True,
        )
        try:
            errors: list[str] = []
            for fetch in (_fetch_primary, _fetch_fallback):
                try:
                    quote = await fetch(client, premium)
                    _cache, _cache_at = quote, time.monotonic()
                    return quote
                except Exception as exc:  # network, JSON shape, bad values
                    logger.warning("Gold price provider %s failed: %s", fetch.__name__, exc)
                    errors.append(f"{fetch.__name__}: {exc}")
            raise AppError(
                "Live gold price unavailable: " + "; ".join(errors),
                status_code=503,
                error_code="GOLD_FEED_UNAVAILABLE",
            )
        finally:
            if owns_client:
                await client.aclose()
