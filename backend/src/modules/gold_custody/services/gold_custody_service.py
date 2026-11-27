"""Service for physical gold bar registration & Checker verification."""

import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Sequence

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import GoldBar, User
from backend.src.constants.enums import GoldBarStatus, WorkflowEntityType
from backend.src.errors.exceptions import ConflictError, NotFoundError
from backend.src.middlewares.upload import save_upload_with_sha256
from backend.src.modules.gold_custody.checks.assay_document_check import (
    validate_assay_document_hash,
)
from backend.src.modules.gold_custody.checks.encumbrance_check import (
    validate_unencumbered,
)
from backend.src.modules.gold_custody.checks.purity_weight_check import (
    compute_and_validate_fine_weight,
)
from backend.src.modules.gold_custody.contracts.vault_registry_contract import (
    GoldVaultRegistryContract,
)
from backend.src.modules.gold_custody.dao.gold_custody_dao import GoldCustodyDAO
from backend.src.modules.gold_custody.schemas.gold_custody_schemas import (
    GoldBarDecisionIn,
)
from backend.src.modules.workflow.services.workflow_service import WorkflowService
from backend.src.platform.system_logs.service import SystemLogService
from backend.src.realtime.sse import event_bus


class GoldCustodyService:
    @staticmethod
    async def register_bar(
        session: AsyncSession,
        *,
        maker: User,
        serial_number: str,
        vault_id: int,
        refiner_id: int,
        purity_id: int,
        gross_weight_grams: Decimal,
        declared_fine_weight_grams: Optional[Decimal] = None,
        is_encumbered: bool = False,
        assay_file: Optional[UploadFile] = None,
    ) -> GoldBar:
        serial = serial_number.strip().upper()
        if await GoldCustodyDAO.get_bar_by_serial(session, serial) is not None:
            raise ConflictError(f"Gold bar serial '{serial}' already exists")

        vault = await GoldCustodyDAO.get_vault(session, vault_id)
        if vault is None:
            raise NotFoundError(f"Vault {vault_id} not found")
        refiner = await GoldCustodyDAO.get_refiner(session, refiner_id)
        if refiner is None:
            raise NotFoundError(f"Refiner {refiner_id} not found")
        purity = await GoldCustodyDAO.get_purity(session, purity_id)
        if purity is None:
            raise NotFoundError(f"Purity {purity_id} not found")

        validate_unencumbered(is_encumbered=is_encumbered, serial_number=serial)
        fine_grams = compute_and_validate_fine_weight(
            gross_weight_grams=gross_weight_grams,
            fineness_bps=purity.fineness_bps,
            declared_fine_weight_grams=declared_fine_weight_grams,
        )

        assay_path: Optional[str] = None
        if assay_file is not None:
            assay_path, assay_hash = await save_upload_with_sha256(
                assay_file, "assays", allowed_extensions=(".pdf",)
            )
        else:
            assay_hash = hashlib.sha256(
                f"{serial}:{gross_weight_grams}:{fine_grams}".encode("utf-8")
            ).hexdigest()

        assay_hash = validate_assay_document_hash(assay_hash)

        bar = GoldBar(
            serial_number=serial,
            vault_id=vault.id,
            refiner_id=refiner.id,
            purity_id=purity.id,
            gross_weight_grams=gross_weight_grams,
            fine_weight_grams=fine_grams,
            assay_doc_path=assay_path,
            assay_doc_hash=assay_hash,
            is_encumbered=is_encumbered,
            status=GoldBarStatus.PENDING_VERIFICATION.value,
            registered_by=maker.id,
        )
        await GoldCustodyDAO.create_bar(session, bar)

        await WorkflowService.open_task(
            session,
            maker=maker,
            entity_type=WorkflowEntityType.GOLD_BAR.value,
            entity_id=bar.id,
            action_type="REGISTER_GOLD_BAR",
            maker_notes=f"Registered gold bar {serial} ({fine_grams}g fine)",
            payload_json={"serial_number": serial, "fine_weight_grams": str(fine_grams)},
        )
        await SystemLogService.record(
            session,
            actor=maker,
            action="GOLD_BAR_REGISTERED",
            module="gold_custody",
            entity_type="GOLD_BAR",
            entity_id=bar.id,
            metadata={"serial_number": serial, "fine_grams": str(fine_grams)},
        )
        await event_bus.publish(
            "gold_bar.registered",
            {"bar_id": bar.id, "serial_number": serial, "fine_grams": str(fine_grams)},
        )
        return bar

    @staticmethod
    async def verify_bar(
        session: AsyncSession,
        *,
        bar_id: int,
        checker: User,
        payload: GoldBarDecisionIn,
    ) -> GoldBar:
        bar = await GoldCustodyDAO.get_bar_by_id(session, bar_id)
        if bar is None:
            raise NotFoundError(f"Gold bar {bar_id} not found")

        validate_unencumbered(is_encumbered=bar.is_encumbered, serial_number=bar.serial_number)
        validate_assay_document_hash(bar.assay_doc_hash)

        await WorkflowService.decide_entity_task(
            session,
            entity_type=WorkflowEntityType.GOLD_BAR.value,
            entity_id=bar.id,
            checker=checker,
            approved=payload.approved,
            notes=payload.notes,
        )

        if payload.approved:
            onchain_id, tx_hash = GoldVaultRegistryContract.register_verified_bar(
                serial_number=bar.serial_number,
                fine_weight_grams=Decimal(str(bar.fine_weight_grams)),
                assay_doc_hash=bar.assay_doc_hash,
            )
            bar.status = GoldBarStatus.VERIFIED.value
            bar.onchain_bar_id = onchain_id
            bar.tx_hash = tx_hash
        else:
            bar.status = GoldBarStatus.REJECTED.value

        bar.verified_by = checker.id
        bar.verified_at = datetime.now(timezone.utc)
        await session.flush()

        await SystemLogService.record(
            session,
            actor=checker,
            action="GOLD_BAR_VERIFIED" if payload.approved else "GOLD_BAR_REJECTED",
            module="gold_custody",
            entity_type="GOLD_BAR",
            entity_id=bar.id,
            tx_hash=bar.tx_hash,
            metadata={"serial_number": bar.serial_number, "notes": payload.notes},
        )
        await event_bus.publish(
            "gold_bar.verified",
            {
                "bar_id": bar.id,
                "serial_number": bar.serial_number,
                "status": bar.status,
                "tx_hash": bar.tx_hash,
            },
        )
        return bar

    @staticmethod
    async def list_bars(
        session: AsyncSession, *, status: Optional[str] = None
    ) -> Sequence[GoldBar]:
        return await GoldCustodyDAO.list_bars(session, status=status)
