"""Routes for Wallboard KPIs."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.middlewares.auth import get_current_user
from backend.src.modules.dashboard.controllers.dashboard_controller import (
    DashboardController,
)
from backend.src.modules.dashboard.schemas.dashboard_schemas import WallboardKPIOut

router = APIRouter(prefix="/api/dashboard", tags=["Wallboard Dashboard"])


@router.get("/kpis", response_model=WallboardKPIOut)
async def get_wallboard_kpis(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await DashboardController.get_kpis(session)
