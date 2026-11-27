"""Routes for unified audit logs."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.middlewares.auth import get_current_user
from backend.src.platform.system_logs.schemas import SystemLogOut
from backend.src.platform.system_logs.service import SystemLogService

router = APIRouter(prefix="/api/logs", tags=["System Audit Logs"])


@router.get("", response_model=List[SystemLogOut])
async def get_audit_logs(
    module: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await SystemLogService.list_recent(session, module=module, limit=limit)
