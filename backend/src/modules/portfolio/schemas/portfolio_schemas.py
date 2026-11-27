"""Pydantic schemas for Investor Portfolio."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class BuyFractionalGoldIn(BaseModel):
    pkr_amount: Decimal = Field(..., gt=0)


class P2PTransferIn(BaseModel):
    recipient_email: EmailStr
    grams: Decimal = Field(..., gt=0)


class PortfolioTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tx_type: str
    from_user_id: Optional[int]
    to_user_id: Optional[int]
    grams: Decimal
    pkr_amount: Decimal
    rate_pkr_per_gram: Decimal
    tx_hash: Optional[str]
    created_at: datetime


class PortfolioSummaryOut(BaseModel):
    user_id: int
    igld_balance_grams: Decimal
    pkr_invested: Decimal
    current_rate_pkr_per_gram: Decimal
    current_value_pkr: Decimal
    transactions: List[PortfolioTransactionOut]
