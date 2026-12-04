"""Pydantic schemas for Tokenization (IGLD minting)."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class MintRequestIn(BaseModel):
    gold_bar_id: int
    grams: Optional[Decimal] = Field(
        default=None, gt=0, decimal_places=3, description="Defaults to remaining unminted bar fine weight"
    )
    recipient_wallet: Optional[str] = Field(
        default=None, description="Defaults to Treasury wallet"
    )


class MintRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gold_bar_id: int
    recipient_wallet: str
    minted_grams: Decimal
    igld_amount_wei: Decimal
    minted_by: int
    tx_hash: str
    created_at: datetime
