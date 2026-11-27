"""Unit & RBAC integration tests for Maker-Checker separation of duties."""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.app import create_app
from backend.src.constants.enums import GoldBarStatus, KYCStatus, RoleName, WorkflowStatus
from backend.src.errors.exceptions import (
    AuthorizationError,
    SelfApprovalForbiddenError,
    ValidationError,
)
from backend.src.middlewares.auth import create_access_token, decode_access_token
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.gold_custody.controllers.gold_custody_controller import (
    GoldCustodyController,
)
from backend.src.modules.gold_custody.schemas.gold_custody_schemas import (
    GoldBarDecisionIn,
)
from backend.src.modules.workflow.rules.maker_checker_rule import (
    validate_maker_checker_decision,
)


def test_maker_cannot_approve_own_workflow_task():
    with pytest.raises(SelfApprovalForbiddenError, match="creator cannot approve"):
        validate_maker_checker_decision(
            maker_user_id=1,
            checker_user_id=1,
            current_status=WorkflowStatus.PENDING.value,
        )


def test_cannot_decide_non_pending_task():
    with pytest.raises(ValidationError, match="terminal state"):
        validate_maker_checker_decision(
            maker_user_id=1,
            checker_user_id=2,
            current_status=WorkflowStatus.APPROVED.value,
        )


def test_different_checker_can_approve_pending_task():
    validate_maker_checker_decision(
        maker_user_id=1,
        checker_user_id=2,
        current_status=WorkflowStatus.PENDING.value,
    )


def _make_user(user_id: int, email: str, role_name: RoleName) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        email=email,
        full_name=email,
        role=SimpleNamespace(id=user_id, name=role_name.value, description=""),
        wallet_address="0x" + f"{user_id}" * 40,
        cnic=None,
        iban=None,
        kyc_status=KYCStatus.APPROVED.value,
        kyc_tx_hash=None,
        is_frozen=False,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


def _run_coro_sync(coro):
    """Step an async coroutine without creating a Windows asyncio socketpair loop."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Coroutine yielded unexpectedly")


def test_app_mounts_all_platform_and_module_routes():
    app = create_app()
    paths = set(app.openapi()["paths"].keys())
    expected = {
        "/health",
        "/api/iam/login",
        "/api/lookups/master",
        "/api/logs",
        "/api/events/stream",
        "/api/workflow/tasks",
        "/api/custody/bars",
        "/api/custody/bars/{bar_id}/verify",
        "/api/tokenization/mint",
        "/api/portfolio/buy",
        "/api/settlement/redeem",
        "/api/succession/freeze",
        "/api/dashboard/kpis",
    }
    assert expected.issubset(paths)


def test_maker_checker_rbac_and_jwt_flow():
    maker_user = _make_user(1, "maker@goldpas.pk", RoleName.VAULT_MAKER)
    checker_user = _make_user(2, "checker@goldpas.pk", RoleName.COMPLIANCE_CHECKER)

    # 1. JWT round-trip
    maker_token = create_access_token(
        subject=maker_user.email, role=RoleName.VAULT_MAKER.value, user_id=1
    )
    claims = decode_access_token(maker_token)
    assert claims["sub"] == "maker@goldpas.pk"
    assert claims["role"] == RoleName.VAULT_MAKER.value

    # 2. RBAC guards: Maker cannot invoke Checker guard; Checker cannot invoke Maker guard
    maker_guard = require_roles(RoleName.VAULT_MAKER)
    checker_guard = require_roles(RoleName.COMPLIANCE_CHECKER)

    async def _run():
        assert await maker_guard(maker_user) is maker_user
        with pytest.raises(AuthorizationError):
            await checker_guard(maker_user)

        assert await checker_guard(checker_user) is checker_user
        with pytest.raises(AuthorizationError):
            await maker_guard(checker_user)

        fake_bar = SimpleNamespace(
            id=101,
            serial_number="ARY-TEST-9001",
            status=GoldBarStatus.PENDING_VERIFICATION.value,
            fine_weight_grams=Decimal("999.9000"),
        )
        verified_bar = SimpleNamespace(
            id=101,
            serial_number="ARY-TEST-9001",
            status=GoldBarStatus.VERIFIED.value,
            tx_hash="0x" + "b" * 64,
        )

        with (
            patch(
                "backend.src.modules.gold_custody.controllers.gold_custody_controller.GoldCustodyService.register_bar",
                new=AsyncMock(return_value=fake_bar),
            ),
            patch(
                "backend.src.modules.gold_custody.controllers.gold_custody_controller.GoldCustodyService.verify_bar",
                new=AsyncMock(return_value=verified_bar),
            ),
        ):
            reg = await GoldCustodyController.register_bar(
                None,  # type: ignore[arg-type]
                maker=maker_user,  # type: ignore[arg-type]
                serial_number="ARY-TEST-9001",
                vault_id=1,
                refiner_id=1,
                purity_id=1,
                gross_weight_grams=Decimal("1000.0000"),
                declared_fine_weight_grams=None,
                is_encumbered=False,
                assay_file=None,
            )
            assert reg.status == GoldBarStatus.PENDING_VERIFICATION.value

            ver = await GoldCustodyController.verify_bar(
                None,  # type: ignore[arg-type]
                bar_id=101,
                checker=checker_user,  # type: ignore[arg-type]
                payload=GoldBarDecisionIn(approved=True, notes="Assay verified"),
            )
            assert ver.status == GoldBarStatus.VERIFIED.value
            assert ver.tx_hash.startswith("0x")

    _run_coro_sync(_run())
