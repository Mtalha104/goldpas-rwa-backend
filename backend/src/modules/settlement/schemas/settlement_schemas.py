"""Pydantic schemas for PKR Settlement & Redemption."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RedeemRequestIn(BaseModel):
    grams: Decimal = Field(..., gt=0, decimal_places=4)
    bank_code: str = Field(..., min_length=2, max_length=32)
    iban: Optional[str] = Field(default=None, min_length=10, max_length=64)


class BankClearingCallbackIn(BaseModel):
    clearing_reference: str = Field(..., min_length=4, max_length=128)


class RedemptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_number: str
    user_id: int
    grams_redeemed: Decimal
    rate_pkr_per_gram: Decimal
    gross_pkr: Decimal
    fee_pkr: Decimal
    net_pkr_payout: Decimal
    bank_code: str
    iban: str
    status: str
    burn_tx_hash: Optional[str]
    clearing_reference: Optional[str]
    cleared_by: Optional[int]
    created_at: datetime
    cleared_at: Optional[datetime]
