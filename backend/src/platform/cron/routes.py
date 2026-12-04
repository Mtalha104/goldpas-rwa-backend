"""Scheduled jobs called by Vercel Cron.

Vercel sends GET requests with `Authorization: Bearer <CRON_SECRET>`. Jobs are
idempotent because Vercel may skip or repeat an invocation.
"""

import hmac

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config.settings import get_settings
from backend.db.db_client import get_db_session
from backend.src.errors.exceptions import AuthenticationError
from backend.src.modules.settlement.services.settlement_service import SettlementService
from backend.src.platform.core_lookup.service import CoreLookupService

router = APIRouter(prefix="/api/cron", tags=["Scheduled jobs"])


def verify_cron(authorization: str = Header(default="")) -> None:
    secret = get_settings().CRON_SECRET
    if not secret or not hmac.compare_digest(authorization, f"Bearer {secret}"):
        raise AuthenticationError("Invalid cron credentials")


@router.get("/settle-payouts", dependencies=[Depends(verify_cron)])
async def settle_payouts(session: AsyncSession = Depends(get_db_session)):
    """Pay out every cash-out whose burn is confirmed on-chain, and refresh the gold rate."""
    settled = await SettlementService.sweep_pending(session)
    rate = await CoreLookupService.get_current_pkr_rate(session, required=False)
    return {"settled": settled, "pkr_per_gram": str(rate.pkr_per_gram) if rate else None}
