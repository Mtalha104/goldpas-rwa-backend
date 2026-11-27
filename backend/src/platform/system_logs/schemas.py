"""Pydantic schemas for system audit logs."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class SystemLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: Optional[int]
    actor_email: Optional[str]
    action: str
    module: str
    entity_type: Optional[str]
    entity_id: Optional[str]
    tx_hash: Optional[str]
    metadata_json: Optional[dict[str, Any]]
    created_at: datetime
