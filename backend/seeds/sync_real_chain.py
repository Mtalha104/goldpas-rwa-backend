"""Idempotent synchronization script backing all Supabase demo records with real Hardhat EVM transactions."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, selectinload

from backend.config.settings import BACKEND_ROOT, get_settings
from backend.db.logger import get_logger
from backend.db.models import (
    GoldBar,
    GoldPriceRate,
    MintRecord,
    PortfolioHolding,
    PortfolioTransaction,
    RedemptionRequest,
    SuccessionCase,
    SystemLog,
    User,
)
from backend.db.web3_client import web3_client
from backend.src.constants.enums import GoldBarStatus, KYCStatus, RedemptionStatus, RoleName
from backend.src.modules.settlement.rules.gold_pkr_pricing import compute_gross_pkr_value
from backend.src.modules.settlement.rules.redemption_fee import (
    compute_redemption_fee_and_net,
)
from backend.src.platform.chain_gateway.gateway import WEI_PER_GRAM, chain_gateway

logger = get_logger("sync_real_chain")

PROJECT_ROOT = BACKEND_ROOT.parent
DEPLOYMENTS_PATH = PROJECT_ROOT / "chain" / "deployments.json"


def _check_tx_onchain(tx_hash: Optional[str]) -> Tuple[bool, Optional[int], Optional[datetime]]:
    """Return (confirmed, block_number, canonical_timestamp) from live RPC."""
    if not tx_hash:
        return False, None, None
    try:
        receipt = web3_client.w3.eth.get_transaction_receipt(tx_hash)
        if receipt is None or int(receipt.get("status", 0)) != 1:
            return False, None, None
        block_num = int(receipt["blockNumber"])
        block = web3_client.w3.eth.get_block(block_num)
        base_dt = datetime.fromtimestamp(int(block["timestamp"]), tz=timezone.utc)
        # Sub-second monotonic offset by block_num keeps automined same-second blocks strictly ordered
        return True, block_num, base_dt + timedelta(milliseconds=block_num)
    except Exception:
        return False, None, None


def _sync_audit_log(
    session: Session,
    *,
    old_tx_hash: Optional[str],
    new_tx_hash: str,
    actor: Optional[User],
    action: str,
    module: str,
    entity_type: str,
    entity_id: str | int,
    metadata: Dict[str, Any],
    created_at: datetime,
) -> None:
    eid = str(entity_id)
    if old_tx_hash and old_tx_hash.lower() != new_tx_hash.lower():
        stale_logs = (
            session.execute(
                select(SystemLog).where(SystemLog.tx_hash == old_tx_hash)
            )
            .scalars()
            .all()
        )
        for sl in stale_logs:
            sl.tx_hash = new_tx_hash
            if sl.action == "REDEMPTION_PKR_CLEARED":
                sl.created_at = created_at + timedelta(seconds=2)
            else:
                sl.created_at = created_at

    existing = (
        session.execute(
            select(SystemLog).where(
                SystemLog.tx_hash == new_tx_hash,
                SystemLog.action == action,
            )
        )
        .scalars()
        .first()
    )
    if existing is None:
        session.add(
            SystemLog(
                actor_user_id=actor.id if actor else None,
                actor_email=actor.email if actor else None,
                action=action,
                module=module,
                entity_type=entity_type,
                entity_id=eid,
                tx_hash=new_tx_hash,
                metadata_json=metadata,
                created_at=created_at,
            )
        )
    else:
        existing.created_at = created_at
        existing.metadata_json = metadata


def _load_deployments_manifest() -> Dict[str, Any]:
    if not DEPLOYMENTS_PATH.exists():
        return {}
    return json.loads(DEPLOYMENTS_PATH.read_text(encoding="utf-8"))


def sync_real_chain() -> Dict[str, Any]:
    get_settings.cache_clear()
    settings = get_settings()

    if settings.CHAIN_MOCK_FALLBACK:
        raise RuntimeError(
            "CHAIN_MOCK_FALLBACK must be false in backend/.env before running sync_real_chain!"
        )
    if not web3_client.is_connected():
        raise RuntimeError(
            f"Hardhat RPC node at {settings.RPC_URL} is not reachable!"
        )

    manifest = _load_deployments_manifest()
    if manifest.get("contracts"):
        c = manifest["contracts"]
        expected_pairs = [
            ("KYCComplianceRegistry", settings.KYC_COMPLIANCE_REGISTRY_ADDRESS),
            ("GoldVaultRegistry", settings.GOLD_VAULT_REGISTRY_ADDRESS),
            ("InstitutionalGoldToken", settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS),
            ("ShariahSuccessionExecutor", settings.SHARIAH_SUCCESSION_EXECUTOR_ADDRESS),
        ]
        for name, env_addr in expected_pairs:
            deployed_addr = c.get(name, {}).get("address", "")
            if deployed_addr and deployed_addr.lower() != env_addr.lower():
                raise RuntimeError(
                    f"Contract mismatch for {name}: .env={env_addr} vs deployments.json={deployed_addr}"
                )

    seed_whitelist_by_email: Dict[str, str] = {
        item["email"].lower(): item["txHash"]
        for item in manifest.get("seedTransactions", {}).get("whitelistedUsers", [])
        if item.get("email") and item.get("txHash")
    }
    seed_bars_by_serial: Dict[str, Dict[str, Any]] = manifest.get(
        "seedTransactions", {}
    ).get("verifiedBars", {})

    engine = create_engine(settings.SYNC_DATABASE_URL, pool_pre_ping=True)
    summary_stats: Dict[str, int] = {
        "kyc_synced": 0,
        "bars_synced": 0,
        "mints_synced": 0,
        "transfers_synced": 0,
        "redemptions_synced": 0,
    }

    with Session(engine) as session:
        users = list(session.execute(select(User).order_by(User.id.asc())).scalars().all())
        users_by_email = {u.email.lower(): u for u in users}
        users_by_id = {u.id: u for u in users}

        checker = users_by_email.get("checker@goldpas.pk")
        treasury = users_by_email.get("treasury@goldpas.pk")
        investor1 = users_by_email.get("investor1@goldpas.pk")
        investor2 = users_by_email.get("investor2@goldpas.pk")

        if not all([checker, treasury, investor1, investor2]):
            raise RuntimeError("Demo users missing — run seed_roles_and_users first.")

        rate_row = (
            session.execute(
                select(GoldPriceRate).order_by(GoldPriceRate.effective_at.desc()).limit(1)
            )
            .scalars()
            .first()
        )
        rate_pkr = Decimal(str(rate_row.pkr_per_gram)) if rate_row else Decimal("24500.00")

        # 1. Sync KYC Whitelists for all APPROVED users
        for user in users:
            if user.kyc_status != KYCStatus.APPROVED.value or not user.wallet_address:
                continue
            old_tx = user.kyc_tx_hash
            ok, _, blk_dt = _check_tx_onchain(old_tx)
            real_tx = old_tx

            if not ok:
                manifest_tx = seed_whitelist_by_email.get(user.email.lower())
                m_ok, _, m_dt = _check_tx_onchain(manifest_tx)
                if m_ok and manifest_tx:
                    real_tx = manifest_tx
                    blk_dt = m_dt
                else:
                    doc_hash = user.kyc_doc_hash or hashlib.sha256(
                        f"kyc:{user.email}:{user.wallet_address.lower()}".encode("utf-8")
                    ).hexdigest()
                    real_tx = chain_gateway.whitelist_account(user.wallet_address, doc_hash)
                    _, _, blk_dt = _check_tx_onchain(real_tx)

            reviewer = checker if user.id != checker.id else treasury
            ts = blk_dt or datetime.now(timezone.utc)
            user.kyc_tx_hash = real_tx
            user.kyc_reviewed_by = reviewer.id
            user.kyc_reviewed_at = ts
            _sync_audit_log(
                session,
                old_tx_hash=old_tx,
                new_tx_hash=real_tx,  # type: ignore[arg-type]
                actor=reviewer,
                action="KYC_APPROVED",
                module="iam",
                entity_type="USER",
                entity_id=user.id,
                metadata={"wallet_address": user.wallet_address, "notes": "Verified on-chain KYC whitelist"},
                created_at=ts,
            )
            summary_stats["kyc_synced"] += 1

        session.flush()

        # 2. Sync Verified / Minted Gold Bars
        bars = list(session.execute(select(GoldBar).order_by(GoldBar.id.asc())).scalars().all())
        bars_by_id = {b.id: b for b in bars}
        primary_bar: Optional[GoldBar] = None

        for bar in bars:
            if bar.status not in {GoldBarStatus.VERIFIED.value, GoldBarStatus.MINTED.value}:
                continue
            if primary_bar is None or bar.serial_number == "ARY-KHI-2026-0001":
                primary_bar = bar

            expected_bar_id = "0x" + hashlib.sha256(bar.serial_number.encode("utf-8")).hexdigest()
            old_tx = bar.tx_hash
            ok, _, blk_dt = _check_tx_onchain(old_tx)
            real_tx = old_tx

            if not ok:
                m_bar = seed_bars_by_serial.get(bar.serial_number)
                m_tx = m_bar.get("txHash") if m_bar else None
                m_ok, _, m_dt = _check_tx_onchain(m_tx)
                if m_ok and m_tx:
                    real_tx = m_tx
                    blk_dt = m_dt
                else:
                    _, real_tx = chain_gateway.register_verified_bar(
                        serial_number=bar.serial_number,
                        fine_weight_grams=Decimal(str(bar.fine_weight_grams)),
                        assay_doc_hash=bar.assay_doc_hash,
                    )
                    _, _, blk_dt = _check_tx_onchain(real_tx)

            ts = blk_dt or datetime.now(timezone.utc)
            bar.onchain_bar_id = expected_bar_id
            bar.tx_hash = real_tx
            bar.verified_by = bar.verified_by or checker.id
            bar.verified_at = ts
            _sync_audit_log(
                session,
                old_tx_hash=old_tx,
                new_tx_hash=real_tx,  # type: ignore[arg-type]
                actor=checker,
                action="GOLD_BAR_VERIFIED",
                module="gold_custody",
                entity_type="GOLD_BAR",
                entity_id=bar.id,
                metadata={
                    "serial_number": bar.serial_number,
                    "fine_grams": str(bar.fine_weight_grams),
                    "notes": "Verified physical bar custody on GoldVaultRegistry",
                },
                created_at=ts,
            )
            summary_stats["bars_synced"] += 1

        session.flush()

        if primary_bar is None:
            raise RuntimeError("No verified gold bar found in database.")

        # 3. Sync or Seed Mint Records (ensure Treasury holds ample IGLD liquidity)
        mints = list(
            session.execute(select(MintRecord).order_by(MintRecord.id.asc())).scalars().all()
        )
        if not mints:
            mint_grams = Decimal("500.0000")
            amount_wei, mint_tx = chain_gateway.mint_against_bar(
                bar_id_hex=primary_bar.onchain_bar_id or primary_bar.serial_number,
                recipient_wallet=treasury.wallet_address,  # type: ignore[arg-type]
                grams=mint_grams,
            )
            _, _, mint_dt = _check_tx_onchain(mint_tx)
            ts = mint_dt or datetime.now(timezone.utc)
            new_mint = MintRecord(
                gold_bar_id=primary_bar.id,
                recipient_wallet=treasury.wallet_address,  # type: ignore[arg-type]
                minted_grams=mint_grams,
                igld_amount_wei=Decimal(amount_wei),
                minted_by=treasury.id,
                tx_hash=mint_tx,
                created_at=ts,
            )
            session.add(new_mint)
            session.flush()
            _sync_audit_log(
                session,
                old_tx_hash=None,
                new_tx_hash=mint_tx,
                actor=treasury,
                action="IGLD_MINTED",
                module="tokenization",
                entity_type="GOLD_BAR",
                entity_id=primary_bar.id,
                metadata={
                    "serial_number": primary_bar.serial_number,
                    "minted_grams": str(mint_grams),
                    "recipient_wallet": treasury.wallet_address,
                },
                created_at=ts,
            )
            summary_stats["mints_synced"] += 1
        else:
            for m in mints:
                old_tx = m.tx_hash
                ok, _, blk_dt = _check_tx_onchain(old_tx)
                if not ok:
                    bar = bars_by_id.get(m.gold_bar_id, primary_bar)
                    amount_wei, real_tx = chain_gateway.mint_against_bar(
                        bar_id_hex=bar.onchain_bar_id or bar.serial_number,
                        recipient_wallet=m.recipient_wallet,
                        grams=Decimal(str(m.minted_grams)),
                    )
                    _, _, blk_dt = _check_tx_onchain(real_tx)
                    m.tx_hash = real_tx
                    m.igld_amount_wei = Decimal(amount_wei)
                ts = blk_dt or m.created_at
                m.created_at = ts
                bar = bars_by_id.get(m.gold_bar_id, primary_bar)
                _sync_audit_log(
                    session,
                    old_tx_hash=old_tx,
                    new_tx_hash=m.tx_hash,
                    actor=users_by_id.get(m.minted_by, treasury),
                    action="IGLD_MINTED",
                    module="tokenization",
                    entity_type="GOLD_BAR",
                    entity_id=m.gold_bar_id,
                    metadata={
                        "serial_number": bar.serial_number,
                        "minted_grams": str(m.minted_grams),
                        "recipient_wallet": m.recipient_wallet,
                    },
                    created_at=ts,
                )
                summary_stats["mints_synced"] += 1

        session.flush()

        # 4. Sync existing Portfolio BUY & P2P_TRANSFER rows + seed rich demo BUY & P2P_TRANSFER
        ptxs = list(
            session.execute(
                select(PortfolioTransaction)
                .where(PortfolioTransaction.tx_type.in_(["BUY", "P2P_TRANSFER"]))
                .order_by(PortfolioTransaction.id.asc())
            )
            .scalars()
            .all()
        )

        for ptx in ptxs:
            old_tx = ptx.tx_hash
            ok, _, blk_dt = _check_tx_onchain(old_tx)
            grams = Decimal(str(ptx.grams))
            if not ok:
                if ptx.tx_type == "BUY":
                    ptx.from_user_id = ptx.from_user_id or treasury.id
                    sender_wallet = treasury.wallet_address
                    receiver_user = users_by_id.get(ptx.to_user_id or investor1.id, investor1)
                    receiver_wallet = receiver_user.wallet_address
                else:
                    sender_user = users_by_id.get(ptx.from_user_id or investor1.id, investor1)
                    receiver_user = users_by_id.get(ptx.to_user_id or investor2.id, investor2)
                    sender_wallet = sender_user.wallet_address
                    receiver_wallet = receiver_user.wallet_address

                real_tx = chain_gateway.transfer_igld(
                    from_wallet=sender_wallet,  # type: ignore[arg-type]
                    to_wallet=receiver_wallet,  # type: ignore[arg-type]
                    grams=grams,
                )
                _, _, blk_dt = _check_tx_onchain(real_tx)
                ptx.tx_hash = real_tx

            ts = blk_dt or ptx.created_at
            ptx.created_at = ts
            if ptx.tx_type == "BUY":
                actor_u = users_by_id.get(ptx.to_user_id or investor1.id, investor1)
                _sync_audit_log(
                    session,
                    old_tx_hash=old_tx,
                    new_tx_hash=ptx.tx_hash,  # type: ignore[arg-type]
                    actor=actor_u,
                    action="PORTFOLIO_BUY_IGLD",
                    module="portfolio",
                    entity_type="PORTFOLIO_TX",
                    entity_id=ptx.id,
                    metadata={"grams": str(ptx.grams), "pkr_amount": str(ptx.pkr_amount)},
                    created_at=ts,
                )
            else:
                sender_u = users_by_id.get(ptx.from_user_id or investor1.id, investor1)
                recv_u = users_by_id.get(ptx.to_user_id or investor2.id, investor2)
                _sync_audit_log(
                    session,
                    old_tx_hash=old_tx,
                    new_tx_hash=ptx.tx_hash,  # type: ignore[arg-type]
                    actor=sender_u,
                    action="PORTFOLIO_P2P_TRANSFER",
                    module="portfolio",
                    entity_type="PORTFOLIO_TX",
                    entity_id=ptx.id,
                    metadata={
                        "to_user_id": recv_u.id,
                        "to_email": recv_u.email,
                        "grams": str(ptx.grams),
                    },
                    created_at=ts,
                )
            summary_stats["transfers_synced"] += 1

        session.flush()

        # Ensure investor1 has >= 50g bought so demo P2P + demo Redemption + live SQA flows have plenty of balance
        inv1_bought = sum(
            (
                Decimal(str(p.grams))
                for p in ptxs
                if p.tx_type == "BUY" and p.to_user_id == investor1.id
            ),
            Decimal("0.0000"),
        )
        if inv1_bought < Decimal("25.0000"):
            buy_grams = Decimal("50.0000")
            buy_pkr = (buy_grams * rate_pkr).quantize(Decimal("0.01"))
            buy_tx = chain_gateway.transfer_igld(
                from_wallet=treasury.wallet_address,  # type: ignore[arg-type]
                to_wallet=investor1.wallet_address,  # type: ignore[arg-type]
                grams=buy_grams,
            )
            _, _, buy_dt = _check_tx_onchain(buy_tx)
            ts = buy_dt or datetime.now(timezone.utc)
            new_buy = PortfolioTransaction(
                tx_type="BUY",
                from_user_id=treasury.id,
                to_user_id=investor1.id,
                grams=buy_grams,
                pkr_amount=buy_pkr,
                rate_pkr_per_gram=rate_pkr,
                tx_hash=buy_tx,
                created_at=ts,
            )
            session.add(new_buy)
            session.flush()
            _sync_audit_log(
                session,
                old_tx_hash=None,
                new_tx_hash=buy_tx,
                actor=investor1,
                action="PORTFOLIO_BUY_IGLD",
                module="portfolio",
                entity_type="PORTFOLIO_TX",
                entity_id=new_buy.id,
                metadata={"grams": str(buy_grams), "pkr_amount": str(buy_pkr)},
                created_at=ts,
            )
            summary_stats["transfers_synced"] += 1

        # Ensure at least one P2P_TRANSFER exists
        has_p2p = any(p.tx_type == "P2P_TRANSFER" for p in ptxs)
        if not has_p2p:
            p2p_grams = Decimal("12.5000")
            p2p_tx = chain_gateway.transfer_igld(
                from_wallet=investor1.wallet_address,  # type: ignore[arg-type]
                to_wallet=investor2.wallet_address,  # type: ignore[arg-type]
                grams=p2p_grams,
            )
            _, _, p2p_dt = _check_tx_onchain(p2p_tx)
            ts = p2p_dt or datetime.now(timezone.utc)
            new_p2p = PortfolioTransaction(
                tx_type="P2P_TRANSFER",
                from_user_id=investor1.id,
                to_user_id=investor2.id,
                grams=p2p_grams,
                pkr_amount=Decimal("0.00"),
                rate_pkr_per_gram=rate_pkr,
                tx_hash=p2p_tx,
                created_at=ts,
            )
            session.add(new_p2p)
            session.flush()
            _sync_audit_log(
                session,
                old_tx_hash=None,
                new_tx_hash=p2p_tx,
                actor=investor1,
                action="PORTFOLIO_P2P_TRANSFER",
                module="portfolio",
                entity_type="PORTFOLIO_TX",
                entity_id=new_p2p.id,
                metadata={
                    "to_user_id": investor2.id,
                    "to_email": investor2.email,
                    "grams": str(p2p_grams),
                },
                created_at=ts,
            )
            summary_stats["transfers_synced"] += 1

        session.flush()

        # 5. Sync or Seed Redemption Requests
        redemptions = list(
            session.execute(
                select(RedemptionRequest).order_by(RedemptionRequest.id.asc())
            )
            .scalars()
            .all()
        )
        if not redemptions:
            redeem_grams = Decimal("5.0000")
            voucher = "RDM-DEMO-2026-0001"
            gross_pkr = compute_gross_pkr_value(
                grams=redeem_grams, rate_pkr_per_gram=rate_pkr
            )
            fee_pkr, net_pkr = compute_redemption_fee_and_net(gross_pkr=gross_pkr)
            burn_tx = chain_gateway.burn_for_pkr_redemption(
                wallet_address=investor1.wallet_address,  # type: ignore[arg-type]
                grams=redeem_grams,
                voucher_number=voucher,
            )
            _, _, burn_dt = _check_tx_onchain(burn_tx)
            ts = burn_dt or datetime.now(timezone.utc)
            cleared_ts = ts + timedelta(seconds=2)

            red = RedemptionRequest(
                voucher_number=voucher,
                user_id=investor1.id,
                grams_redeemed=redeem_grams,
                rate_pkr_per_gram=rate_pkr,
                gross_pkr=gross_pkr,
                fee_pkr=fee_pkr,
                net_pkr_payout=net_pkr,
                bank_code="MEEZAN",
                iban=investor1.iban or "PK36MEZN0002100101234567",
                status=RedemptionStatus.CLEARED.value,
                burn_tx_hash=burn_tx,
                clearing_reference="MEZN-RTGS-20260001",
                cleared_by=treasury.id,
                created_at=ts,
                cleared_at=cleared_ts,
            )
            session.add(red)
            session.flush()
            session.add(
                PortfolioTransaction(
                    tx_type="REDEEM",
                    from_user_id=investor1.id,
                    to_user_id=None,
                    grams=redeem_grams,
                    pkr_amount=net_pkr,
                    rate_pkr_per_gram=rate_pkr,
                    tx_hash=burn_tx,
                    created_at=ts,
                )
            )
            _sync_audit_log(
                session,
                old_tx_hash=None,
                new_tx_hash=burn_tx,
                actor=investor1,
                action="REDEMPTION_BURNED",
                module="settlement",
                entity_type="REDEMPTION",
                entity_id=red.id,
                metadata={"voucher": voucher, "net_pkr": str(net_pkr)},
                created_at=ts,
            )
            _sync_audit_log(
                session,
                old_tx_hash=None,
                new_tx_hash=burn_tx,
                actor=treasury,
                action="REDEMPTION_PKR_CLEARED",
                module="settlement",
                entity_type="REDEMPTION",
                entity_id=red.id,
                metadata={
                    "voucher": voucher,
                    "clearing_reference": "MEZN-RTGS-20260001",
                },
                created_at=cleared_ts,
            )
            summary_stats["redemptions_synced"] += 1
        else:
            for red in redemptions:
                if red.status not in {
                    RedemptionStatus.BURNED_ON_CHAIN.value,
                    RedemptionStatus.CLEARED.value,
                }:
                    continue
                old_tx = red.burn_tx_hash
                ok, _, blk_dt = _check_tx_onchain(old_tx)
                inv_user = users_by_id.get(red.user_id, investor1)
                if not ok:
                    real_tx = chain_gateway.burn_for_pkr_redemption(
                        wallet_address=inv_user.wallet_address,  # type: ignore[arg-type]
                        grams=Decimal(str(red.grams_redeemed)),
                        voucher_number=red.voucher_number,
                    )
                    _, _, blk_dt = _check_tx_onchain(real_tx)
                    red.burn_tx_hash = real_tx

                    redeem_ptxs = (
                        session.execute(
                            select(PortfolioTransaction).where(
                                PortfolioTransaction.tx_type == "REDEEM",
                                PortfolioTransaction.tx_hash == old_tx,
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for rptx in redeem_ptxs:
                        rptx.tx_hash = real_tx
                        if blk_dt:
                            rptx.created_at = blk_dt

                ts = blk_dt or red.created_at
                red.created_at = ts
                if red.cleared_at and red.cleared_at < ts:
                    red.cleared_at = ts + timedelta(seconds=2)

                _sync_audit_log(
                    session,
                    old_tx_hash=old_tx,
                    new_tx_hash=red.burn_tx_hash,  # type: ignore[arg-type]
                    actor=inv_user,
                    action="REDEMPTION_BURNED",
                    module="settlement",
                    entity_type="REDEMPTION",
                    entity_id=red.id,
                    metadata={
                        "voucher": red.voucher_number,
                        "net_pkr": str(red.net_pkr_payout),
                    },
                    created_at=ts,
                )
                summary_stats["redemptions_synced"] += 1

        # 6. Sync any Succession Cases if present (both freeze_tx_hash and execution_tx_hash)
        cases = list(
            session.execute(
                select(SuccessionCase)
                .options(selectinload(SuccessionCase.heirs))
                .order_by(SuccessionCase.id.asc())
            )
            .scalars()
            .all()
        )
        for case in cases:
            deceased = users_by_id.get(case.deceased_user_id)
            officer = users_by_id.get(case.initiated_by)
            if case.freeze_tx_hash and deceased and deceased.wallet_address:
                ok, _, blk_dt = _check_tx_onchain(case.freeze_tx_hash)
                if not ok:
                    old_f = case.freeze_tx_hash
                    new_f = chain_gateway.set_account_frozen(deceased.wallet_address, True)
                    _, _, blk_dt = _check_tx_onchain(new_f)
                    case.freeze_tx_hash = new_f
                    if blk_dt:
                        case.created_at = blk_dt
                    _sync_audit_log(
                        session,
                        old_tx_hash=old_f,
                        new_tx_hash=new_f,
                        actor=officer,
                        action="SUCCESSION_WALLET_FROZEN",
                        module="succession",
                        entity_type="SUCCESSION_CASE",
                        entity_id=case.id,
                        metadata={
                            "deceased_user_id": deceased.id,
                            "estate_grams": str(case.total_estate_grams),
                        },
                        created_at=blk_dt or case.created_at,
                    )
            if (
                case.execution_tx_hash
                and deceased
                and deceased.wallet_address
                and case.heirs
            ):
                ok_e, _, exec_blk_dt = _check_tx_onchain(case.execution_tx_hash)
                if not ok_e:
                    old_e = case.execution_tx_hash
                    case_hash = hashlib.sha256(
                        f"{case.id}:{case.death_cert_hash}:{case.frc_doc_hash}".encode()
                    ).hexdigest()
                    new_e = chain_gateway.execute_succession(
                        deceased_wallet=deceased.wallet_address,
                        heir_wallets=[h.heir_wallet for h in case.heirs],
                        share_bps=[h.share_bps for h in case.heirs],
                        case_hash=case_hash,
                    )
                    _, _, exec_blk_dt = _check_tx_onchain(new_e)
                    case.execution_tx_hash = new_e
                    if exec_blk_dt:
                        case.executed_at = exec_blk_dt
                    _sync_audit_log(
                        session,
                        old_tx_hash=old_e,
                        new_tx_hash=new_e,
                        actor=officer,
                        action="SUCCESSION_EXECUTED",
                        module="succession",
                        entity_type="SUCCESSION_CASE",
                        entity_id=case.id,
                        metadata={"heirs_count": len(case.heirs)},
                        created_at=exec_blk_dt or case.executed_at or case.created_at,
                    )

        session.flush()

        # 7. Reconcile off-chain PortfolioHoldings 1:1 with live on-chain ERC-20 balances
        all_buys = list(
            session.execute(
                select(PortfolioTransaction).where(PortfolioTransaction.tx_type == "BUY")
            )
            .scalars()
            .all()
        )
        for u in users:
            if not u.wallet_address:
                continue
            live_wei = chain_gateway.get_igld_balance_wei(u.wallet_address)
            live_grams = (Decimal(live_wei) / WEI_PER_GRAM).quantize(Decimal("0.0001"))

            holding = (
                session.execute(
                    select(PortfolioHolding).where(PortfolioHolding.user_id == u.id)
                )
                .scalars()
                .first()
            )
            if holding is None and (
                u.role.name in {RoleName.INVESTOR.value, RoleName.TREASURY_ADMIN.value}
                or live_grams > Decimal("0")
            ):
                holding = PortfolioHolding(
                    user_id=u.id,
                    igld_balance_grams=live_grams,
                    pkr_invested=Decimal("0.00"),
                )
                session.add(holding)

            if holding is not None:
                holding.igld_balance_grams = live_grams
                user_pkr = sum(
                    (
                        Decimal(str(b.pkr_amount))
                        for b in all_buys
                        if b.to_user_id == u.id
                    ),
                    Decimal("0.00"),
                )
                holding.pkr_invested = user_pkr.quantize(Decimal("0.01"))

        session.commit()

        # Final verification audit: confirm zero unverified tx_hashes remain in system_logs
        tx_logs = list(
            session.execute(
                select(SystemLog).where(SystemLog.tx_hash.is_not(None))
            )
            .scalars()
            .all()
        )
        unverified = [
            lg.tx_hash for lg in tx_logs if not _check_tx_onchain(lg.tx_hash)[0]
        ]
        if unverified:
            raise RuntimeError(
                f"Found unverified tx_hashes after sync: {unverified}"
            )

    latest_block = int(web3_client.w3.eth.block_number)
    result = {
        **summary_stats,
        "latest_block": latest_block,
        "verified_log_rows": len(tx_logs),
    }
    logger.info("Real chain synchronization complete: %s", result)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    sync_real_chain()
