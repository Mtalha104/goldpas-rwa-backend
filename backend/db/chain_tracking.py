"""Track blockchain transactions sent during a request.

Every service writes to the chain first and the database second. If the
database step then fails (constraint error, lost connection, commit failure),
the request is rolled back but the chain transaction already exists. Those
"orphaned" transactions are recorded in a separate session so the
reconciliation report can show them — nothing is lost silently.
"""

import logging
from contextvars import ContextVar, Token
from typing import List, Optional

logger = logging.getLogger("chain_tracking")

_sent: ContextVar[Optional[List[str]]] = ContextVar("amanat_sent_chain_txs", default=None)


def start_tracking() -> Token:
    return _sent.set([])


def stop_tracking(token: Token) -> None:
    _sent.reset(token)


def note_sent(tx_hash: str) -> None:
    txs = _sent.get()
    if txs is not None:
        txs.append(tx_hash)


def sent_in_this_request() -> List[str]:
    return list(_sent.get() or [])


async def record_orphans(tx_hashes: List[str], error: BaseException) -> None:
    """Persist orphaned tx hashes using a fresh session (the request session is rolled back)."""
    if not tx_hashes:
        return
    from backend.db.db_client import AsyncSessionLocal
    from backend.db.models import SystemLog

    try:
        async with AsyncSessionLocal() as s:
            for h in tx_hashes:
                s.add(
                    SystemLog(
                        action="CHAIN_TX_ORPHANED",
                        module="reconciliation",
                        entity_type="CHAIN_TX",
                        tx_hash=h,
                        metadata_json={"error": f"{type(error).__name__}: {error}"[:500]},
                    )
                )
            await s.commit()
        logger.error("Recorded %d orphaned chain transaction(s): %s", len(tx_hashes), tx_hashes)
    except Exception as exc:  # last resort: never hide the original error
        logger.critical("Could not record orphaned chain txs %s: %s", tx_hashes, exc)
