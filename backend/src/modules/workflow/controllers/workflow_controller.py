"""Controller for workflow endpoints."""

from typing import Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import User, WorkflowTask
from backend.src.modules.workflow.schemas.workflow_schemas import WorkflowDecisionIn
from backend.src.modules.workflow.services.workflow_service import WorkflowService


class WorkflowController:
    @staticmethod
    async def list_tasks(
        session: AsyncSession, *, status: Optional[str] = None, limit: int = 50
    ) -> Sequence[WorkflowTask]:
        return await WorkflowService.list_tasks(session, status=status, limit=limit)

    @staticmethod
    async def decide(
        session: AsyncSession,
        *,
        task_id: int,
        checker: User,
        payload: WorkflowDecisionIn,
    ) -> WorkflowTask:
        return await WorkflowService.decide_task(
            session,
            task_id=task_id,
            checker=checker,
            approved=payload.approved,
            notes=payload.notes,
        )
