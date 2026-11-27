"""SQLAlchemy ORM models for GoldPAS RWA Tokenization System."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.db_client import Base
from backend.src.constants.enums import (
    GoldBarStatus,
    KYCStatus,
    RedemptionStatus,
    SuccessionStatus,
    WorkflowStatus,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)

    wallet_address: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    cnic: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    iban: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    kyc_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=KYCStatus.NOT_SUBMITTED.value
    )
    kyc_doc_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    kyc_doc_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    kyc_reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    kyc_reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    kyc_tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    is_frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    role: Mapped["Role"] = relationship(back_populates="users")


class Vault(Base):
    __tablename__ = "vaults"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    custodian: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Refiner(Base):
    __tablename__ = "refiners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    lbma_accredited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PurityMaster(Base):
    __tablename__ = "purities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    karat: Mapped[str] = mapped_column(String(16), nullable=False)
    fineness_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    is_mintable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BankMaster(Base):
    __tablename__ = "banks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    swift_code: Mapped[str] = mapped_column(String(32), nullable=False)
    is_islamic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class GoldPriceRate(Base):
    __tablename__ = "gold_price_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pkr_per_gram: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False, default="TREASURY_FEED")
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SystemLog(Base):
    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    metadata_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class WorkflowTask(Base):
    __tablename__ = "workflow_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=WorkflowStatus.PENDING.value, index=True
    )
    maker_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    checker_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    maker_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checker_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payload_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class GoldBar(Base):
    __tablename__ = "gold_bars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial_number: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    vault_id: Mapped[int] = mapped_column(ForeignKey("vaults.id"), nullable=False)
    refiner_id: Mapped[int] = mapped_column(ForeignKey("refiners.id"), nullable=False)
    purity_id: Mapped[int] = mapped_column(ForeignKey("purities.id"), nullable=False)

    gross_weight_grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    fine_weight_grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    assay_doc_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    assay_doc_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    is_encumbered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=GoldBarStatus.PENDING_VERIFICATION.value, index=True
    )

    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    verified_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    onchain_bar_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MintRecord(Base):
    __tablename__ = "mint_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gold_bar_id: Mapped[int] = mapped_column(ForeignKey("gold_bars.id"), nullable=False, index=True)
    recipient_wallet: Mapped[str] = mapped_column(String(64), nullable=False)
    minted_grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    igld_amount_wei: Mapped[Decimal] = mapped_column(Numeric(38, 0), nullable=False)
    minted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PortfolioHolding(Base):
    __tablename__ = "portfolio_holdings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    igld_balance_grams: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    pkr_invested: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class PortfolioTransaction(Base):
    __tablename__ = "portfolio_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tx_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    from_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    to_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    pkr_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    rate_pkr_per_gram: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RedemptionRequest(Base):
    __tablename__ = "redemption_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    voucher_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    grams_redeemed: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    rate_pkr_per_gram: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    gross_pkr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    fee_pkr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    net_pkr_payout: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    bank_code: Mapped[str] = mapped_column(String(32), nullable=False)
    iban: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=RedemptionStatus.REQUESTED.value, index=True
    )
    burn_tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    clearing_reference: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    cleared_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    cleared_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SuccessionCase(Base):
    __tablename__ = "succession_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deceased_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    initiated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    death_cert_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    death_cert_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    frc_doc_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    frc_doc_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    total_estate_grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SuccessionStatus.FROZEN.value, index=True
    )
    freeze_tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    execution_tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    heirs: Mapped[list["SuccessionHeir"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class SuccessionHeir(Base):
    __tablename__ = "succession_heirs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("succession_cases.id"), nullable=False)
    heir_name: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    heir_wallet: Mapped[str] = mapped_column(String(64), nullable=False)
    share_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_grams: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)

    case: Mapped["SuccessionCase"] = relationship(back_populates="heirs")
