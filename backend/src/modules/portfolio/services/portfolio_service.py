"""Service for investor portfolio balance, fractional PKR buys, and P2P transfers."""

import hashlib
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import PortfolioTransaction, User
from backend.src.constants.enums import KYCStatus
from backend.src.errors.exceptions import ComplianceBlockedError, NotFoundError
from backend.src.modules.portfolio.dao.portfolio_dao import PortfolioDAO
from backend.src.modules.portfolio.rules.transfer_validation import (
    compute_fractional_grams_from_pkr,
    validate_p2p_transfer,
)
from backend.src.modules.portfolio.schemas.portfolio_schemas import (
    BuyFractionalGoldIn,
    P2PTransferIn,
    PortfolioSummaryOut,
    PortfolioTransactionOut,
)
from backend.src.platform.core_lookup.service import CoreLookupService
from backend.src.platform.system_logs.service import SystemLogService


class PortfolioService:
    @staticmethod
    async def get_summary(session: AsyncSession, *, user: User) -> PortfolioSummaryOut:
        holding = await PortfolioDAO.get_or_create_holding(session, user.id)
        rate = await CoreLookupService.get_current_pkr_rate(session)
        txs = await PortfolioDAO.list_user_transactions(session, user.id)
        balance = Decimal(str(holding.igld_balance_grams))
        rate_val = Decimal(str(rate.pkr_per_gram))
        return PortfolioSummaryOut(
            user_id=user.id,
            igld_balance_grams=balance,
            pkr_invested=Decimal(str(holding.pkr_invested)),
            current_rate_pkr_per_gram=rate_val,
            current_value_pkr=(balance * rate_val).quantize(Decimal("0.01")),
            transactions=[PortfolioTransactionOut.model_validate(t) for t in txs],
        )

    @staticmethod
    async def buy_fractional_gold(
        session: AsyncSession, *, investor: User, payload: BuyFractionalGoldIn
    ) -> PortfolioTransaction:
        if investor.is_frozen:
            raise ComplianceBlockedError("Investor account is frozen")
        if investor.kyc_status != KYCStatus.APPROVED.value:
            raise ComplianceBlockedError("Investor KYC must be approved before buying IGLD")

        rate = await CoreLookupService.get_current_pkr_rate(session)
        rate_val = Decimal(str(rate.pkr_per_gram))
        grams = compute_fractional_grams_from_pkr(
            pkr_amount=payload.pkr_amount, rate_pkr_per_gram=rate_val
        )

        holding = await PortfolioDAO.get_or_create_holding(session, investor.id)
        holding.igld_balance_grams = Decimal(str(holding.igld_balance_grams)) + grams
        holding.pkr_invested = Decimal(str(holding.pkr_invested)) + payload.pkr_amount

        tx_hash = "0x" + hashlib.sha256(f"buy:{investor.id}:{uuid.uuid4().hex}".encode()).hexdigest()
        tx = PortfolioTransaction(
            tx_type="BUY",
            from_user_id=None,
            to_user_id=investor.id,
            grams=grams,
            pkr_amount=payload.pkr_amount,
            rate_pkr_per_gram=rate_val,
            tx_hash=tx_hash,
        )
        await PortfolioDAO.record_transaction(session, tx)

        await SystemLogService.record(
            session,
            actor=investor,
            action="PORTFOLIO_BUY_IGLD",
            module="portfolio",
            entity_type="PORTFOLIO_TX",
            entity_id=tx.id,
            tx_hash=tx_hash,
            metadata={"grams": str(grams), "pkr_amount": str(payload.pkr_amount)},
        )
        return tx

    @staticmethod
    async def p2p_transfer(
        session: AsyncSession, *, sender: User, payload: P2PTransferIn
    ) -> PortfolioTransaction:
        receiver = await PortfolioDAO.get_user_by_email(session, payload.recipient_email)
        if receiver is None:
            raise NotFoundError(f"Recipient '{payload.recipient_email}' not found")

        sender_holding = await PortfolioDAO.get_or_create_holding(session, sender.id)
        receiver_holding = await PortfolioDAO.get_or_create_holding(session, receiver.id)

        sender_balance = Decimal(str(sender_holding.igld_balance_grams))
        validate_p2p_transfer(
            sender_id=sender.id,
            sender_kyc_status=sender.kyc_status,
            sender_frozen=sender.is_frozen,
            sender_balance_grams=sender_balance,
            receiver_id=receiver.id,
            receiver_kyc_status=receiver.kyc_status,
            receiver_frozen=receiver.is_frozen,
            transfer_grams=payload.grams,
        )

        sender_holding.igld_balance_grams = sender_balance - payload.grams
        receiver_holding.igld_balance_grams = (
            Decimal(str(receiver_holding.igld_balance_grams)) + payload.grams
        )

        rate = await CoreLookupService.get_current_pkr_rate(session)
        tx_hash = "0x" + hashlib.sha256(
            f"p2p:{sender.id}:{receiver.id}:{uuid.uuid4().hex}".encode()
        ).hexdigest()

        tx = PortfolioTransaction(
            tx_type="P2P_TRANSFER",
            from_user_id=sender.id,
            to_user_id=receiver.id,
            grams=payload.grams,
            pkr_amount=Decimal("0.00"),
            rate_pkr_per_gram=Decimal(str(rate.pkr_per_gram)),
            tx_hash=tx_hash,
        )
        await PortfolioDAO.record_transaction(session, tx)

        await SystemLogService.record(
            session,
            actor=sender,
            action="PORTFOLIO_P2P_TRANSFER",
            module="portfolio",
            entity_type="PORTFOLIO_TX",
            entity_id=tx.id,
            tx_hash=tx_hash,
            metadata={
                "to_user_id": receiver.id,
                "to_email": receiver.email,
                "grams": str(payload.grams),
            },
        )
        return tx
