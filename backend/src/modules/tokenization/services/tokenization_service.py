"""Service for 1:1 IGLD token minting against verified gold bars."""

from decimal import ROUND_DOWN, Decimal
from typing import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import MintRecord, User
from backend.src.constants.enums import GoldBarStatus
from backend.src.errors.exceptions import NotFoundError, ValidationError
from backend.src.modules.gold_custody.dao.gold_custody_dao import GoldCustodyDAO
from backend.src.modules.portfolio.dao.portfolio_dao import PortfolioDAO
from backend.src.modules.tokenization.contracts.igld_token_contract import (
    InstitutionalGoldTokenContract,
)
from backend.src.modules.tokenization.dao.tokenization_dao import TokenizationDAO
from backend.src.modules.tokenization.rules.supply_parity import enforce_supply_parity
from backend.src.modules.tokenization.schemas.tokenization_schemas import MintRequestIn
from backend.src.platform.system_logs.service import SystemLogService
from backend.src.realtime.sse import event_bus


class TokenizationService:
    @staticmethod
    async def mint_against_bar(
        session: AsyncSession, *, treasury_admin: User, payload: MintRequestIn
    ) -> MintRecord:
        bar = await TokenizationDAO.get_bar(session, payload.gold_bar_id, lock=True)
        if bar is None:
            raise NotFoundError(f"Gold bar {payload.gold_bar_id} not found")
        if bar.status not in {GoldBarStatus.VERIFIED.value, GoldBarStatus.MINTED.value}:
            raise ValidationError(
                f"Gold bar '{bar.serial_number}' must be VERIFIED before minting "
                f"(current status: {bar.status})"
            )
        if bar.is_encumbered:
            raise ValidationError(f"Gold bar '{bar.serial_number}' is encumbered")

        already_minted = await TokenizationDAO.get_bar_minted_grams(session, bar.id)
        # The chain registers the bar in whole milligrams, so never mint past that cap.
        fine_weight = Decimal(str(bar.fine_weight_grams)).quantize(Decimal("0.001"), rounding=ROUND_DOWN)
        grams_to_mint = (
            payload.grams
            if payload.grams is not None
            else (fine_weight - already_minted)
        )

        total_verified = await GoldCustodyDAO.total_verified_fine_grams(session)
        total_minted = await TokenizationDAO.total_minted_grams(session)
        total_burned = await TokenizationDAO.total_burned_grams(session)
        circulating = max(Decimal("0"), total_minted - total_burned)

        enforce_supply_parity(
            requested_mint_grams=grams_to_mint,
            bar_fine_weight_grams=fine_weight,
            bar_already_minted_grams=already_minted,
            total_verified_vault_grams=total_verified,
            total_circulating_igld_grams=circulating,
        )

        recipient = payload.recipient_wallet or treasury_admin.wallet_address
        if not recipient:
            raise ValidationError("Recipient wallet address is required for minting")
        target = await PortfolioDAO.get_user_by_wallet(session, recipient)
        if target is not None and (target.is_frozen or (
            target.id != treasury_admin.id and target.kyc_status != "APPROVED"
        )):
            raise ValidationError("Cannot mint to a frozen or unverified account")

        bar_id_hex = bar.onchain_bar_id or bar.serial_number
        amount_wei, tx_hash = InstitutionalGoldTokenContract.mint_against_bar(
            bar_id_hex=bar_id_hex,
            recipient_wallet=recipient,
            grams=grams_to_mint,
        )

        record = MintRecord(
            gold_bar_id=bar.id,
            recipient_wallet=recipient,
            minted_grams=grams_to_mint,
            igld_amount_wei=Decimal(amount_wei),
            minted_by=treasury_admin.id,
            tx_hash=tx_hash,
        )
        await TokenizationDAO.create_mint_record(session, record)

        recipient_user = await PortfolioDAO.get_user_by_wallet(session, recipient)
        if recipient_user is not None:
            recipient_holding = await PortfolioDAO.get_or_create_holding(
                session, recipient_user.id, lock=True
            )
            recipient_holding.igld_balance_grams = (
                Decimal(str(recipient_holding.igld_balance_grams)) + grams_to_mint
            )

        if already_minted + grams_to_mint >= fine_weight:
            bar.status = GoldBarStatus.MINTED.value
        await session.flush()

        await SystemLogService.record(
            session,
            actor=treasury_admin,
            action="IGLD_MINTED",
            module="tokenization",
            entity_type="GOLD_BAR",
            entity_id=bar.id,
            tx_hash=tx_hash,
            metadata={
                "serial_number": bar.serial_number,
                "minted_grams": str(grams_to_mint),
                "recipient_wallet": recipient,
            },
        )
        await event_bus.publish(
            "tokenization.minted",
            {
                "bar_id": bar.id,
                "serial_number": bar.serial_number,
                "minted_grams": str(grams_to_mint),
                "tx_hash": tx_hash,
            },
        )
        return record

    @staticmethod
    async def list_mints(session: AsyncSession, limit: int = 50) -> Sequence[MintRecord]:
        return await TokenizationDAO.list_mints(session, limit=limit)
