"""Pydantic schemas for Shariah Succession (Faraid)."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.src.constants.enums import HeirRelationship


class HeirIn(BaseModel):
    heir_name: str = Field(..., min_length=2, max_length=255)
    relationship_type: HeirRelationship
    heir_wallet: str = Field(..., min_length=42, max_length=42)


class ExecuteSuccessionIn(BaseModel):
    heirs: List[HeirIn] = Field(..., min_length=1)


class SuccessionHeirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    heir_name: str
    relationship_type: str
    heir_wallet: str
    share_bps: int
    allocated_grams: Decimal


class SuccessionCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    deceased_user_id: int
    initiated_by: int
    death_cert_hash: str
    frc_doc_hash: str
    total_estate_grams: Decimal
    status: str
    freeze_tx_hash: Optional[str]
    execution_tx_hash: Optional[str]
    created_at: datetime
    executed_at: Optional[datetime]
    heirs: List[SuccessionHeirOut] = []
