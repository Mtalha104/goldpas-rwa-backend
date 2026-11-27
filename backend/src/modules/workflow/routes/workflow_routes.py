"""Routes for Maker-Checker workflow inspection."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.middlewares.auth import get_current_user
from backend.src.modules.workflow.controllers.workflow_controller import (
    WorkflowController,
)
from backend.src.modules.workflow.schemas.workflow_schemas import WorkflowTaskOut

router = APIRouter(prefix="/api/workflow", tags=["Maker-Checker Workflow"])


@router.get("/tasks", response_model=List[WorkflowTaskOut])
async def list_workflow_tasks(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await WorkflowController.list_tasks(session, status=status, limit=limit)
