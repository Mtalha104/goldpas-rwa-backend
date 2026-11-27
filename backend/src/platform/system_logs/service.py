"""Service for recording and querying unified audit logs."""

from typing import Any, Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import SystemLog, User
from backend.src.platform.system_logs.dao import SystemLogDAO


class SystemLogService:
    @staticmethod
    async def record(
        session: AsyncSession,
        *,
        actor: Optional[User],
        action: str,
        module: str,
        entity_type: Optional[str] = None,
        entity_id: Optional[str | int] = None,
        tx_hash: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> SystemLog:
        return await SystemLogDAO.create_log(
            session,
            actor_user_id=actor.id if actor else None,
            actor_email=actor.email if actor else None,
            action=action,
            module=module,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            tx_hash=tx_hash,
            metadata_json=metadata,
        )

    @staticmethod
    async def list_recent(
        session: AsyncSession,
        *,
        module: Optional[str] = None,
        limit: int = 50,
    ) -> Sequence[SystemLog]:
        return await SystemLogDAO.list_logs(session, module=module, limit=limit)
