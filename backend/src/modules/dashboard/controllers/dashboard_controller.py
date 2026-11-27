"""Controller for Dashboard endpoints."""

from sqlalchemy.ext.asyncio import AsyncSession

from backend.src.modules.dashboard.schemas.dashboard_schemas import WallboardKPIOut
from backend.src.modules.dashboard.services.dashboard_service import DashboardService


class DashboardController:
    @staticmethod
    async def get_kpis(session: AsyncSession) -> WallboardKPIOut:
        return await DashboardService.get_wallboard_kpis(session)
