"""Pydantic schemas for Gold Custody module."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict


class GoldBarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    serial_number: str
    vault_id: int
    refiner_id: int
    purity_id: int
    gross_weight_grams: Decimal
    fine_weight_grams: Decimal
    assay_doc_path: Optional[str]
    assay_doc_hash: str
    is_encumbered: bool
    status: str
    registered_by: int
    verified_by: Optional[int]
    onchain_bar_id: Optional[str]
    tx_hash: Optional[str]
    created_at: datetime
    verified_at: Optional[datetime]


class GoldBarDecisionIn(BaseModel):
    approved: bool
    notes: Optional[str] = None
