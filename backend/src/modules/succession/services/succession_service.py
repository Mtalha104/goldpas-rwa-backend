"""Service for Shariah Faraid estate freeze and atomic on-chain succession split."""

import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Sequence

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import SuccessionCase, SuccessionHeir, User
from backend.src.constants.enums import SuccessionStatus
from backend.src.errors.exceptions import ConflictError, NotFoundError, ValidationError
from backend.src.middlewares.upload import save_upload_with_sha256
from backend.src.modules.portfolio.dao.portfolio_dao import PortfolioDAO
from backend.src.modules.succession.contracts.succession_executor_contract import (
    SuccessionExecutorContract,
)
from backend.src.modules.succession.dao.succession_dao import SuccessionDAO
from backend.src.modules.succession.rules.faraid_calculator import (
    HeirInput,
    calculate_faraid_shares,
)
from backend.src.modules.succession.schemas.succession_schemas import (
    ExecuteSuccessionIn,
)
from backend.src.platform.system_logs.service import SystemLogService
from backend.src.realtime.sse import event_bus


class SuccessionService:
    @staticmethod
    async def initiate_freeze(
        session: AsyncSession,
        *,
        shariah_officer: User,
        deceased_user_id: int,
        death_cert_file: Optional[UploadFile] = None,
        frc_doc_file: Optional[UploadFile] = None,
    ) -> SuccessionCase:
        deceased = await SuccessionDAO.get_user_by_id(session, deceased_user_id)
        if deceased is None:
            raise NotFoundError(f"Investor {deceased_user_id} not found")
        if not deceased.wallet_address:
            raise ValidationError("Deceased investor has no registered EVM wallet")
        if deceased.role is not None and deceased.role.name != "INVESTOR":
            raise ValidationError("Inheritance cases can only be opened for investors")
        if deceased.is_frozen or await SuccessionDAO.open_case_for(session, deceased.id):
            raise ConflictError("An inheritance case is already open for this investor")
        if death_cert_file is None or frc_doc_file is None:
            raise ValidationError("Both the NADRA death certificate and the FRC are required")

        death_path: Optional[str] = None
        frc_path: Optional[str] = None
        if death_cert_file is not None:
            death_path, death_hash = await save_upload_with_sha256(
                death_cert_file, "succession"
            )
        else:
            death_hash = hashlib.sha256(f"death:{deceased.id}".encode()).hexdigest()

        if frc_doc_file is not None:
            frc_path, frc_hash = await save_upload_with_sha256(
                frc_doc_file, "succession"
            )
        else:
            frc_hash = hashlib.sha256(f"frc:{deceased.id}".encode()).hexdigest()

        holding = await PortfolioDAO.get_or_create_holding(session, deceased.id)
        estate_grams = Decimal(str(holding.igld_balance_grams))

        freeze_tx = SuccessionExecutorContract.freeze_deceased_wallet(
            deceased.wallet_address
        )
        deceased.is_frozen = True

        case = SuccessionCase(
            deceased_user_id=deceased.id,
            initiated_by=shariah_officer.id,
            death_cert_path=death_path,
            death_cert_hash=death_hash,
            frc_doc_path=frc_path,
            frc_doc_hash=frc_hash,
            total_estate_grams=estate_grams,
            status=SuccessionStatus.FROZEN.value,
            freeze_tx_hash=freeze_tx,
        )
        await SuccessionDAO.create_case(session, case)

        await SystemLogService.record(
            session,
            actor=shariah_officer,
            action="SUCCESSION_WALLET_FROZEN",
            module="succession",
            entity_type="SUCCESSION_CASE",
            entity_id=case.id,
            tx_hash=freeze_tx,
            metadata={
                "deceased_user_id": deceased.id,
                "estate_grams": str(estate_grams),
            },
        )
        await event_bus.publish(
            "succession.frozen",
            {
                "case_id": case.id,
                "deceased_user_id": deceased.id,
                "tx_hash": freeze_tx,
            },
        )
        return await SuccessionDAO.get_case(session, case.id)  # type: ignore[return-value]

    @staticmethod
    async def execute_split(
        session: AsyncSession,
        *,
        case_id: int,
        shariah_officer: User,
        payload: ExecuteSuccessionIn,
    ) -> SuccessionCase:
        case = await SuccessionDAO.get_case(session, case_id, lock=True)
        if case is None:
            raise NotFoundError(f"Succession case {case_id} not found")
        if case.status != SuccessionStatus.FROZEN.value:
            raise ValidationError(
                f"Succession case {case_id} is in status '{case.status}' and cannot be executed"
            )

        deceased = await SuccessionDAO.get_user_by_id(session, case.deceased_user_id)
        if deceased is None or not deceased.wallet_address:
            raise NotFoundError("Deceased investor or wallet not found")

        heir_inputs = [
            HeirInput(
                heir_name=h.heir_name,
                relationship=h.relationship_type,
                heir_wallet=h.heir_wallet,
            )
            for h in payload.heirs
        ]
        # Distribute the live, locked balance — not the snapshot taken at freeze time.
        deceased_holding = await PortfolioDAO.get_or_create_holding(session, deceased.id, lock=True)
        estate_grams = Decimal(str(deceased_holding.igld_balance_grams))
        case.total_estate_grams = estate_grams
        allocations = calculate_faraid_shares(
            heirs=heir_inputs,
            total_estate_grams=estate_grams,
        )

        case_hash = hashlib.sha256(
            f"{case.id}:{case.death_cert_hash}:{case.frc_doc_hash}".encode()
        ).hexdigest()

        # Heirs excluded by others (e.g. brothers when there is a son) get 0 and are not paid on-chain.
        paid = [a for a in allocations if a.share_bps > 0]
        exec_tx = SuccessionExecutorContract.execute_succession(
            deceased_wallet=deceased.wallet_address,
            heir_wallets=[a.heir_wallet for a in paid],
            share_bps=[a.share_bps for a in paid],
            case_hash=case_hash,
        )

        # Update off-chain balances if heirs are registered platform users
        deceased_holding.igld_balance_grams = Decimal("0.0000")

        for alloc in allocations:
            await SuccessionDAO.add_heir(
                session,
                SuccessionHeir(
                    case_id=case.id,
                    heir_name=alloc.heir_name,
                    relationship_type=alloc.relationship.value,
                    heir_wallet=alloc.heir_wallet,
                    share_bps=alloc.share_bps,
                    allocated_grams=alloc.allocated_grams,
                ),
            )
            heir_user = await SuccessionDAO.get_user_by_wallet(session, alloc.heir_wallet)
            if heir_user is not None and alloc.allocated_grams > 0:
                heir_holding = await PortfolioDAO.get_or_create_holding(
                    session, heir_user.id, lock=True
                )
                heir_holding.igld_balance_grams = (
                    Decimal(str(heir_holding.igld_balance_grams)) + alloc.allocated_grams
                )

        case.status = SuccessionStatus.EXECUTED.value
        case.execution_tx_hash = exec_tx
        case.executed_at = datetime.now(timezone.utc)
        await session.flush()

        await SystemLogService.record(
            session,
            actor=shariah_officer,
            action="SUCCESSION_EXECUTED",
            module="succession",
            entity_type="SUCCESSION_CASE",
            entity_id=case.id,
            tx_hash=exec_tx,
            metadata={"heirs_count": len(allocations)},
        )
        await event_bus.publish(
            "succession.executed",
            {"case_id": case.id, "tx_hash": exec_tx, "heirs": len(allocations)},
        )
        return await SuccessionDAO.get_case(session, case.id)  # type: ignore[return-value]

    @staticmethod
    async def list_cases(session: AsyncSession) -> Sequence[SuccessionCase]:
        return await SuccessionDAO.list_cases(session)
