"""Pydantic schemas for Maker-Checker workflow."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class WorkflowTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    entity_id: int
    action_type: str
    status: str
    maker_user_id: int
    checker_user_id: Optional[int]
    maker_notes: Optional[str]
    checker_notes: Optional[str]
    payload_json: Optional[dict[str, Any]]
    created_at: datetime
    decided_at: Optional[datetime]


class WorkflowDecisionIn(BaseModel):
    approved: bool
    notes: Optional[str] = None
