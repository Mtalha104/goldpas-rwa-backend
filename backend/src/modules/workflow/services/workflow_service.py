"""Service for generic Maker-Checker workflow state machine."""

from typing import Any, Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import User, WorkflowTask
from backend.src.errors.exceptions import NotFoundError
from backend.src.modules.workflow.dao.workflow_dao import WorkflowDAO
from backend.src.modules.workflow.rules.maker_checker_rule import (
    validate_maker_checker_decision,
)
from backend.src.platform.system_logs.service import SystemLogService


class WorkflowService:
    @staticmethod
    async def open_task(
        session: AsyncSession,
        *,
        maker: User,
        entity_type: str,
        entity_id: int,
        action_type: str,
        maker_notes: Optional[str] = None,
        payload_json: Optional[dict[str, Any]] = None,
    ) -> WorkflowTask:
        return await WorkflowDAO.create_task(
            session,
            entity_type=entity_type,
            entity_id=entity_id,
            action_type=action_type,
            maker_user_id=maker.id,
            maker_notes=maker_notes,
            payload_json=payload_json,
        )

    @staticmethod
    async def decide_task(
        session: AsyncSession,
        *,
        task_id: int,
        checker: User,
        approved: bool,
        notes: Optional[str] = None,
    ) -> WorkflowTask:
        task = await WorkflowDAO.get_by_id(session, task_id)
        if task is None:
            raise NotFoundError(f"Workflow task {task_id} not found")

        validate_maker_checker_decision(
            maker_user_id=task.maker_user_id,
            checker_user_id=checker.id,
            current_status=task.status,
        )
        updated = await WorkflowDAO.apply_decision(
            session,
            task=task,
            checker_user_id=checker.id,
            approved=approved,
            checker_notes=notes,
        )
        await SystemLogService.record(
            session,
            actor=checker,
            action="WORKFLOW_APPROVED" if approved else "WORKFLOW_REJECTED",
            module="workflow",
            entity_type=updated.entity_type,
            entity_id=updated.entity_id,
            metadata={"task_id": updated.id, "notes": notes},
        )
        return updated

    @staticmethod
    async def decide_entity_task(
        session: AsyncSession,
        *,
        entity_type: str,
        entity_id: int,
        checker: User,
        approved: bool,
        notes: Optional[str] = None,
    ) -> WorkflowTask:
        task = await WorkflowDAO.get_pending_for_entity(
            session, entity_type=entity_type, entity_id=entity_id
        )
        if task is None:
            raise NotFoundError(
                f"No pending workflow task for {entity_type}:{entity_id}"
            )
        return await WorkflowService.decide_task(
            session, task_id=task.id, checker=checker, approved=approved, notes=notes
        )

    @staticmethod
    async def list_tasks(
        session: AsyncSession, *, status: Optional[str] = None, limit: int = 50
    ) -> Sequence[WorkflowTask]:
        return await WorkflowDAO.list_tasks(session, status=status, limit=limit)
