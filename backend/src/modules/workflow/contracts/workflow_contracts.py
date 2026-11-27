"""Workflow module contracts & event DTOs."""

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class WorkflowDecisionEvent:
    task_id: int
    entity_type: str
    entity_id: int
    decision: str
    checker_user_id: int
    metadata: Optional[dict[str, Any]] = None
