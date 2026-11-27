"""Pydantic schemas for Wallboard KPIs."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class AuditTxSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    module: str
    actor_email: Optional[str]
    tx_hash: Optional[str]
    created_at: datetime


class WallboardKPIOut(BaseModel):
    total_verified_vault_grams: Decimal
    total_minted_igld_grams: Decimal
    backing_ratio_percent: Decimal
    live_pkr_per_gram: Decimal
    recent_audit_txs: List[AuditTxSummaryOut]
