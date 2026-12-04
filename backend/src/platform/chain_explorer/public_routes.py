"""Public, read-only Blockchain Explorer API (no login required).

Exposes only what a public ledger should: on-chain facts about gold bars,
mints and transactions. Internal fields (file paths, user IDs) are dropped and
any email address is masked so people cannot be identified.
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.src.modules.gold_custody.services.gold_custody_service import GoldCustodyService
from backend.src.modules.tokenization.services.tokenization_service import TokenizationService
from backend.src.platform.chain_explorer.schemas import (
    BlockchainSummaryOut,
    BlockchainTransactionDetailOut,
    BlockchainTransactionOut,
)
from backend.src.platform.chain_explorer.service import ChainExplorerService
from backend.src.platform.core_lookup.dao import CoreLookupDAO
from backend.src.platform.core_lookup.schemas import PurityOut, RefinerOut, VaultOut

router = APIRouter(prefix="/api/public/explorer", tags=["Public Explorer"])

_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def mask_email(text: str) -> str:
    """'investor1@goldpas.pk' -> 'i•••@goldpas.pk' (works inside longer strings)."""
    return _EMAIL.sub(lambda m: f"{m.group(1)}•••@{m.group(2)}", text)


def scrub(value: Any) -> Any:
    """Recursively mask email addresses in any JSON-like structure."""
    if isinstance(value, str):
        return mask_email(value)
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    return value


class PublicGoldBarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    serial_number: str
    vault_id: int
    refiner_id: int
    purity_id: int
    gross_weight_grams: Decimal
    fine_weight_grams: Decimal
    assay_doc_hash: Optional[str]
    is_encumbered: bool
    status: str
    onchain_bar_id: Optional[str]
    tx_hash: Optional[str]
    created_at: datetime
    verified_at: Optional[datetime]


class PublicMintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gold_bar_id: int
    recipient_wallet: str
    minted_grams: Decimal
    tx_hash: str
    created_at: datetime


class PublicLookupsOut(BaseModel):
    vaults: List[VaultOut]
    refiners: List[RefinerOut]
    purities: List[PurityOut]


@router.get("/summary", response_model=BlockchainSummaryOut)
async def public_summary(session: AsyncSession = Depends(get_db_session)):
    summary = await ChainExplorerService.get_summary(session)
    return scrub(summary.model_dump(mode="json"))


@router.get("/transactions", response_model=List[BlockchainTransactionOut])
async def public_transactions(
    module: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_db_session),
):
    txs = await ChainExplorerService.list_transactions(session, module=module, search=search, limit=limit)
    return [scrub(t.model_dump(mode="json")) for t in txs]


@router.get("/transactions/{tx_hash}", response_model=BlockchainTransactionDetailOut)
async def public_transaction_detail(tx_hash: str, session: AsyncSession = Depends(get_db_session)):
    tx = await ChainExplorerService.get_transaction_detail(session, tx_hash=tx_hash)
    return scrub(tx.model_dump(mode="json"))


@router.get("/bars", response_model=List[PublicGoldBarOut])
async def public_bars(session: AsyncSession = Depends(get_db_session)):
    return list(await GoldCustodyService.list_bars(session))


@router.get("/mints", response_model=List[PublicMintOut])
async def public_mints(
    limit: int = Query(default=200, ge=1, le=500),
    session: AsyncSession = Depends(get_db_session),
):
    return list(await TokenizationService.list_mints(session, limit=limit))


@router.get("/lookups", response_model=PublicLookupsOut)
async def public_lookups(session: AsyncSession = Depends(get_db_session)):
    return PublicLookupsOut(
        vaults=list(await CoreLookupDAO.list_vaults(session)),
        refiners=list(await CoreLookupDAO.list_refiners(session)),
        purities=list(await CoreLookupDAO.list_purities(session)),
    )
