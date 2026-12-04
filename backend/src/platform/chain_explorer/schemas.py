"""Pydantic schemas for the Blockchain Explorer & Lifecycle API."""

from typing import List, Literal, Optional

from pydantic import BaseModel


OnchainStatusLiteral = Literal["CONFIRMED", "UNVERIFIED_OFFLINE", "REVERTED"]
LifecycleStageNameLiteral = Literal[
    "INITIATED",
    "COMPLIANCE_CHECK",
    "RELAYER_SIGNED",
    "MINED_ONCHAIN",
    "FINALIZED",
]
LifecycleStageStatusLiteral = Literal["COMPLETED", "PENDING", "FAILED"]


class ContractAddressesOut(BaseModel):
    kyc_registry: str
    vault_registry: str
    igld_token: str
    succession_executor: str


class VolumeMetricsOut(BaseModel):
    minted_igld_grams: str
    transferred_igld_grams: str
    burned_igld_grams: str
    total_igld_volume_grams: str
    verified_vault_gold_grams: str
    settled_pkr_volume: str


class CumulativeSeriesPointOut(BaseModel):
    index: int
    timestamp: str
    tx_hash: str
    action: str
    module: str
    block_number: Optional[int]
    cumulative_tx_count: int
    delta_grams: str
    cumulative_volume_grams: str


class ModuleBreakdownItemOut(BaseModel):
    module: str
    count: int


class BlockchainSummaryOut(BaseModel):
    chain_connected: bool
    chain_id: int
    rpc_url: str
    latest_block: int
    relayer_address: str
    contracts: ContractAddressesOut
    total_blockchain_transactions: int
    total_cumulative_transactions: int
    onchain_confirmed_count: int
    offchain_lifecycle_events: int
    volume: VolumeMetricsOut
    cumulative_series: List[CumulativeSeriesPointOut]
    module_breakdown: List[ModuleBreakdownItemOut]


class OnchainReceiptInfoOut(BaseModel):
    verified_onchain: bool
    status: OnchainStatusLiteral
    block_number: Optional[int]
    block_hash: Optional[str]
    block_timestamp: Optional[str]
    from_address: Optional[str]
    to_address: Optional[str]
    contract_name: Optional[str]
    gas_used: Optional[int]
    confirmations: int
    log_count: int
    nonce: Optional[int]


class LifecycleStageOut(BaseModel):
    stage: LifecycleStageNameLiteral
    label: str
    status: LifecycleStageStatusLiteral
    timestamp: Optional[str]
    actor: Optional[str]
    detail: str


class BlockchainTransactionOut(BaseModel):
    tx_hash: str
    module: str
    action: str
    entity_type: Optional[str]
    entity_id: Optional[str]
    actor_email: Optional[str]
    amount_grams: Optional[str]
    amount_pkr: Optional[str]
    created_at: str
    onchain: OnchainReceiptInfoOut
    lifecycle: List[LifecycleStageOut]


class RawReceiptLogOut(BaseModel):
    log_index: int
    address: str
    topics: List[str]


class RawReceiptDetailOut(BaseModel):
    transaction_index: Optional[int]
    effective_gas_price: Optional[int]
    input_preview: Optional[str]
    logs: List[RawReceiptLogOut]


class BlockchainTransactionDetailOut(BlockchainTransactionOut):
    raw_receipt: RawReceiptDetailOut
