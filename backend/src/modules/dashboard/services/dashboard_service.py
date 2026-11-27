"""Service for Wallboard KPI aggregation."""

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.modules.dashboard.dao.dashboard_dao import DashboardDAO
from backend.src.modules.dashboard.rules.kpi_calculator import (
    compute_backing_ratio_percent,
)
from backend.src.modules.dashboard.schemas.dashboard_schemas import (
    AuditTxSummaryOut,
    WallboardKPIOut,
)
from backend.src.platform.core_lookup.service import CoreLookupService


class DashboardService:
    @staticmethod
    async def get_wallboard_kpis(session: AsyncSession) -> WallboardKPIOut:
        verified_grams = await DashboardDAO.get_verified_vault_grams(session)
        circulating_igld = await DashboardDAO.get_circulating_igld_grams(session)
        backing_ratio = compute_backing_ratio_percent(
            verified_vault_grams=verified_grams,
            circulating_igld_grams=circulating_igld,
        )
        rate = await CoreLookupService.get_current_pkr_rate(session)
        recent_logs = await DashboardDAO.get_recent_tx_logs(session, limit=15)

        return WallboardKPIOut(
            total_verified_vault_grams=verified_grams,
            total_minted_igld_grams=circulating_igld,
            backing_ratio_percent=backing_ratio,
            live_pkr_per_gram=Decimal(str(rate.pkr_per_gram)),
            recent_audit_txs=[AuditTxSummaryOut.model_validate(l) for l in recent_logs],
        )
