"""Seed master lookup data: Vaults, Refiners, Purities, Pakistani Banks, and initial Gold Price."""

import asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import AsyncSessionLocal
from backend.db.models import BankMaster, GoldPriceRate, PurityMaster, Refiner, Vault

VAULTS = [
    ("KHI-VAULT-01", "Karachi Central Bullion Vault", "Karachi", "Brink's Pakistan"),
    ("LHE-VAULT-01", "Lahore Gulberg Bullion Vault", "Lahore", "G4S Secure Custody"),
    ("ISB-VAULT-01", "Islamabad Diplomatic Vault", "Islamabad", "NBP Custodial Services"),
]

REFINERS = [
    ("ARY", "ARY Bullion Refinery", "UAE / Pakistan", True),
    ("PAMP", "PAMP Suisse", "Switzerland", True),
    ("VALCAMBI", "Valcambi Suisse", "Switzerland", True),
]

PURITIES = [
    ("999.9", "24K", 9999, True),
    ("999.5", "24K", 9995, True),
    ("995.0", "24K", 9950, True),
]

BANKS = [
    ("MEEZAN", "Meezan Bank Limited", "MEZNPKKA", True),
    ("HBL", "Habib Bank Limited", "HABBPKKA", False),
    ("MCB", "MCB Islamic Bank", "MCIBPKKA", True),
    ("UBL", "United Bank Limited", "UNILPKKA", False),
]


async def seed_lookup_master(session: AsyncSession) -> None:
    for code, name, city, custodian in VAULTS:
        if not (await session.execute(select(Vault).where(Vault.code == code))).scalar_one_or_none():
            session.add(Vault(code=code, name=name, city=city, custodian=custodian))

    for code, name, country, lbma in REFINERS:
        if not (await session.execute(select(Refiner).where(Refiner.code == code))).scalar_one_or_none():
            session.add(Refiner(code=code, name=name, country=country, lbma_accredited=lbma))

    for code, karat, bps, mintable in PURITIES:
        if not (await session.execute(select(PurityMaster).where(PurityMaster.code == code))).scalar_one_or_none():
            session.add(PurityMaster(code=code, karat=karat, fineness_bps=bps, is_mintable=mintable))

    for code, name, swift, islamic in BANKS:
        if not (await session.execute(select(BankMaster).where(BankMaster.code == code))).scalar_one_or_none():
            session.add(BankMaster(code=code, name=name, swift_code=swift, is_islamic=islamic))

    rate_exists = (await session.execute(select(GoldPriceRate).limit(1))).scalar_one_or_none()
    if rate_exists is None:
        session.add(
            GoldPriceRate(
                pkr_per_gram=Decimal("24500.00"),
                source="PMEX_REFERENCE_SEED",
            )
        )

    await session.commit()


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_lookup_master(session)


if __name__ == "__main__":
    asyncio.run(main())
