"""Pydantic schemas for IAM & KYC."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=4)


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: RoleOut
    wallet_address: Optional[str]
    cnic: Optional[str]
    iban: Optional[str]
    kyc_status: str
    kyc_tx_hash: Optional[str]
    is_frozen: bool
    is_active: bool
    created_at: datetime
    kyc_doc_path: Optional[str] = Field(default=None, exclude=True)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_kyc_document(self) -> bool:
        return bool(self.kyc_doc_path)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class KYCReviewRequest(BaseModel):
    approved: bool
    notes: Optional[str] = None
