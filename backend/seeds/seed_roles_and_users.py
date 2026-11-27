"""Seed the 5 RBAC roles and 6 demo accounts (password: password123)."""

import asyncio

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import AsyncSessionLocal
from backend.db.models import PortfolioHolding, Role, User
from backend.src.constants.enums import KYCStatus, RoleName

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ROLE_DEFINITIONS = [
    (RoleName.VAULT_MAKER.value, "Registers physical gold bars and uploads assay PDFs"),
    (RoleName.COMPLIANCE_CHECKER.value, "Verifies gold bars and approves investor KYC"),
    (RoleName.TREASURY_ADMIN.value, "Mints IGLD tokens, sets PKR/g rate, clears payouts"),
    (RoleName.SHARIAH_OFFICER.value, "Executes Islamic Faraid inheritance freezes and splits"),
    (RoleName.INVESTOR.value, "Buys, transfers, and redeems fractional IGLD tokens"),
]

DEMO_USERS = [
    {
        "email": "maker@goldpas.pk",
        "full_name": "Tariq Mahmood (Vault Maker)",
        "role": RoleName.VAULT_MAKER.value,
        "wallet_address": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        "kyc_status": KYCStatus.APPROVED.value,
    },
    {
        "email": "checker@goldpas.pk",
        "full_name": "Ayesha Siddiqui (Compliance Checker)",
        "role": RoleName.COMPLIANCE_CHECKER.value,
        "wallet_address": "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
        "kyc_status": KYCStatus.APPROVED.value,
    },
    {
        "email": "treasury@goldpas.pk",
        "full_name": "Bilal Qureshi (Treasury Admin)",
        "role": RoleName.TREASURY_ADMIN.value,
        "wallet_address": "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
        "kyc_status": KYCStatus.APPROVED.value,
    },
    {
        "email": "shariah@goldpas.pk",
        "full_name": "Mufti Usman Farooq (Shariah Officer)",
        "role": RoleName.SHARIAH_OFFICER.value,
        "wallet_address": "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
        "kyc_status": KYCStatus.APPROVED.value,
    },
    {
        "email": "investor1@goldpas.pk",
        "full_name": "Zainab Raza (Investor 1)",
        "role": RoleName.INVESTOR.value,
        "wallet_address": "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
        "cnic": "42101-1234567-2",
        "iban": "PK36MEZN0002100101234567",
        "kyc_status": KYCStatus.APPROVED.value,
    },
    {
        "email": "investor2@goldpas.pk",
        "full_name": "Hamza Khan (Investor 2)",
        "role": RoleName.INVESTOR.value,
        "wallet_address": "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
        "cnic": "35202-7654321-1",
        "iban": "PK12HABB0009876543210123",
        "kyc_status": KYCStatus.APPROVED.value,
    },
]


async def seed_roles_and_users(session: AsyncSession) -> None:
    role_map: dict[str, Role] = {}
    for name, desc in ROLE_DEFINITIONS:
        res = await session.execute(select(Role).where(Role.name == name))
        role = res.scalar_one_or_none()
        if role is None:
            role = Role(name=name, description=desc)
            session.add(role)
            await session.flush()
        role_map[name] = role

    default_hash = pwd_context.hash("password123")

    for u_data in DEMO_USERS:
        res = await session.execute(select(User).where(User.email == u_data["email"]))
        user = res.scalar_one_or_none()
        if user is None:
            user = User(
                email=u_data["email"],
                full_name=u_data["full_name"],
                password_hash=default_hash,
                role_id=role_map[u_data["role"]].id,
                wallet_address=u_data.get("wallet_address"),
                cnic=u_data.get("cnic"),
                iban=u_data.get("iban"),
                kyc_status=u_data["kyc_status"],
            )
            session.add(user)
            await session.flush()

            if u_data["role"] == RoleName.INVESTOR.value:
                session.add(PortfolioHolding(user_id=user.id))

    await session.commit()


async def main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_roles_and_users(session)


if __name__ == "__main__":
    asyncio.run(main())
