"""Pydantic schemas for core master lookups."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class VaultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    city: str
    custodian: str


class RefinerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    country: str
    lbma_accredited: bool


class PurityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    karat: str
    fineness_bps: int
    is_mintable: bool


class BankOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    swift_code: str
    is_islamic: bool


class GoldPriceRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    pkr_per_gram: Decimal
    source: str
    effective_at: datetime


class LiveGoldQuoteOut(BaseModel):
    """Current world-market price of 24K gold converted to PKR."""

    pkr_per_gram: Decimal
    pkr_per_tola: Decimal
    pkr_per_ounce: Decimal
    xau_usd: Optional[Decimal]
    usd_pkr: Optional[Decimal]
    premium_pct: Decimal
    provider: str
    market_time: Optional[str]
    fetched_at: datetime
    mode: str
    refresh_seconds: int


class UpdateGoldRateIn(BaseModel):
    pkr_per_gram: Decimal = Field(..., gt=0)
    source: str = Field(default="TREASURY_MANUAL_ORACLE", min_length=2, max_length=128)


class MasterLookupBundleOut(BaseModel):
    vaults: List[VaultOut]
    refiners: List[RefinerOut]
    purities: List[PurityOut]
    banks: List[BankOut]
    current_gold_rate: GoldPriceRateOut | None
