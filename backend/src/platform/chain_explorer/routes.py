"""Routes for Blockchain Explorer, Metrics, Cumulative Series, and 5-Stage Lifecycle."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.middlewares.auth import get_current_user
from backend.src.platform.chain_explorer.schemas import (
    BlockchainSummaryOut,
    BlockchainTransactionDetailOut,
    BlockchainTransactionOut,
)
from backend.src.platform.chain_explorer.service import ChainExplorerService

router = APIRouter(prefix="/api/blockchain", tags=["Blockchain Explorer"])


@router.get("/summary", response_model=BlockchainSummaryOut)
async def get_blockchain_summary(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BlockchainSummaryOut:
    """Return live EVM telemetry, transaction counts, volume totals, and cumulative series."""
    return await ChainExplorerService.get_summary(session)


@router.get("/transactions", response_model=List[BlockchainTransactionOut])
async def list_blockchain_transactions(
    module: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> List[BlockchainTransactionOut]:
    """Return newest-first deduplicated blockchain transactions with 5-stage lifecycles."""
    return await ChainExplorerService.list_transactions(
        session, module=module, search=search, limit=limit
    )


@router.get("/transactions/{tx_hash}", response_model=BlockchainTransactionDetailOut)
async def get_blockchain_transaction_detail(
    tx_hash: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BlockchainTransactionDetailOut:
    """Return full enriched transaction lifecycle and raw EVM receipt logs."""
    return await ChainExplorerService.get_transaction_detail(session, tx_hash=tx_hash)
