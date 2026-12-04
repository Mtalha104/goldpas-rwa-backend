"""Comprehensive unit & contract tests for backend/src/platform/chain_explorer."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, List
from unittest.mock import MagicMock, patch

import pytest

from backend.app import create_app
from backend.config.settings import get_settings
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
from backend.src.constants.enums import (
    GoldBarStatus,
    KYCStatus,
    RedemptionStatus,
    SuccessionStatus,
    WorkflowEntityType,
    WorkflowStatus,
)
from backend.src.errors.exceptions import NotFoundError
from backend.src.platform.chain_explorer.routes import (
    get_blockchain_summary,
    get_blockchain_transaction_detail,
    list_blockchain_transactions,
)
from backend.src.platform.chain_explorer.service import ChainExplorerService


def _run_coro_sync(coro):
    """Step an async coroutine synchronously without Windows socketpair event loop overhead."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Coroutine yielded unexpectedly")


class _FakeScalarResult:
    def __init__(self, rows: List[Any]) -> None:
        self._rows = rows

    def scalars(self) -> "_FakeScalarResult":
        return self

    def all(self) -> List[Any]:
        return list(self._rows)


class _FakeAsyncSession:
    """Deterministic in-memory AsyncSession stub mapping SQLAlchemy model selects."""

    def __init__(self, data_by_model: dict[Any, List[Any]]) -> None:
        self._data = data_by_model

    async def execute(self, stmt) -> _FakeScalarResult:
        entity = stmt.column_descriptions[0].get("entity")
        return _FakeScalarResult(self._data.get(entity, []))


def _build_fixture_dataset():
    base_ts = datetime(2026, 12, 3, 18, 0, 0, tzinfo=timezone.utc)
    settings = get_settings()

    tx_kyc = "0x" + "1" * 64
    tx_bar = "0x" + "2" * 64
    tx_mint = "0x" + "3" * 64
    tx_buy = "0x" + "4" * 64
    tx_p2p = "0x" + "5" * 64
    tx_burn = "0x" + "6" * 64
    tx_freeze = "0x" + "7" * 64
    tx_succ = "0x" + "8" * 64

    maker = SimpleNamespace(
        id=1,
        email="maker@goldpas.pk",
        full_name="Tariq Mahmood",
        wallet_address="0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=None,
        kyc_reviewed_at=None,
        kyc_tx_hash=None,
        created_at=base_ts,
        updated_at=base_ts,
    )
    checker = SimpleNamespace(
        id=2,
        email="checker@goldpas.pk",
        full_name="Ayesha Siddiqui",
        wallet_address="0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=None,
        kyc_reviewed_at=None,
        kyc_tx_hash=None,
        created_at=base_ts,
        updated_at=base_ts,
    )
    treasury = SimpleNamespace(
        id=3,
        email="treasury@goldpas.pk",
        full_name="Bilal Qureshi",
        wallet_address="0x90F79bf6EB2c4f870365E785982E1f101E93b906",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=None,
        kyc_reviewed_at=None,
        kyc_tx_hash=None,
        created_at=base_ts,
        updated_at=base_ts,
    )
    shariah = SimpleNamespace(
        id=4,
        email="shariah@goldpas.pk",
        full_name="Mufti Usman",
        wallet_address="0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=None,
        kyc_reviewed_at=None,
        kyc_tx_hash=None,
        created_at=base_ts,
        updated_at=base_ts,
    )
    investor1 = SimpleNamespace(
        id=5,
        email="investor1@goldpas.pk",
        full_name="Zainab Raza",
        wallet_address="0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=2,
        kyc_reviewed_at=base_ts + timedelta(minutes=2),
        kyc_tx_hash=tx_kyc,
        created_at=base_ts + timedelta(minutes=1),
        updated_at=base_ts + timedelta(minutes=2),
    )
    investor2 = SimpleNamespace(
        id=6,
        email="investor2@goldpas.pk",
        full_name="Hamza Khan",
        wallet_address="0x976EA74026E726554dB657fA54763abd0C3a0aa9",
        kyc_status=KYCStatus.APPROVED.value,
        kyc_reviewed_by=2,
        kyc_reviewed_at=None,
        kyc_tx_hash=None,
        created_at=base_ts + timedelta(minutes=1),
        updated_at=base_ts + timedelta(minutes=1),
    )

    bar_verified = SimpleNamespace(
        id=10,
        serial_number="ARY-KHI-2026-0001",
        fine_weight_grams=Decimal("999.9000"),
        is_encumbered=False,
        status=GoldBarStatus.MINTED.value,
        registered_by=1,
        verified_by=2,
        tx_hash=tx_bar,
        created_at=base_ts + timedelta(minutes=3),
        verified_at=base_ts + timedelta(minutes=5),
    )
    bar_pending = SimpleNamespace(
        id=11,
        serial_number="PAMP-CH-2026-0002",
        fine_weight_grams=Decimal("499.9500"),
        is_encumbered=False,
        status=GoldBarStatus.PENDING_VERIFICATION.value,
        registered_by=1,
        verified_by=None,
        tx_hash=None,
        created_at=base_ts + timedelta(minutes=4),
        verified_at=None,
    )

    wf_verified = SimpleNamespace(
        id=100,
        entity_type=WorkflowEntityType.GOLD_BAR.value,
        entity_id=10,
        action_type="REGISTER_GOLD_BAR",
        status=WorkflowStatus.APPROVED.value,
        maker_user_id=1,
        checker_user_id=2,
        maker_notes="Registered bar",
        checker_notes="Assay PDF hash matched",
        created_at=base_ts + timedelta(minutes=3),
        decided_at=base_ts + timedelta(minutes=5),
    )
    wf_pending = SimpleNamespace(
        id=101,
        entity_type=WorkflowEntityType.GOLD_BAR.value,
        entity_id=11,
        action_type="REGISTER_GOLD_BAR",
        status=WorkflowStatus.PENDING.value,
        maker_user_id=1,
        checker_user_id=None,
        maker_notes="Pending bar",
        checker_notes=None,
        created_at=base_ts + timedelta(minutes=4),
        decided_at=None,
    )

    mint_rec = SimpleNamespace(
        id=20,
        gold_bar_id=10,
        recipient_wallet=treasury.wallet_address,
        minted_grams=Decimal("500.0000"),
        igld_amount_wei=Decimal("500000000000000000000"),
        minted_by=3,
        tx_hash=tx_mint,
        created_at=base_ts + timedelta(minutes=10),
    )

    ptx_buy = SimpleNamespace(
        id=30,
        tx_type="BUY",
        from_user_id=3,
        to_user_id=5,
        grams=Decimal("50.0000"),
        pkr_amount=Decimal("1225000.00"),
        rate_pkr_per_gram=Decimal("24500.00"),
        tx_hash=tx_buy,
        created_at=base_ts + timedelta(minutes=15),
    )
    ptx_p2p = SimpleNamespace(
        id=31,
        tx_type="P2P_TRANSFER",
        from_user_id=5,
        to_user_id=6,
        grams=Decimal("12.5000"),
        pkr_amount=Decimal("0.00"),
        rate_pkr_per_gram=Decimal("24500.00"),
        tx_hash=tx_p2p,
        created_at=base_ts + timedelta(minutes=20),
    )
    # Shares tx_burn with RedemptionRequest — must deduplicate!
    ptx_redeem = SimpleNamespace(
        id=32,
        tx_type="REDEEM",
        from_user_id=5,
        to_user_id=None,
        grams=Decimal("5.0000"),
        pkr_amount=Decimal("121887.50"),
        rate_pkr_per_gram=Decimal("24500.00"),
        tx_hash=tx_burn,
        created_at=base_ts + timedelta(minutes=25),
    )

    redemption = SimpleNamespace(
        id=40,
        voucher_number="RDM-2026-0001",
        user_id=5,
        grams_redeemed=Decimal("5.0000"),
        rate_pkr_per_gram=Decimal("24500.00"),
        gross_pkr=Decimal("122500.00"),
        fee_pkr=Decimal("612.50"),
        net_pkr_payout=Decimal("121887.50"),
        bank_code="MEEZAN",
        iban="PK36MEZN0002100101234567",
        status=RedemptionStatus.CLEARED.value,
        burn_tx_hash=tx_burn,
        clearing_reference="MEZN-CLR-778899",
        cleared_by=3,
        created_at=base_ts + timedelta(minutes=25),
        cleared_at=base_ts + timedelta(minutes=28),
    )

    succ_case = SimpleNamespace(
        id=50,
        deceased_user_id=6,
        initiated_by=4,
        total_estate_grams=Decimal("12.5000"),
        status=SuccessionStatus.EXECUTED.value,
        freeze_tx_hash=tx_freeze,
        execution_tx_hash=tx_succ,
        created_at=base_ts + timedelta(minutes=30),
        executed_at=base_ts + timedelta(minutes=35),
        heirs=[
            SimpleNamespace(
                id=1,
                heir_name="Wife",
                relationship_type="SPOUSE_WIFE",
                heir_wallet=investor1.wallet_address,
                share_bps=10000,
                allocated_grams=Decimal("12.5000"),
            )
        ],
    )

    logs = [
        SimpleNamespace(
            id=1,
            actor_user_id=1,
            actor_email=maker.email,
            action="USER_LOGIN",
            module="iam",
            entity_type="USER",
            entity_id="1",
            tx_hash=None,
            metadata_json=None,
            created_at=base_ts,
        ),
        SimpleNamespace(
            id=2,
            actor_user_id=5,
            actor_email=investor1.email,
            action="KYC_SUBMITTED",
            module="iam",
            entity_type="USER",
            entity_id="5",
            tx_hash=None,
            metadata_json={},
            created_at=base_ts + timedelta(minutes=1),
        ),
        SimpleNamespace(
            id=3,
            actor_user_id=1,
            actor_email=maker.email,
            action="GOLD_BAR_REGISTERED",
            module="gold_custody",
            entity_type="GOLD_BAR",
            entity_id="10",
            tx_hash=None,
            metadata_json={},
            created_at=base_ts + timedelta(minutes=3),
        ),
        SimpleNamespace(
            id=4,
            actor_user_id=2,
            actor_email=checker.email,
            action="WORKFLOW_APPROVED",
            module="workflow",
            entity_type="GOLD_BAR",
            entity_id="10",
            tx_hash=None,
            metadata_json={},
            created_at=base_ts + timedelta(minutes=5),
        ),
        SimpleNamespace(
            id=5,
            actor_user_id=5,
            actor_email=investor1.email,
            action="REDEMPTION_BURNED",
            module="settlement",
            entity_type="REDEMPTION",
            entity_id="40",
            tx_hash=tx_burn,
            metadata_json={"voucher": "RDM-2026-0001"},
            created_at=base_ts + timedelta(minutes=25),
        ),
        SimpleNamespace(
            id=6,
            actor_user_id=3,
            actor_email=treasury.email,
            action="REDEMPTION_PKR_CLEARED",
            module="settlement",
            entity_type="REDEMPTION",
            entity_id="40",
            tx_hash=tx_burn,
            metadata_json={"clearing_reference": "MEZN-CLR-778899"},
            created_at=base_ts + timedelta(minutes=28),
        ),
    ]

    session = _FakeAsyncSession(
        {
            User: [maker, checker, treasury, shariah, investor1, investor2],
            WorkflowTask: [wf_verified, wf_pending],
            GoldBar: [bar_verified, bar_pending],
            MintRecord: [mint_rec],
            PortfolioTransaction: [ptx_buy, ptx_p2p, ptx_redeem],
            RedemptionRequest: [redemption],
            SuccessionCase: [succ_case],
            SystemLog: logs,
        }
    )

    contract_by_tx = {
        tx_kyc: settings.KYC_COMPLIANCE_REGISTRY_ADDRESS,
        tx_bar: settings.GOLD_VAULT_REGISTRY_ADDRESS,
        tx_mint: settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS,
        tx_buy: settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS,
        tx_p2p: settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS,
        tx_burn: settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS,
        tx_freeze: settings.KYC_COMPLIANCE_REGISTRY_ADDRESS,
        tx_succ: settings.SHARIAH_SUCCESSION_EXECUTOR_ADDRESS,
    }
    ordered_hashes = [
        tx_kyc,
        tx_bar,
        tx_mint,
        tx_buy,
        tx_p2p,
        tx_burn,
        tx_freeze,
        tx_succ,
    ]
    return session, ordered_hashes, contract_by_tx, base_ts


def _make_mock_w3(ordered_hashes, contract_by_tx, base_ts, *, reverted_hashes=None):
    reverted = set(reverted_hashes or [])
    relayer = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"

    receipts = {}
    txs = {}
    blocks = {}
    for idx, h in enumerate(ordered_hashes, start=5):
        blk_hash = bytes.fromhex(f"{idx:064x}")
        topic0 = bytes.fromhex("ddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef")
        receipts[h] = {
            "status": 0 if h in reverted else 1,
            "blockNumber": idx,
            "blockHash": blk_hash,
            "from": relayer,
            "to": contract_by_tx[h],
            "gasUsed": 65_000 + idx * 100,
            "transactionIndex": 0,
            "effectiveGasPrice": 0,
            "logs": [
                {
                    "logIndex": 0,
                    "address": contract_by_tx[h],
                    "topics": [topic0],
                }
            ],
        }
        txs[h] = {
            "from": relayer,
            "to": contract_by_tx[h],
            "nonce": idx - 1,
            "input": bytes.fromhex("a9059cbb" + "00" * 64),
        }
        blocks[idx] = {
            "number": idx,
            "timestamp": int((base_ts + timedelta(minutes=idx * 3)).timestamp()),
        }

    eth = MagicMock()
    eth.chain_id = 31337
    eth.block_number = 20

    def _get_receipt(tx_hash):
        key = tx_hash.lower()
        if key not in receipts:
            raise ValueError(f"Receipt {tx_hash} not found")
        return receipts[key]

    def _get_tx(tx_hash):
        key = tx_hash.lower()
        if key not in txs:
            raise ValueError(f"Tx {tx_hash} not found")
        return txs[key]

    eth.get_transaction_receipt.side_effect = _get_receipt
    eth.get_transaction.side_effect = _get_tx
    eth.get_block.side_effect = lambda num: blocks[num]

    w3 = MagicMock()
    w3.eth = eth
    return w3


def test_blockchain_routes_mounted_in_openapi():
    app = create_app()
    paths = set(app.openapi()["paths"].keys())
    assert "/api/blockchain/summary" in paths
    assert "/api/blockchain/transactions" in paths
    assert "/api/blockchain/transactions/{tx_hash}" in paths


def _fake_web3_client(mock_w3, *, connected: bool = True):
    return SimpleNamespace(
        is_connected=lambda: connected,
        w3=mock_w3,
        relayer=SimpleNamespace(address="0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"),
    )


def test_summary_math_cumulative_series_and_volume_with_live_receipts():
    session, ordered_hashes, contract_by_tx, base_ts = _build_fixture_dataset()
    mock_w3 = _make_mock_w3(ordered_hashes, contract_by_tx, base_ts)

    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=True),
    ):
        summary = _run_coro_sync(
            get_blockchain_summary(_=SimpleNamespace(id=1), session=session)  # type: ignore[arg-type]
        )

    assert summary.chain_connected is True
    assert summary.chain_id == 31337
    assert summary.latest_block == 20
    assert summary.total_blockchain_transactions == 8
    assert summary.onchain_confirmed_count == 8
    # Off-chain events: KYC_SUBMITTED + GOLD_BAR_REGISTERED + WORKFLOW_APPROVED + REDEMPTION_PKR_CLEARED + pending bar workflow (USER_LOGIN excluded!)
    assert summary.offchain_lifecycle_events == 5
    assert (
        summary.onchain_confirmed_count + summary.offchain_lifecycle_events
        == summary.total_cumulative_transactions
    )
    assert summary.total_cumulative_transactions == 13

    # Volume verification:
    # Minted = 500.0000g
    # Transferred = 50.0000g (BUY) + 12.5000g (P2P) + 12.5000g (SUCCESSION_EXECUTED) = 75.0000g
    # Burned = 5.0000g
    # Total IGLD volume = 580.0000g
    assert summary.volume.minted_igld_grams == "500.0000"
    assert summary.volume.transferred_igld_grams == "75.0000"
    assert summary.volume.burned_igld_grams == "5.0000"
    assert summary.volume.total_igld_volume_grams == "580.0000"
    assert summary.volume.verified_vault_gold_grams == "999.9000"
    # Settled PKR = 1,225,000.00 (BUY) + 121,887.50 (REDEMPTION net payout) = 1,346,887.50
    assert summary.volume.settled_pkr_volume == "1346887.50"

    # Cumulative series monotonicity & endpoint invariants
    assert len(summary.cumulative_series) == summary.total_blockchain_transactions
    prev_count = 0
    prev_vol = Decimal("0")
    for pt in summary.cumulative_series:
        assert pt.cumulative_tx_count == prev_count + 1
        cur_vol = Decimal(pt.cumulative_volume_grams)
        assert cur_vol >= prev_vol
        assert Decimal(pt.delta_grams) >= Decimal("0")
        prev_count = pt.cumulative_tx_count
        prev_vol = cur_vol

    assert summary.cumulative_series[-1].cumulative_tx_count == 8
    assert (
        summary.cumulative_series[-1].cumulative_volume_grams
        == summary.volume.total_igld_volume_grams
    )
    assert sum(m.count for m in summary.module_breakdown) == 8


def test_transactions_filtering_deduplication_and_five_stage_lifecycle():
    session, ordered_hashes, contract_by_tx, base_ts = _build_fixture_dataset()
    mock_w3 = _make_mock_w3(ordered_hashes, contract_by_tx, base_ts)

    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=True),
    ):
        txs = _run_coro_sync(
            list_blockchain_transactions(
                module=None,
                search=None,
                limit=100,
                _=SimpleNamespace(id=1),  # type: ignore[arg-type]
                session=session,  # type: ignore[arg-type]
            )
        )
        custody_txs = _run_coro_sync(
            ChainExplorerService.list_transactions(session, module="gold_custody")  # type: ignore[arg-type]
        )
        searched = _run_coro_sync(
            ChainExplorerService.list_transactions(session, search="GoldVaultRegistry")  # type: ignore[arg-type]
        )

    assert len(txs) == 8
    # Newest-first ordering
    assert txs[0].action == "SUCCESSION_EXECUTED"
    assert txs[-1].action == "KYC_APPROVED"

    # Every transaction has exact 5-stage causal lifecycle & confirmed receipt
    expected_stages = [
        "INITIATED",
        "COMPLIANCE_CHECK",
        "RELAYER_SIGNED",
        "MINED_ONCHAIN",
        "FINALIZED",
    ]
    for tx in txs:
        assert [s.stage for s in tx.lifecycle] == expected_stages
        assert all(s.status == "COMPLETED" for s in tx.lifecycle)
        assert tx.onchain.verified_onchain is True
        assert tx.onchain.status == "CONFIRMED"
        assert tx.onchain.block_number is not None
        assert tx.onchain.block_hash is not None and tx.onchain.block_hash.startswith("0x")
        assert tx.onchain.confirmations >= 1
        assert tx.onchain.log_count == 1

    # Maker-Checker correlation on GOLD_BAR_VERIFIED
    assert len(custody_txs) == 1
    bar_tx = custody_txs[0]
    assert bar_tx.lifecycle[0].actor == "maker@goldpas.pk"
    assert bar_tx.lifecycle[1].actor == "checker@goldpas.pk"
    assert "Assay PDF hash matched" in bar_tx.lifecycle[1].detail
    assert len(searched) == 1 and searched[0].tx_hash == bar_tx.tx_hash


def test_transaction_detail_raw_receipt_offline_and_revert_states():
    session, ordered_hashes, contract_by_tx, base_ts = _build_fixture_dataset()
    tx_burn = ordered_hashes[5]
    mock_w3 = _make_mock_w3(
        ordered_hashes, contract_by_tx, base_ts, reverted_hashes={tx_burn}
    )

    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=True),
    ):
        # Uppercase lookup exercises normalization
        mint_detail = _run_coro_sync(
            get_blockchain_transaction_detail(
                tx_hash=ordered_hashes[2].upper(),
                _=SimpleNamespace(id=1),  # type: ignore[arg-type]
                session=session,  # type: ignore[arg-type]
            )
        )
        reverted_detail = _run_coro_sync(
            ChainExplorerService.get_transaction_detail(session, tx_hash=tx_burn)  # type: ignore[arg-type]
        )
        with pytest.raises(NotFoundError):
            _run_coro_sync(
                ChainExplorerService.get_transaction_detail(
                    session, tx_hash="0x" + "f" * 64  # type: ignore[arg-type]
                )
            )

    assert mint_detail.onchain.contract_name == "InstitutionalGoldToken"
    assert mint_detail.raw_receipt.transaction_index == 0
    assert mint_detail.raw_receipt.input_preview is not None
    assert mint_detail.raw_receipt.input_preview.startswith("0xa9059cbb")
    assert mint_detail.raw_receipt.input_preview.endswith("...")
    assert len(mint_detail.raw_receipt.logs) == 1
    assert mint_detail.raw_receipt.logs[0].topics[0].startswith("0xddf252ad")

    assert reverted_detail.onchain.verified_onchain is False
    assert reverted_detail.onchain.status == "REVERTED"
    assert reverted_detail.lifecycle[3].status == "FAILED"
    assert reverted_detail.lifecycle[4].status == "FAILED"

    # Offline RPC mode
    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=False),
    ):
        offline_summary = _run_coro_sync(ChainExplorerService.get_summary(session))  # type: ignore[arg-type]
        offline_detail = _run_coro_sync(
            ChainExplorerService.get_transaction_detail(session, tx_hash=ordered_hashes[0])  # type: ignore[arg-type]
        )

    assert offline_summary.chain_connected is False
    assert offline_summary.onchain_confirmed_count == 0
    assert offline_detail.onchain.status == "UNVERIFIED_OFFLINE"
    assert offline_detail.lifecycle[2].status == "COMPLETED"
    assert offline_detail.lifecycle[3].status == "PENDING"
    assert offline_detail.lifecycle[4].status == "PENDING"


def test_direct_onchain_tx_lookup_for_unindexed_contract_tx():
    """Inspecting a valid on-chain tx_hash not in DB synthesizes CONTRACT_DEPLOYED detail."""
    session = _FakeAsyncSession({})
    deploy_hash = "0x" + "a" * 64
    settings = get_settings()
    base_ts = datetime(2026, 12, 3, 18, 0, 0, tzinfo=timezone.utc)
    mock_w3 = _make_mock_w3(
        [deploy_hash],
        {deploy_hash: settings.GOLD_VAULT_REGISTRY_ADDRESS},
        base_ts,
    )

    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=True),
    ):
        detail = _run_coro_sync(
            ChainExplorerService.get_transaction_detail(session, tx_hash=deploy_hash)  # type: ignore[arg-type]
        )

    assert detail.tx_hash == deploy_hash
    assert detail.onchain.verified_onchain is True
    assert detail.onchain.contract_name == "GoldVaultRegistry"
    assert detail.action == "CONTRACT_DEPLOYED"
    assert len(detail.lifecycle) == 5
    assert all(s.status == "COMPLETED" for s in detail.lifecycle)


def test_five_stage_lifecycle_timestamps_strictly_non_decreasing_under_skew():
    """Verify parsed datetime timestamps never go backwards across all 5 stages under clock skew or sub-second sync offsets."""
    session, ordered_hashes, contract_by_tx, base_ts = _build_fixture_dataset()
    mock_w3 = _make_mock_w3(ordered_hashes, contract_by_tx, base_ts)

    # Case A: Live RPC block_timestamp is +15s ahead of DB created_at (e.g., Postgres now() vs Hardhat block ts)
    # AND Case B: DB created_at / compliance_at has sub-second .013s ahead of integer block_timestamp
    skewed_blocks = {}
    for idx, h in enumerate(ordered_hashes, start=5):
        if idx % 2 == 0:
            # Block timestamp 15 seconds AFTER DB record start
            skewed_blocks[idx] = {
                "number": idx,
                "timestamp": int((base_ts + timedelta(minutes=60 + idx)).timestamp()),
            }
        else:
            # Block timestamp BEFORE sub-second DB record timestamp
            skewed_blocks[idx] = {
                "number": idx,
                "timestamp": int((base_ts - timedelta(seconds=5)).timestamp()),
            }
    mock_w3.eth.get_block.side_effect = lambda num: skewed_blocks[num]

    with patch(
        "backend.src.platform.chain_explorer.service.web3_client",
        _fake_web3_client(mock_w3, connected=True),
    ):
        txs = _run_coro_sync(ChainExplorerService.list_transactions(session, limit=100))  # type: ignore[arg-type]

    assert len(txs) == 8
    for tx in txs:
        parsed_dts = [
            datetime.fromisoformat(stage.timestamp)
            for stage in tx.lifecycle
            if stage.timestamp is not None
        ]
        assert len(parsed_dts) == 5
        for prev_dt, next_dt in zip(parsed_dts, parsed_dts[1:]):
            assert next_dt >= prev_dt, (
                f"Non-monotonic lifecycle timestamps on {tx.tx_hash} ({tx.action}): "
                f"{[s.timestamp for s in tx.lifecycle]}"
            )


