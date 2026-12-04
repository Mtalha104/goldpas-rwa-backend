"""Domain enumerations for GoldPAS RWA system."""

from enum import Enum


class RoleName(str, Enum):
    VAULT_MAKER = "VAULT_MAKER"
    COMPLIANCE_CHECKER = "COMPLIANCE_CHECKER"
    TREASURY_ADMIN = "TREASURY_ADMIN"
    SHARIAH_OFFICER = "SHARIAH_OFFICER"
    INVESTOR = "INVESTOR"


class KYCStatus(str, Enum):
    NOT_SUBMITTED = "NOT_SUBMITTED"
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class GoldBarStatus(str, Enum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    MINTED = "MINTED"
    REDEEMED = "REDEEMED"


class WorkflowStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class WorkflowEntityType(str, Enum):
    GOLD_BAR = "GOLD_BAR"
    KYC_PROFILE = "KYC_PROFILE"
    REDEMPTION = "REDEMPTION"
    SUCCESSION = "SUCCESSION"


class RedemptionStatus(str, Enum):
    REQUESTED = "REQUESTED"
    BURNED_ON_CHAIN = "BURNED_ON_CHAIN"
    CLEARED = "CLEARED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SuccessionStatus(str, Enum):
    INITIATED = "INITIATED"
    FROZEN = "FROZEN"
    CALCULATED = "CALCULATED"
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"


class HeirRelationship(str, Enum):
    SPOUSE_HUSBAND = "SPOUSE_HUSBAND"
    SPOUSE_WIFE = "SPOUSE_WIFE"
    SON = "SON"
    DAUGHTER = "DAUGHTER"
    FATHER = "FATHER"
    MOTHER = "MOTHER"
    BROTHER = "BROTHER"  # full brother
    SISTER = "SISTER"  # full sister
