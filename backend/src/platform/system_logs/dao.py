"""DAO for unified off-chain + on-chain audit logs."""

from typing import Any, Optional, Sequence

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import SystemLog


class SystemLogDAO:
    @staticmethod
    async def create_log(
        session: AsyncSession,
        *,
        actor_user_id: Optional[int],
        actor_email: Optional[str],
        action: str,
        module: str,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        tx_hash: Optional[str] = None,
        metadata_json: Optional[dict[str, Any]] = None,
    ) -> SystemLog:
        log = SystemLog(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            action=action,
            module=module,
            entity_type=entity_type,
            entity_id=entity_id,
            tx_hash=tx_hash,
            metadata_json=metadata_json or {},
        )
        session.add(log)
        await session.flush()
        return log

    @staticmethod
    async def list_logs(
        session: AsyncSession,
        *,
        module: Optional[str] = None,
        limit: int = 50,
    ) -> Sequence[SystemLog]:
        stmt = select(SystemLog).order_by(desc(SystemLog.created_at)).limit(limit)
        if module:
            stmt = stmt.where(SystemLog.module == module)
        return (await session.execute(stmt)).scalars().all()
