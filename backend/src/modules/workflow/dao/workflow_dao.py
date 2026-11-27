"""DAO for generic Maker-Checker workflow tasks."""

from datetime import datetime, timezone
from typing import Any, Optional, Sequence

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import WorkflowTask
from backend.src.constants.enums import WorkflowStatus


class WorkflowDAO:
    @staticmethod
    async def create_task(
        session: AsyncSession,
        *,
        entity_type: str,
        entity_id: int,
        action_type: str,
        maker_user_id: int,
        maker_notes: Optional[str] = None,
        payload_json: Optional[dict[str, Any]] = None,
    ) -> WorkflowTask:
        task = WorkflowTask(
            entity_type=entity_type,
            entity_id=entity_id,
            action_type=action_type,
            status=WorkflowStatus.PENDING.value,
            maker_user_id=maker_user_id,
            maker_notes=maker_notes,
            payload_json=payload_json or {},
        )
        session.add(task)
        await session.flush()
        return task

    @staticmethod
    async def get_by_id(session: AsyncSession, task_id: int) -> Optional[WorkflowTask]:
        return (
            await session.execute(select(WorkflowTask).where(WorkflowTask.id == task_id))
        ).scalar_one_or_none()

    @staticmethod
    async def get_pending_for_entity(
        session: AsyncSession, *, entity_type: str, entity_id: int
    ) -> Optional[WorkflowTask]:
        stmt = select(WorkflowTask).where(
            WorkflowTask.entity_type == entity_type,
            WorkflowTask.entity_id == entity_id,
            WorkflowTask.status == WorkflowStatus.PENDING.value,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def list_tasks(
        session: AsyncSession, *, status: Optional[str] = None, limit: int = 50
    ) -> Sequence[WorkflowTask]:
        stmt = select(WorkflowTask).order_by(desc(WorkflowTask.created_at)).limit(limit)
        if status:
            stmt = stmt.where(WorkflowTask.status == status)
        return (await session.execute(stmt)).scalars().all()

    @staticmethod
    async def apply_decision(
        session: AsyncSession,
        *,
        task: WorkflowTask,
        checker_user_id: int,
        approved: bool,
        checker_notes: Optional[str] = None,
    ) -> WorkflowTask:
        task.checker_user_id = checker_user_id
        task.checker_notes = checker_notes
        task.status = (
            WorkflowStatus.APPROVED.value if approved else WorkflowStatus.REJECTED.value
        )
        task.decided_at = datetime.now(timezone.utc)
        await session.flush()
        return task
