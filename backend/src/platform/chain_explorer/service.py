"""Service for aggregating, deduplicating, and live-enriching blockchain transactions."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import threading
from typing import Any, Dict, List, Optional, Tuple

from eth_account import Account
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.config.settings import Settings, get_settings
from backend.db.logger import get_logger
from backend.db.models import (
    GoldBar,
    MintRecord,
    PortfolioTransaction,
    RedemptionRequest,
    SuccessionCase,
    SystemLog,
    User,
    WorkflowTask,
)
from backend.db.web3_client import web3_client
from backend.src.constants.enums import GoldBarStatus, RedemptionStatus, WorkflowEntityType
from backend.src.errors.exceptions import NotFoundError
from backend.src.platform.chain_explorer.schemas import (
    BlockchainSummaryOut,
    BlockchainTransactionDetailOut,
    BlockchainTransactionOut,
    ContractAddressesOut,
    CumulativeSeriesPointOut,
    LifecycleStageOut,
    ModuleBreakdownItemOut,
    OnchainReceiptInfoOut,
    RawReceiptDetailOut,
    RawReceiptLogOut,
    VolumeMetricsOut,
)

logger = get_logger("chain_explorer")

FOUR_DP = Decimal("0.0001")
TWO_DP = Decimal("0.01")


def _fmt_grams(val: Decimal) -> str:
    return str(Decimal(str(val)).quantize(FOUR_DP))


def _fmt_pkr(val: Decimal) -> str:
    return str(Decimal(str(val)).quantize(TWO_DP))


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    norm = _ensure_utc(dt)
    return norm.isoformat() if norm is not None else None


def _normalize_tx_hash(tx_hash: str) -> str:
    cleaned = tx_hash.strip()
    if not cleaned.lower().startswith("0x"):
        cleaned = "0x" + cleaned
    return "0x" + cleaned[2:].lower()


def _to_0x_hex(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return "0x" + bytes(value).hex()
    if hasattr(value, "hex") and callable(value.hex):
        h = value.hex()
        return h if h.startswith("0x") else f"0x{h}"
    text = str(value)
    if not text:
        return None
    return text if text.startswith("0x") else f"0x{text}"


@dataclass
class _AggregatedTxRecord:
    tx_hash: str
    module: str
    action: str
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    actor_email: Optional[str] = None
    amount_grams: Optional[Decimal] = None
    amount_pkr: Optional[Decimal] = None
    volume_category: Optional[str] = None  # "MINT" | "TRANSFER" | "BURN" | None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Lifecycle correlation hints
    initiated_at: Optional[datetime] = None
    initiated_actor: Optional[str] = None
    initiated_detail: str = ""

    compliance_at: Optional[datetime] = None
    compliance_actor: Optional[str] = None
    compliance_detail: str = ""

    finalized_at: Optional[datetime] = None
    finalized_actor: Optional[str] = None
    finalized_detail: str = ""

    default_contract_name: Optional[str] = None
    priority: int = 0  # Domain tables override generic SystemLog rows


class ChainExplorerService:
    """Aggregates off-chain domain + audit records with live EVM receipt telemetry."""

    _heal_lock = threading.Lock()

    @classmethod
    def _try_auto_heal_unverified(
        cls, session: AsyncSession, settings: Settings, connected: bool
    ) -> bool:
        """If live chain restarted and DB holds unverified hashes, replay & rewrite via sync_real_chain."""
        if not connected or settings.CHAIN_MOCK_FALLBACK or not isinstance(session, AsyncSession):
            return False
        if not cls._heal_lock.acquire(blocking=False):
            return False
        try:
            from backend.seeds.sync_real_chain import sync_real_chain

            logger.info("Detected unverified DB tx_hashes against live chain; running sync_real_chain...")
            sync_real_chain()
            session.expire_all()
            return True
        except Exception as exc:
            logger.warning("Auto-heal sync_real_chain skipped/failed: %s", exc)
            return False
        finally:
            cls._heal_lock.release()

    @staticmethod
    def _contract_map(settings: Settings) -> Dict[str, str]:
        return {
            settings.KYC_COMPLIANCE_REGISTRY_ADDRESS.lower(): "KYCComplianceRegistry",
            settings.GOLD_VAULT_REGISTRY_ADDRESS.lower(): "GoldVaultRegistry",
            settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS.lower(): "InstitutionalGoldToken",
            settings.SHARIAH_SUCCESSION_EXECUTOR_ADDRESS.lower(): "ShariahSuccessionExecutor",
        }

    @staticmethod
    def _relayer_address(settings: Settings) -> str:
        try:
            return Account.from_key(settings.RELAYER_PRIVATE_KEY).address
        except Exception:
            return web3_client.relayer.address

    @classmethod
    def _probe_chain_head(cls, settings: Settings) -> Tuple[bool, int, int]:
        connected = web3_client.is_connected()
        if not connected:
            return False, settings.CHAIN_ID, 0
        try:
            w3 = web3_client.w3
            chain_id = int(w3.eth.chain_id)
            latest_block = int(w3.eth.block_number)
            return True, chain_id, latest_block
        except Exception as exc:
            logger.warning("Failed reading chain head from RPC: %s", exc)
            return False, settings.CHAIN_ID, 0

    @classmethod
    def _enrich_single_tx(
        cls,
        tx_hash: str,
        *,
        connected: bool,
        latest_block: int,
        contract_lookup: Dict[str, str],
        default_contract_name: Optional[str],
        block_cache: Dict[int, Any],
        include_raw_receipt: bool = False,
    ) -> Tuple[OnchainReceiptInfoOut, Optional[RawReceiptDetailOut]]:
        offline_info = OnchainReceiptInfoOut(
            verified_onchain=False,
            status="UNVERIFIED_OFFLINE",
            block_number=None,
            block_hash=None,
            block_timestamp=None,
            from_address=None,
            to_address=None,
            contract_name=default_contract_name,
            gas_used=None,
            confirmations=0,
            log_count=0,
            nonce=None,
        )
        empty_raw = (
            RawReceiptDetailOut(
                transaction_index=None,
                effective_gas_price=None,
                input_preview=None,
                logs=[],
            )
            if include_raw_receipt
            else None
        )

        if not connected:
            return offline_info, empty_raw

        w3 = web3_client.w3
        try:
            receipt = w3.eth.get_transaction_receipt(tx_hash)
        except Exception:
            return offline_info, empty_raw

        if receipt is None:
            return offline_info, empty_raw

        try:
            raw_tx = w3.eth.get_transaction(tx_hash)
        except Exception:
            raw_tx = None

        receipt_status = int(receipt.get("status", 0))
        verified_onchain = receipt_status == 1
        status_literal = "CONFIRMED" if verified_onchain else "REVERTED"

        block_number = (
            int(receipt["blockNumber"])
            if receipt.get("blockNumber") is not None
            else None
        )
        block_hash = _to_0x_hex(receipt.get("blockHash"))

        block_timestamp_iso: Optional[str] = None
        if block_number is not None:
            try:
                if block_number not in block_cache:
                    block_cache[block_number] = w3.eth.get_block(block_number)
                blk = block_cache[block_number]
                if blk and blk.get("timestamp") is not None:
                    block_timestamp_iso = datetime.fromtimestamp(
                        int(blk["timestamp"]), tz=timezone.utc
                    ).isoformat()
            except Exception:
                block_timestamp_iso = None

        from_addr = receipt.get("from") or (raw_tx.get("from") if raw_tx else None)
        to_addr = (
            receipt.get("to")
            or (raw_tx.get("to") if raw_tx else None)
            or receipt.get("contractAddress")
        )
        contract_name = default_contract_name
        if to_addr:
            mapped = contract_lookup.get(str(to_addr).lower())
            if mapped:
                contract_name = mapped

        gas_used = (
            int(receipt["gasUsed"]) if receipt.get("gasUsed") is not None else None
        )
        confirmations = (
            max(1, latest_block - block_number + 1)
            if block_number is not None and latest_block >= block_number
            else (1 if block_number is not None else 0)
        )
        logs_raw = list(receipt.get("logs") or [])
        nonce = (
            int(raw_tx["nonce"])
            if raw_tx is not None and raw_tx.get("nonce") is not None
            else None
        )

        onchain = OnchainReceiptInfoOut(
            verified_onchain=verified_onchain,
            status=status_literal,
            block_number=block_number,
            block_hash=block_hash,
            block_timestamp=block_timestamp_iso,
            from_address=str(from_addr) if from_addr else None,
            to_address=str(to_addr) if to_addr else None,
            contract_name=contract_name,
            gas_used=gas_used,
            confirmations=confirmations,
            log_count=len(logs_raw),
            nonce=nonce,
        )

        raw_detail: Optional[RawReceiptDetailOut] = None
        if include_raw_receipt:
            tx_idx = (
                int(receipt["transactionIndex"])
                if receipt.get("transactionIndex") is not None
                else None
            )
            eff_gas_price = (
                int(receipt["effectiveGasPrice"])
                if receipt.get("effectiveGasPrice") is not None
                else 0
            )
            input_preview: Optional[str] = None
            if raw_tx is not None and raw_tx.get("input") is not None:
                inp_hex = _to_0x_hex(raw_tx.get("input")) or "0x"
                input_preview = (
                    inp_hex[:66] + "..." if len(inp_hex) > 66 else inp_hex
                )

            parsed_logs: List[RawReceiptLogOut] = []
            for idx, lg in enumerate(logs_raw):
                lg_idx = (
                    int(lg["logIndex"])
                    if lg.get("logIndex") is not None
                    else idx
                )
                lg_addr = str(lg.get("address") or "")
                lg_topics = [
                    t_hex
                    for t in (lg.get("topics") or [])
                    if (t_hex := _to_0x_hex(t)) is not None
                ]
                parsed_logs.append(
                    RawReceiptLogOut(
                        log_index=lg_idx,
                        address=lg_addr,
                        topics=lg_topics,
                    )
                )

            raw_detail = RawReceiptDetailOut(
                transaction_index=tx_idx,
                effective_gas_price=eff_gas_price,
                input_preview=input_preview,
                logs=parsed_logs,
            )

        return onchain, raw_detail

    @classmethod
    def _build_lifecycle(
        cls,
        rec: _AggregatedTxRecord,
        onchain: OnchainReceiptInfoOut,
        *,
        chain_id: int,
        rpc_url: str,
        relayer_address: str,
    ) -> List[LifecycleStageOut]:
        created_dt = _ensure_utc(rec.created_at) or datetime.now(timezone.utc)
        raw_init_dt = _ensure_utc(rec.initiated_at) or created_dt
        raw_comp_dt = _ensure_utc(rec.compliance_at)
        raw_fin_dt = _ensure_utc(rec.finalized_at) or created_dt

        block_dt: Optional[datetime] = None
        if onchain.block_timestamp:
            try:
                block_dt = _ensure_utc(datetime.fromisoformat(onchain.block_timestamp))
            except Exception:
                block_dt = None

        if block_dt is not None:
            # Enforce strict causal monotonicity: init <= compliance <= relayer <= mined <= finalized
            init_dt = min(raw_init_dt, block_dt)
            if raw_comp_dt is not None and raw_comp_dt <= block_dt:
                comp_dt = max(init_dt, raw_comp_dt)
            else:
                comp_dt = init_dt
            relayer_dt = max(comp_dt, block_dt)
            mined_dt = max(relayer_dt, block_dt)
            fin_dt = max(mined_dt, raw_fin_dt)
        else:
            init_dt = raw_init_dt
            comp_dt = max(init_dt, raw_comp_dt) if raw_comp_dt is not None else init_dt
            relayer_dt = max(comp_dt, created_dt)
            mined_dt = relayer_dt
            fin_dt = max(mined_dt, raw_fin_dt)

        init_ts = _iso(init_dt)
        comp_ts = _iso(comp_dt)
        relayer_ts = _iso(relayer_dt)

        contract_target = onchain.contract_name or rec.default_contract_name or "EVM Contract"
        if onchain.nonce is not None:
            relayer_detail = (
                f"Relayer signed & broadcast raw transaction (nonce #{onchain.nonce}) "
                f"to {contract_target}"
            )
        else:
            relayer_detail = (
                f"Submitted transaction payload via institutional relayer to {contract_target}"
            )

        if onchain.status == "CONFIRMED":
            mined_status = "COMPLETED"
            mined_ts = _iso(mined_dt)
            mined_actor = f"Chain {chain_id} · Block #{onchain.block_number}"
            gas_str = f"{onchain.gas_used:,}" if onchain.gas_used is not None else "0"
            plural = "" if onchain.log_count == 1 else "s"
            mined_detail = (
                f"Confirmed on-chain in block #{onchain.block_number} "
                f"({gas_str} gas used, {onchain.log_count} event log{plural})"
            )

            fin_status = "COMPLETED"
            fin_ts = _iso(fin_dt)
            fin_actor = rec.finalized_actor or rec.actor_email or "GoldPAS Audit Ledger"
            fin_detail = rec.finalized_detail or (
                f"Receipt verified & persisted in PostgreSQL audit ledger "
                f"({onchain.confirmations} confirmation{'s' if onchain.confirmations != 1 else ''})"
            )
        elif onchain.status == "REVERTED":
            mined_status = "FAILED"
            mined_ts = _iso(mined_dt)
            mined_actor = f"Chain {chain_id} · Block #{onchain.block_number}"
            mined_detail = (
                f"EVM execution reverted in block #{onchain.block_number} "
                f"({onchain.gas_used or 0:,} gas used)"
            )
            fin_status = "FAILED"
            fin_ts = _iso(fin_dt)
            fin_actor = "GoldPAS Audit Ledger"
            fin_detail = "Ledger settlement halted due to on-chain revert"
        else:
            mined_status = "PENDING"
            mined_ts = None
            mined_actor = rpc_url
            mined_detail = "Awaiting live block receipt confirmation from EVM RPC node"

            fin_status = "PENDING"
            fin_ts = None
            fin_actor = "GoldPAS Audit Ledger"
            fin_detail = "Recorded in off-chain database; awaiting on-chain block confirmation"

        return [
            LifecycleStageOut(
                stage="INITIATED",
                label="Transaction Initiated",
                status="COMPLETED",
                timestamp=init_ts,
                actor=rec.initiated_actor or rec.actor_email or "System",
                detail=rec.initiated_detail
                or f"{rec.action} initiated in {rec.module} module",
            ),
            LifecycleStageOut(
                stage="COMPLIANCE_CHECK",
                label="Compliance & Parity Check",
                status="COMPLETED",
                timestamp=comp_ts,
                actor=rec.compliance_actor or rec.actor_email or "Compliance Engine",
                detail=rec.compliance_detail
                or "RBAC authorization, KYC whitelist & reserve rules verified",
            ),
            LifecycleStageOut(
                stage="RELAYER_SIGNED",
                label="Relayer Signed & Broadcast",
                status="COMPLETED",
                timestamp=relayer_ts,
                actor=onchain.from_address or relayer_address,
                detail=relayer_detail,
            ),
            LifecycleStageOut(
                stage="MINED_ONCHAIN",
                label="Mined On-Chain",
                status=mined_status,  # type: ignore[arg-type]
                timestamp=mined_ts,
                actor=mined_actor,
                detail=mined_detail,
            ),
            LifecycleStageOut(
                stage="FINALIZED",
                label="Ledger Finalized",
                status=fin_status,  # type: ignore[arg-type]
                timestamp=fin_ts,
                actor=fin_actor,
                detail=fin_detail,
            ),
        ]

    @classmethod
    async def _collect_db_records(
        cls, session: AsyncSession
    ) -> Tuple[List[_AggregatedTxRecord], int, Decimal]:
        """Load and deduplicate blockchain transactions + count off-chain lifecycle events."""
        users = list((await session.execute(select(User))).scalars().all())
        users_by_id: Dict[int, User] = {u.id: u for u in users}

        workflows = list((await session.execute(select(WorkflowTask))).scalars().all())
        wf_by_entity: Dict[Tuple[str, int], WorkflowTask] = {}
        for wf in workflows:
            wf_by_entity[(wf.entity_type, wf.entity_id)] = wf

        bars = list((await session.execute(select(GoldBar))).scalars().all())
        bars_by_id: Dict[int, GoldBar] = {b.id: b for b in bars}

        mints = list((await session.execute(select(MintRecord))).scalars().all())
        portfolio_txs = list(
            (await session.execute(select(PortfolioTransaction))).scalars().all()
        )
        redemptions = list(
            (await session.execute(select(RedemptionRequest))).scalars().all()
        )
        succession_cases = list(
            (
                await session.execute(
                    select(SuccessionCase).options(selectinload(SuccessionCase.heirs))
                )
            )
            .scalars()
            .all()
        )
        system_logs = list((await session.execute(select(SystemLog))).scalars().all())

        # Index off-chain logs for KYC submission timestamps & count off-chain lifecycle events
        kyc_submit_by_user: Dict[int, SystemLog] = {}
        offchain_domain_event_count = 0
        logged_bar_reg_ids: set[str] = set()

        for log in system_logs:
            if log.action == "KYC_SUBMITTED" and log.entity_id and log.entity_id.isdigit():
                kyc_submit_by_user[int(log.entity_id)] = log
            if log.action == "GOLD_BAR_REGISTERED" and log.entity_id:
                logged_bar_reg_ids.add(str(log.entity_id))

            if log.tx_hash is None:
                if log.action != "USER_LOGIN":
                    offchain_domain_event_count += 1
            elif log.action == "REDEMPTION_PKR_CLEARED":
                # Off-chain bank payout callback referencing an earlier burn_tx_hash
                offchain_domain_event_count += 1

        # Include seeded workflow tasks that didn't write a GOLD_BAR_REGISTERED system_log row
        for wf in workflows:
            if (
                wf.entity_type == WorkflowEntityType.GOLD_BAR.value
                and str(wf.entity_id) not in logged_bar_reg_ids
            ):
                offchain_domain_event_count += 1

        verified_vault_grams = sum(
            (
                Decimal(str(b.fine_weight_grams))
                for b in bars
                if b.status in {GoldBarStatus.VERIFIED.value, GoldBarStatus.MINTED.value}
                and not b.is_encumbered
            ),
            Decimal("0.0000"),
        )

        records_by_hash: Dict[str, _AggregatedTxRecord] = {}

        def _upsert(rec: _AggregatedTxRecord) -> None:
            norm_hash = _normalize_tx_hash(rec.tx_hash)
            rec.tx_hash = norm_hash
            rec.created_at = _ensure_utc(rec.created_at) or datetime.now(timezone.utc)
            existing = records_by_hash.get(norm_hash)
            if existing is None or rec.priority >= existing.priority:
                records_by_hash[norm_hash] = rec

        # 1. System audit logs (baseline priority = 1, enriched/overridden by domain tables)
        default_contract_by_module = {
            "iam": "KYCComplianceRegistry",
            "gold_custody": "GoldVaultRegistry",
            "tokenization": "InstitutionalGoldToken",
            "portfolio": "InstitutionalGoldToken",
            "settlement": "InstitutionalGoldToken",
            "succession": "ShariahSuccessionExecutor",
        }
        for log in system_logs:
            if not log.tx_hash or log.action == "REDEMPTION_PKR_CLEARED":
                continue
            meta = log.metadata_json or {}
            grams_val: Optional[Decimal] = None
            for k in ("minted_grams", "grams", "fine_grams", "estate_grams"):
                if meta.get(k) is not None:
                    try:
                        grams_val = Decimal(str(meta[k]))
                        break
                    except Exception:
                        pass
            pkr_val: Optional[Decimal] = None
            for k in ("pkr_amount", "net_pkr"):
                if meta.get(k) is not None:
                    try:
                        pkr_val = Decimal(str(meta[k]))
                        break
                    except Exception:
                        pass
            vol_cat: Optional[str] = None
            if log.action == "IGLD_MINTED":
                vol_cat = "MINT"
            elif log.action in {"PORTFOLIO_BUY_IGLD", "PORTFOLIO_P2P_TRANSFER", "SUCCESSION_EXECUTED"}:
                vol_cat = "TRANSFER"
            elif log.action == "REDEMPTION_BURNED":
                vol_cat = "BURN"

            _upsert(
                _AggregatedTxRecord(
                    tx_hash=log.tx_hash,
                    module=log.module,
                    action=log.action,
                    entity_type=log.entity_type,
                    entity_id=log.entity_id,
                    actor_email=log.actor_email,
                    amount_grams=grams_val,
                    amount_pkr=pkr_val,
                    volume_category=vol_cat,
                    created_at=_ensure_utc(log.created_at) or datetime.now(timezone.utc),
                    initiated_at=_ensure_utc(log.created_at),
                    initiated_actor=log.actor_email,
                    default_contract_name=default_contract_by_module.get(log.module),
                    priority=1,
                )
            )

        # 2. Users (KYC on-chain whitelisting)
        for u in users:
            if not u.kyc_tx_hash:
                continue
            reviewer = users_by_id.get(u.kyc_reviewed_by) if u.kyc_reviewed_by else None
            sub_log = kyc_submit_by_user.get(u.id)
            reviewed_dt = (
                _ensure_utc(u.kyc_reviewed_at)
                or _ensure_utc(u.updated_at)
                or _ensure_utc(u.created_at)
                or datetime.now(timezone.utc)
            )
            init_dt = (
                _ensure_utc(sub_log.created_at)
                if sub_log is not None
                else (_ensure_utc(u.created_at) or reviewed_dt)
            )
            wallet_short = (u.wallet_address or "")[:10]
            _upsert(
                _AggregatedTxRecord(
                    tx_hash=u.kyc_tx_hash,
                    module="iam",
                    action="KYC_APPROVED",
                    entity_type="USER",
                    entity_id=str(u.id),
                    actor_email=reviewer.email if reviewer else u.email,
                    amount_grams=None,
                    amount_pkr=None,
                    volume_category=None,
                    created_at=reviewed_dt,
                    initiated_at=init_dt,
                    initiated_actor=u.email,
                    initiated_detail=(
                        f"KYC identity & wallet {wallet_short}... submitted for {u.full_name}"
                    ),
                    compliance_at=reviewed_dt,
                    compliance_actor=(
                        reviewer.email if reviewer else "checker@goldpas.pk"
                    ),
                    compliance_detail=(
                        "Compliance Checker approved CNIC, IBAN & AML screening for EVM whitelist"
                    ),
                    finalized_at=reviewed_dt,
                    finalized_actor=reviewer.email if reviewer else "GoldPAS IAM",
                    finalized_detail=(
                        f"Wallet {u.wallet_address} marked APPROVED & whitelisted on KYCComplianceRegistry"
                    ),
                    default_contract_name="KYCComplianceRegistry",
                    priority=2,
                )
            )

        # 3. Gold Bars (Custody verification on GoldVaultRegistry)
        for bar in bars:
            if not bar.tx_hash:
                continue
            maker = users_by_id.get(bar.registered_by)
            checker = users_by_id.get(bar.verified_by) if bar.verified_by else None
            wf = wf_by_entity.get((WorkflowEntityType.GOLD_BAR.value, bar.id))

            init_dt = (
                _ensure_utc(wf.created_at)
                if wf is not None
                else _ensure_utc(bar.created_at)
            )
            ver_dt = (
                _ensure_utc(bar.verified_at)
                or (_ensure_utc(wf.decided_at) if wf is not None else None)
                or _ensure_utc(bar.created_at)
                or datetime.now(timezone.utc)
            )
            fine_g = Decimal(str(bar.fine_weight_grams))
            checker_note = (
                wf.checker_notes
                if wf and wf.checker_notes
                else "Assay SHA-256 & LBMA serial verified"
            )

            _upsert(
                _AggregatedTxRecord(
                    tx_hash=bar.tx_hash,
                    module="gold_custody",
                    action="GOLD_BAR_VERIFIED",
                    entity_type="GOLD_BAR",
                    entity_id=str(bar.id),
                    actor_email=(
                        checker.email
                        if checker
                        else (maker.email if maker else None)
                    ),
                    amount_grams=fine_g,
                    amount_pkr=None,
                    volume_category=None,
                    created_at=ver_dt,
                    initiated_at=init_dt,
                    initiated_actor=maker.email if maker else "maker@goldpas.pk",
                    initiated_detail=(
                        f"Vault Maker registered physical bar {bar.serial_number} "
                        f"({_fmt_grams(fine_g)}g fine gold)"
                    ),
                    compliance_at=ver_dt,
                    compliance_actor=(
                        checker.email if checker else "checker@goldpas.pk"
                    ),
                    compliance_detail=(
                        f"Maker-Checker dual approval passed: {checker_note}"
                    ),
                    finalized_at=ver_dt,
                    finalized_actor=(
                        checker.email if checker else "GoldPAS Vault Custody"
                    ),
                    finalized_detail=(
                        f"Bar {bar.serial_number} ({_fmt_grams(fine_g)}g) anchored on GoldVaultRegistry"
                    ),
                    default_contract_name="GoldVaultRegistry",
                    priority=2,
                )
            )

        # 4. Mint Records (1:1 IGLD issuance on InstitutionalGoldToken)
        for m in mints:
            if not m.tx_hash:
                continue
            minter = users_by_id.get(m.minted_by)
            bar = bars_by_id.get(m.gold_bar_id)
            mint_dt = _ensure_utc(m.created_at) or datetime.now(timezone.utc)
            grams = Decimal(str(m.minted_grams))
            serial = bar.serial_number if bar else f"BAR-{m.gold_bar_id}"

            _upsert(
                _AggregatedTxRecord(
                    tx_hash=m.tx_hash,
                    module="tokenization",
                    action="IGLD_MINTED",
                    entity_type="GOLD_BAR",
                    entity_id=str(m.gold_bar_id),
                    actor_email=minter.email if minter else "treasury@goldpas.pk",
                    amount_grams=grams,
                    amount_pkr=None,
                    volume_category="MINT",
                    created_at=mint_dt,
                    initiated_at=mint_dt,
                    initiated_actor=minter.email if minter else "treasury@goldpas.pk",
                    initiated_detail=(
                        f"Treasury initiated {_fmt_grams(grams)}g IGLD issuance against {serial}"
                    ),
                    compliance_at=mint_dt,
                    compliance_actor="Reserve Supply Parity Guard",
                    compliance_detail=(
                        f"Verified 1:1 vault reserve backing & recipient whitelist ({m.recipient_wallet[:10]}...)"
                    ),
                    finalized_at=mint_dt,
                    finalized_actor=minter.email if minter else "GoldPAS Treasury",
                    finalized_detail=(
                        f"Minted {_fmt_grams(grams)}g IGLD to {m.recipient_wallet[:10]}... & updated bar custody ledger"
                    ),
                    default_contract_name="InstitutionalGoldToken",
                    priority=2,
                )
            )

        # 5. Portfolio Transactions (BUY & P2P_TRANSFER; REDEEM is handled by RedemptionRequest)
        for ptx in portfolio_txs:
            if not ptx.tx_hash or ptx.tx_type == "REDEEM":
                continue
            from_user = users_by_id.get(ptx.from_user_id) if ptx.from_user_id else None
            to_user = users_by_id.get(ptx.to_user_id) if ptx.to_user_id else None
            ptx_dt = _ensure_utc(ptx.created_at) or datetime.now(timezone.utc)
            grams = Decimal(str(ptx.grams))
            pkr = Decimal(str(ptx.pkr_amount))

            if ptx.tx_type == "BUY":
                actor_email = to_user.email if to_user else None
                action = "PORTFOLIO_BUY_IGLD"
                init_detail = (
                    f"Investor ordered {_fmt_grams(grams)}g fractional IGLD "
                    f"(PKR {_fmt_pkr(pkr)} @ PKR {_fmt_pkr(Decimal(str(ptx.rate_pkr_per_gram)))}/g)"
                )
                comp_detail = (
                    "Verified investor KYC approval, non-frozen wallet & treasury IGLD liquidity"
                )
                fin_detail = (
                    f"Transferred {_fmt_grams(grams)}g IGLD to investor wallet & updated portfolio holding"
                )
                amount_pkr: Optional[Decimal] = pkr
            else:
                actor_email = from_user.email if from_user else None
                action = "PORTFOLIO_P2P_TRANSFER"
                recipient_label = to_user.email if to_user else f"User #{ptx.to_user_id}"
                init_detail = (
                    f"Initiated P2P transfer of {_fmt_grams(grams)}g IGLD to {recipient_label}"
                )
                comp_detail = (
                    "Verified sender & recipient KYC whitelisting, non-frozen status & balance"
                )
                fin_detail = (
                    f"Settled {_fmt_grams(grams)}g IGLD transfer between investor portfolios"
                )
                amount_pkr = pkr if pkr > Decimal("0") else None

            _upsert(
                _AggregatedTxRecord(
                    tx_hash=ptx.tx_hash,
                    module="portfolio",
                    action=action,
                    entity_type="PORTFOLIO_TX",
                    entity_id=str(ptx.id),
                    actor_email=actor_email,
                    amount_grams=grams,
                    amount_pkr=amount_pkr,
                    volume_category="TRANSFER",
                    created_at=ptx_dt,
                    initiated_at=ptx_dt,
                    initiated_actor=actor_email or "Investor",
                    initiated_detail=init_detail,
                    compliance_at=ptx_dt,
                    compliance_actor="KYC & Transfer Rule Guard",
                    compliance_detail=comp_detail,
                    finalized_at=ptx_dt,
                    finalized_actor=actor_email or "GoldPAS Portfolio",
                    finalized_detail=fin_detail,
                    default_contract_name="InstitutionalGoldToken",
                    priority=2,
                )
            )

        # 6. Redemption Requests (Burn on InstitutionalGoldToken + PKR bank settlement)
        for red in redemptions:
            if not red.burn_tx_hash:
                continue
            investor = users_by_id.get(red.user_id)
            clearer = users_by_id.get(red.cleared_by) if red.cleared_by else None
            red_dt = _ensure_utc(red.created_at) or datetime.now(timezone.utc)
            cleared_dt = _ensure_utc(red.cleared_at)
            grams = Decimal(str(red.grams_redeemed))
            net_pkr = Decimal(str(red.net_pkr_payout))

            if red.status == RedemptionStatus.CLEARED.value:
                fin_dt = cleared_dt or red_dt
                fin_actor = (
                    clearer.email if clearer else "treasury@goldpas.pk"
                )
                fin_detail = (
                    f"PKR {_fmt_pkr(net_pkr)} settled to {red.bank_code} ({red.iban}) · "
                    f"Ref {red.clearing_reference or red.voucher_number}"
                )
            else:
                fin_dt = red_dt
                fin_actor = investor.email if investor else "GoldPAS Settlement"
                fin_detail = (
                    f"Burned {_fmt_grams(grams)}g IGLD under voucher {red.voucher_number}; "
                    f"PKR {_fmt_pkr(net_pkr)} bank payout queued"
                )

            _upsert(
                _AggregatedTxRecord(
                    tx_hash=red.burn_tx_hash,
                    module="settlement",
                    action="REDEMPTION_BURNED",
                    entity_type="REDEMPTION",
                    entity_id=str(red.id),
                    actor_email=investor.email if investor else None,
                    amount_grams=grams,
                    amount_pkr=net_pkr,
                    volume_category="BURN",
                    created_at=red_dt,
                    initiated_at=red_dt,
                    initiated_actor=investor.email if investor else "Investor",
                    initiated_detail=(
                        f"Redemption {red.voucher_number} requested for {_fmt_grams(grams)}g IGLD "
                        f"-> {red.bank_code}"
                    ),
                    compliance_at=red_dt,
                    compliance_actor="Settlement Compliance Guard",
                    compliance_detail=(
                        f"Verified approved KYC, IBAN {red.iban[:10]}... & redeemable IGLD balance"
                    ),
                    finalized_at=fin_dt,
                    finalized_actor=fin_actor,
                    finalized_detail=fin_detail,
                    default_contract_name="InstitutionalGoldToken",
                    priority=3,
                )
            )

        # 7. Succession Cases (Freeze on KYCComplianceRegistry + Split on ShariahSuccessionExecutor)
        for case in succession_cases:
            officer = users_by_id.get(case.initiated_by)
            deceased = users_by_id.get(case.deceased_user_id)
            officer_email = officer.email if officer else "shariah@goldpas.pk"
            deceased_label = deceased.email if deceased else f"User #{case.deceased_user_id}"
            estate_g = Decimal(str(case.total_estate_grams))
            case_dt = _ensure_utc(case.created_at) or datetime.now(timezone.utc)

            if case.freeze_tx_hash:
                _upsert(
                    _AggregatedTxRecord(
                        tx_hash=case.freeze_tx_hash,
                        module="succession",
                        action="SUCCESSION_WALLET_FROZEN",
                        entity_type="SUCCESSION_CASE",
                        entity_id=str(case.id),
                        actor_email=officer_email,
                        amount_grams=estate_g,
                        amount_pkr=None,
                        volume_category=None,
                        created_at=case_dt,
                        initiated_at=case_dt,
                        initiated_actor=officer_email,
                        initiated_detail=(
                            f"Shariah estate freeze opened for {deceased_label} "
                            f"({_fmt_grams(estate_g)}g IGLD)"
                        ),
                        compliance_at=case_dt,
                        compliance_actor=officer_email,
                        compliance_detail=(
                            "Death certificate & NADRA Family Registration Certificate hashes verified"
                        ),
                        finalized_at=case_dt,
                        finalized_actor=officer_email,
                        finalized_detail=(
                            f"Deceased wallet frozen on KYCComplianceRegistry pending Faraid distribution"
                        ),
                        default_contract_name="KYCComplianceRegistry",
                        priority=2,
                    )
                )

            if case.execution_tx_hash:
                exec_dt = _ensure_utc(case.executed_at) or case_dt
                heirs_count = len(case.heirs) if case.heirs else 0
                _upsert(
                    _AggregatedTxRecord(
                        tx_hash=case.execution_tx_hash,
                        module="succession",
                        action="SUCCESSION_EXECUTED",
                        entity_type="SUCCESSION_CASE",
                        entity_id=str(case.id),
                        actor_email=officer_email,
                        amount_grams=estate_g,
                        amount_pkr=None,
                        volume_category="TRANSFER",
                        created_at=exec_dt,
                        initiated_at=case_dt,
                        initiated_actor=officer_email,
                        initiated_detail=(
                            f"Faraid inheritance case #{case.id} prepared for {_fmt_grams(estate_g)}g estate"
                        ),
                        compliance_at=exec_dt,
                        compliance_actor=officer_email,
                        compliance_detail=(
                            f"Islamic Faraid shares validated across {heirs_count} legal heir(s) (10,000 BPS)"
                        ),
                        finalized_at=exec_dt,
                        finalized_actor=officer_email,
                        finalized_detail=(
                            f"Atomic on-chain Faraid split distributed {_fmt_grams(estate_g)}g IGLD to {heirs_count} heir(s)"
                        ),
                        default_contract_name="ShariahSuccessionExecutor",
                        priority=2,
                    )
                )

        chronological = sorted(
            records_by_hash.values(),
            key=lambda r: (r.created_at, r.tx_hash),
        )
        return chronological, offchain_domain_event_count, verified_vault_grams

    @classmethod
    async def get_summary(cls, session: AsyncSession) -> BlockchainSummaryOut:
        settings = get_settings()
        connected, chain_id, latest_block = cls._probe_chain_head(settings)
        relayer_addr = cls._relayer_address(settings)
        contract_lookup = cls._contract_map(settings)

        records, offchain_domain_events, verified_vault_grams = (
            await cls._collect_db_records(session)
        )

        block_cache: Dict[int, Any] = {}
        enriched: List[Tuple[_AggregatedTxRecord, OnchainReceiptInfoOut]] = []
        for rec in records:
            onchain, _ = cls._enrich_single_tx(
                rec.tx_hash,
                connected=connected,
                latest_block=latest_block,
                contract_lookup=contract_lookup,
                default_contract_name=rec.default_contract_name,
                block_cache=block_cache,
                include_raw_receipt=False,
            )
            enriched.append((rec, onchain))

        if any(oc.status == "UNVERIFIED_OFFLINE" for _, oc in enriched):
            if cls._try_auto_heal_unverified(session, settings, connected):
                _, chain_id, latest_block = cls._probe_chain_head(settings)
                records, offchain_domain_events, verified_vault_grams = (
                    await cls._collect_db_records(session)
                )
                block_cache.clear()
                enriched = []
                for rec in records:
                    onchain, _ = cls._enrich_single_tx(
                        rec.tx_hash,
                        connected=connected,
                        latest_block=latest_block,
                        contract_lookup=contract_lookup,
                        default_contract_name=rec.default_contract_name,
                        block_cache=block_cache,
                        include_raw_receipt=False,
                    )
                    enriched.append((rec, onchain))

        # Sort oldest-first using (created_at, block_number, tx_hash) for deterministic monotonic series
        enriched.sort(
            key=lambda pair: (
                pair[0].created_at,
                pair[1].block_number if pair[1].block_number is not None else -1,
                pair[0].tx_hash,
            )
        )

        total_blockchain_txs = len(enriched)
        onchain_confirmed_count = sum(
            1 for _, oc in enriched if oc.verified_onchain
        )
        unverified_tx_count = total_blockchain_txs - onchain_confirmed_count
        offchain_lifecycle_events = offchain_domain_events + unverified_tx_count
        total_cumulative_txs = onchain_confirmed_count + offchain_lifecycle_events

        minted_grams = Decimal("0.0000")
        transferred_grams = Decimal("0.0000")
        burned_grams = Decimal("0.0000")
        settled_pkr = Decimal("0.00")

        cumulative_series: List[CumulativeSeriesPointOut] = []
        running_volume = Decimal("0.0000")
        module_counter: Counter[str] = Counter()

        for idx, (rec, oc) in enumerate(enriched, start=1):
            module_counter[rec.module] += 1
            grams = rec.amount_grams or Decimal("0.0000")
            delta_grams = Decimal("0.0000")

            if rec.volume_category == "MINT":
                minted_grams += grams
                delta_grams = grams
            elif rec.volume_category == "TRANSFER":
                transferred_grams += grams
                delta_grams = grams
            elif rec.volume_category == "BURN":
                burned_grams += grams
                delta_grams = grams

            if rec.amount_pkr is not None and rec.amount_pkr > Decimal("0"):
                settled_pkr += rec.amount_pkr

            running_volume += delta_grams
            cumulative_series.append(
                CumulativeSeriesPointOut(
                    index=idx,
                    timestamp=_iso(rec.created_at) or "",
                    tx_hash=rec.tx_hash,
                    action=rec.action,
                    module=rec.module,
                    block_number=oc.block_number,
                    cumulative_tx_count=idx,
                    delta_grams=_fmt_grams(delta_grams),
                    cumulative_volume_grams=_fmt_grams(running_volume),
                )
            )

        total_igld_volume = minted_grams + transferred_grams + burned_grams

        module_breakdown = [
            ModuleBreakdownItemOut(module=mod, count=cnt)
            for mod, cnt in sorted(
                module_counter.items(), key=lambda item: (-item[1], item[0])
            )
        ]

        return BlockchainSummaryOut(
            chain_connected=connected,
            chain_id=chain_id,
            rpc_url=settings.RPC_URL,
            latest_block=latest_block,
            relayer_address=relayer_addr,
            contracts=ContractAddressesOut(
                kyc_registry=settings.KYC_COMPLIANCE_REGISTRY_ADDRESS,
                vault_registry=settings.GOLD_VAULT_REGISTRY_ADDRESS,
                igld_token=settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS,
                succession_executor=settings.SHARIAH_SUCCESSION_EXECUTOR_ADDRESS,
            ),
            total_blockchain_transactions=total_blockchain_txs,
            total_cumulative_transactions=total_cumulative_txs,
            onchain_confirmed_count=onchain_confirmed_count,
            offchain_lifecycle_events=offchain_lifecycle_events,
            volume=VolumeMetricsOut(
                minted_igld_grams=_fmt_grams(minted_grams),
                transferred_igld_grams=_fmt_grams(transferred_grams),
                burned_igld_grams=_fmt_grams(burned_grams),
                total_igld_volume_grams=_fmt_grams(total_igld_volume),
                verified_vault_gold_grams=_fmt_grams(verified_vault_grams),
                settled_pkr_volume=_fmt_pkr(settled_pkr),
            ),
            cumulative_series=cumulative_series,
            module_breakdown=module_breakdown,
        )

    @classmethod
    def _to_transaction_out(
        cls,
        rec: _AggregatedTxRecord,
        onchain: OnchainReceiptInfoOut,
        *,
        chain_id: int,
        rpc_url: str,
        relayer_address: str,
    ) -> BlockchainTransactionOut:
        lifecycle = cls._build_lifecycle(
            rec,
            onchain,
            chain_id=chain_id,
            rpc_url=rpc_url,
            relayer_address=relayer_address,
        )
        return BlockchainTransactionOut(
            tx_hash=rec.tx_hash,
            module=rec.module,
            action=rec.action,
            entity_type=rec.entity_type,
            entity_id=rec.entity_id,
            actor_email=rec.actor_email,
            amount_grams=(
                _fmt_grams(rec.amount_grams)
                if rec.amount_grams is not None
                else None
            ),
            amount_pkr=(
                _fmt_pkr(rec.amount_pkr) if rec.amount_pkr is not None else None
            ),
            created_at=_iso(rec.created_at) or "",
            onchain=onchain,
            lifecycle=lifecycle,
        )

    @classmethod
    async def list_transactions(
        cls,
        session: AsyncSession,
        *,
        module: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
    ) -> List[BlockchainTransactionOut]:
        settings = get_settings()
        connected, chain_id, latest_block = cls._probe_chain_head(settings)
        relayer_addr = cls._relayer_address(settings)
        contract_lookup = cls._contract_map(settings)

        records, _, _ = await cls._collect_db_records(session)

        mod_filter = (
            module.strip().lower()
            if module and module.strip().lower() not in {"", "all"}
            else None
        )
        if mod_filter:
            records = [r for r in records if r.module.lower() == mod_filter]

        block_cache: Dict[int, Any] = {}
        enriched_items: List[Tuple[_AggregatedTxRecord, OnchainReceiptInfoOut]] = []
        for rec in records:
            onchain, _ = cls._enrich_single_tx(
                rec.tx_hash,
                connected=connected,
                latest_block=latest_block,
                contract_lookup=contract_lookup,
                default_contract_name=rec.default_contract_name,
                block_cache=block_cache,
                include_raw_receipt=False,
            )
            enriched_items.append((rec, onchain))

        if any(oc.status == "UNVERIFIED_OFFLINE" for _, oc in enriched_items):
            if cls._try_auto_heal_unverified(session, settings, connected):
                _, chain_id, latest_block = cls._probe_chain_head(settings)
                records, _, _ = await cls._collect_db_records(session)
                if mod_filter:
                    records = [r for r in records if r.module.lower() == mod_filter]
                block_cache.clear()
                enriched_items = []
                for rec in records:
                    onchain, _ = cls._enrich_single_tx(
                        rec.tx_hash,
                        connected=connected,
                        latest_block=latest_block,
                        contract_lookup=contract_lookup,
                        default_contract_name=rec.default_contract_name,
                        block_cache=block_cache,
                        include_raw_receipt=False,
                    )
                    enriched_items.append((rec, onchain))

        if search and search.strip():
            q = search.strip().lower()
            filtered: List[Tuple[_AggregatedTxRecord, OnchainReceiptInfoOut]] = []
            for rec, oc in enriched_items:
                haystack = " ".join(
                    filter(
                        None,
                        [
                            rec.tx_hash,
                            rec.module,
                            rec.action,
                            rec.entity_type,
                            rec.entity_id,
                            rec.actor_email,
                            oc.contract_name,
                            oc.from_address,
                            oc.to_address,
                            str(oc.block_number) if oc.block_number is not None else None,
                        ],
                    )
                ).lower()
                if q in haystack:
                    filtered.append((rec, oc))
            enriched_items = filtered

        # Newest-first
        enriched_items.sort(
            key=lambda pair: (
                pair[0].created_at,
                pair[1].block_number if pair[1].block_number is not None else -1,
                pair[0].tx_hash,
            ),
            reverse=True,
        )

        return [
            cls._to_transaction_out(
                rec,
                oc,
                chain_id=chain_id,
                rpc_url=settings.RPC_URL,
                relayer_address=relayer_addr,
            )
            for rec, oc in enriched_items[:limit]
        ]

    @classmethod
    async def get_transaction_detail(
        cls, session: AsyncSession, *, tx_hash: str
    ) -> BlockchainTransactionDetailOut:
        norm_hash = _normalize_tx_hash(tx_hash)
        settings = get_settings()
        connected, chain_id, latest_block = cls._probe_chain_head(settings)
        relayer_addr = cls._relayer_address(settings)
        contract_lookup = cls._contract_map(settings)

        records, _, _ = await cls._collect_db_records(session)
        matched = next((r for r in records if r.tx_hash == norm_hash), None)

        block_cache: Dict[int, Any] = {}
        onchain, raw_receipt = cls._enrich_single_tx(
            norm_hash,
            connected=connected,
            latest_block=latest_block,
            contract_lookup=contract_lookup,
            default_contract_name=(
                matched.default_contract_name if matched else None
            ),
            block_cache=block_cache,
            include_raw_receipt=True,
        )

        if matched is None:
            if not onchain.verified_onchain and onchain.status != "REVERTED":
                raise NotFoundError(f"Blockchain transaction '{tx_hash}' not found")
            # Direct on-chain transaction (e.g., contract deployment or direct RPC tx)
            ts = (
                datetime.fromisoformat(onchain.block_timestamp)
                if onchain.block_timestamp
                else datetime.now(timezone.utc)
            )
            matched = _AggregatedTxRecord(
                tx_hash=norm_hash,
                module="chain_gateway",
                action=(
                    "CONTRACT_DEPLOYED"
                    if onchain.contract_name and onchain.to_address
                    else "ONCHAIN_EXECUTION"
                ),
                entity_type="EVM_TX",
                entity_id=str(onchain.block_number or 0),
                actor_email=onchain.from_address or relayer_addr,
                amount_grams=None,
                amount_pkr=None,
                created_at=ts,
                initiated_at=ts,
                initiated_actor=onchain.from_address or relayer_addr,
                initiated_detail="Direct EVM transaction submitted to local Hardhat node",
                compliance_at=ts,
                compliance_actor="EVM Consensus",
                compliance_detail="Validated transaction signature, nonce & chain ID",
                finalized_at=ts,
                finalized_actor="Hardhat EVM",
                finalized_detail="Committed to canonical EVM state trie",
                default_contract_name=onchain.contract_name,
            )

        base_out = cls._to_transaction_out(
            matched,
            onchain,
            chain_id=chain_id,
            rpc_url=settings.RPC_URL,
            relayer_address=relayer_addr,
        )
        return BlockchainTransactionDetailOut(
            **base_out.model_dump(),
            raw_receipt=raw_receipt
            or RawReceiptDetailOut(
                transaction_index=None,
                effective_gas_price=None,
                input_preview=None,
                logs=[],
            ),
        )
