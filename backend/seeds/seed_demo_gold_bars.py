"""Seed demo physical gold bars for immediate testing and wallboard display."""

import asyncio
import hashlib
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import AsyncSessionLocal
from backend.db.models import GoldBar, PurityMaster, Refiner, User, Vault, WorkflowTask
from backend.src.constants.enums import GoldBarStatus, WorkflowEntityType, WorkflowStatus


async def seed_demo_gold_bars(session: AsyncSession) -> None:
    maker = (await session.execute(select(User).where(User.email == "maker@goldpas.pk"))).scalar_one_or_none()
    checker = (await session.execute(select(User).where(User.email == "checker@goldpas.pk"))).scalar_one_or_none()
    vault = (await session.execute(select(Vault).where(Vault.code == "KHI-VAULT-01"))).scalar_one_or_none()
    refiner_ary = (await session.execute(select(Refiner).where(Refiner.code == "ARY"))).scalar_one_or_none()
    refiner_pamp = (await session.execute(select(Refiner).where(Refiner.code == "PAMP"))).scalar_one_or_none()
    purity_9999 = (await session.execute(select(PurityMaster).where(PurityMaster.code == "999.9"))).scalar_one_or_none()

    if not all([maker, checker, vault, refiner_ary, refiner_pamp, purity_9999]):
        raise RuntimeError("Run seed_roles_and_users and seed_lookup_master before seed_demo_gold_bars")

    bars = [
        {
            "serial_number": "ARY-KHI-2026-0001",
            "refiner_id": refiner_ary.id,
            "gross": Decimal("1000.0000"),
            "fine": Decimal("999.9000"),
            "status": GoldBarStatus.VERIFIED.value,
            "verified_by": checker.id,
            "tx_hash": "0x" + hashlib.sha256(b"ARY-KHI-2026-0001").hexdigest(),
        },
        {
            "serial_number": "PAMP-CH-2026-0002",
            "refiner_id": refiner_pamp.id,
            "gross": Decimal("500.0000"),
            "fine": Decimal("499.9500"),
            "status": GoldBarStatus.PENDING_VERIFICATION.value,
            "verified_by": None,
            "tx_hash": None,
        },
    ]

    for b in bars:
        exists = (await session.execute(select(GoldBar).where(GoldBar.serial_number == b["serial_number"]))).scalar_one_or_none()
        if exists is not None:
            continue

        doc_hash = hashlib.sha256(f"assay-{b['serial_number']}".encode()).hexdigest()
        bar = GoldBar(
            serial_number=b["serial_number"],
            vault_id=vault.id,
            refiner_id=b["refiner_id"],
            purity_id=purity_9999.id,
            gross_weight_grams=b["gross"],
            fine_weight_grams=b["fine"],
            assay_doc_path=f"uploads/assays/{b['serial_number']}.pdf",
            assay_doc_hash=doc_hash,
            is_encumbered=False,
            status=b["status"],
            registered_by=maker.id,
            verified_by=b["verified_by"],
            tx_hash=b["tx_hash"],
            verified_at=datetime.now(timezone.utc) if b["verified_by"] else None,
        )
        session.add(bar)
        await session.flush()

        wf_status = (
            WorkflowStatus.APPROVED.value
            if b["status"] == GoldBarStatus.VERIFIED.value
            else WorkflowStatus.PENDING.value
        )
        session.add(
            WorkflowTask(
                entity_type=WorkflowEntityType.GOLD_BAR.value,
                entity_id=bar.id,
                action_type="REGISTER_GOLD_BAR",
                status=wf_status,
                maker_user_id=maker.id,
                checker_user_id=b["verified_by"],
                maker_notes=f"Seeded bar {b['serial_number']}",
                decided_at=datetime.now(timezone.utc) if b["verified_by"] else None,
            )
        )

    await session.commit()


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_demo_gold_bars(session)


if __name__ == "__main__":
    asyncio.run(main())
