"""Service for IGLD redemption burn and simulated PKR bank clearing."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import PortfolioTransaction, RedemptionRequest, User
from backend.src.constants.enums import KYCStatus, RedemptionStatus
from backend.src.errors.exceptions import (
    ComplianceBlockedError,
    NotFoundError,
    ValidationError,
)
from backend.src.modules.portfolio.dao.portfolio_dao import PortfolioDAO
from backend.src.modules.settlement.contracts.settlement_burn_contract import (
    SettlementBurnContract,
)
from backend.src.modules.settlement.dao.settlement_dao import SettlementDAO
from backend.config.settings import get_settings
from backend.src.modules.settlement.rules.gold_pkr_pricing import compute_gross_pkr_value
from backend.src.modules.settlement.rules.payout_rail import send_bank_payout
from backend.src.platform.chain_gateway.gateway import chain_gateway
from backend.src.modules.settlement.rules.redemption_fee import (
    compute_redemption_fee_and_net,
)
from backend.src.modules.settlement.rules.voucher_numbering import generate_voucher_number
from backend.src.modules.settlement.schemas.settlement_schemas import (
    BankClearingCallbackIn,
    RedeemRequestIn,
)
from backend.src.platform.core_lookup.service import CoreLookupService
from backend.src.platform.system_logs.service import SystemLogService
from backend.src.realtime.sse import event_bus


class SettlementService:
    @staticmethod
    async def request_redemption(
        session: AsyncSession, *, investor: User, payload: RedeemRequestIn
    ) -> RedemptionRequest:
        if investor.is_frozen:
            raise ComplianceBlockedError("Investor account is frozen")
        if investor.kyc_status != KYCStatus.APPROVED.value:
            raise ComplianceBlockedError("Investor KYC must be approved before redemption")
        if not investor.wallet_address:
            raise ValidationError("Investor has no registered EVM wallet address")

        iban = (payload.iban or investor.iban or "").strip().upper()
        if not iban:
            raise ValidationError("Investor IBAN is required for PKR bank payout")

        holding = await PortfolioDAO.get_or_create_holding(session, investor.id, lock=True)
        balance = Decimal(str(holding.igld_balance_grams))
        if balance < payload.grams:
            raise ValidationError(
                f"Insufficient IGLD balance: have {balance}g, requested {payload.grams}g"
            )

        rate = await CoreLookupService.get_current_pkr_rate(session)
        rate_val = Decimal(str(rate.pkr_per_gram))
        gross_pkr = compute_gross_pkr_value(
            grams=payload.grams, rate_pkr_per_gram=rate_val
        )
        fee_pkr, net_pkr = compute_redemption_fee_and_net(gross_pkr=gross_pkr)
        voucher = generate_voucher_number()

        burn_tx = SettlementBurnContract.burn_for_pkr_redemption(
            wallet_address=investor.wallet_address,
            grams=payload.grams,
            voucher_number=voucher,
        )

        holding.igld_balance_grams = balance - payload.grams
        redemption = RedemptionRequest(
            voucher_number=voucher,
            user_id=investor.id,
            grams_redeemed=payload.grams,
            rate_pkr_per_gram=rate_val,
            gross_pkr=gross_pkr,
            fee_pkr=fee_pkr,
            net_pkr_payout=net_pkr,
            bank_code=payload.bank_code.upper(),
            iban=iban,
            status=RedemptionStatus.BURNED_ON_CHAIN.value,
            burn_tx_hash=burn_tx,
        )
        await SettlementDAO.create_redemption(session, redemption)

        await PortfolioDAO.record_transaction(
            session,
            PortfolioTransaction(
                tx_type="REDEEM",
                from_user_id=investor.id,
                to_user_id=None,
                grams=payload.grams,
                pkr_amount=net_pkr,
                rate_pkr_per_gram=rate_val,
                tx_hash=burn_tx,
            ),
        )
        await SystemLogService.record(
            session,
            actor=investor,
            action="REDEMPTION_BURNED",
            module="settlement",
            entity_type="REDEMPTION",
            entity_id=redemption.id,
            tx_hash=burn_tx,
            metadata={"voucher": voucher, "net_pkr": str(net_pkr)},
        )
        await event_bus.publish(
            "settlement.burned",
            {"redemption_id": redemption.id, "voucher": voucher, "tx_hash": burn_tx},
        )
        await SettlementService.auto_settle(session, redemption)
        return redemption

    @staticmethod
    async def auto_settle(session: AsyncSession, redemption: RedemptionRequest) -> bool:
        """Pay the bank automatically once the burn is confirmed on-chain.

        Returns True if the voucher was settled. Leaves it untouched (still
        BURNED_ON_CHAIN, for Treasury to handle) if auto-payout is off, the burn
        is not confirmed on the chain, or the bank rail rejects the payout.
        """
        s = get_settings()
        if not s.SETTLEMENT_AUTO_PAYOUT or redemption.status != RedemptionStatus.BURNED_ON_CHAIN.value:
            return False
        if not chain_gateway.is_tx_confirmed(redemption.burn_tx_hash or ""):
            return False
        try:
            result = send_bank_payout(
                voucher_number=redemption.voucher_number,
                burn_tx_hash=redemption.burn_tx_hash or "",
                iban=redemption.iban,
                bank_code=redemption.bank_code,
                amount_pkr=Decimal(str(redemption.net_pkr_payout)),
                rail=s.SETTLEMENT_PAYOUT_RAIL,
            )
        except ValidationError:
            return False

        redemption.status = RedemptionStatus.CLEARED.value
        redemption.clearing_reference = result.reference
        redemption.cleared_by = None
        redemption.cleared_at = datetime.now(timezone.utc)
        await session.flush()
        await SystemLogService.record(
            session,
            actor=None,
            action="REDEMPTION_AUTO_PAID",
            module="settlement",
            entity_type="REDEMPTION",
            entity_id=redemption.id,
            tx_hash=redemption.burn_tx_hash,
            metadata={"voucher": redemption.voucher_number, "clearing_reference": result.reference, "rail": result.rail},
        )
        await event_bus.publish(
            "settlement.cleared",
            {"redemption_id": redemption.id, "voucher": redemption.voucher_number, "clearing_reference": result.reference},
        )
        return True

    @staticmethod
    async def sweep_pending(session: AsyncSession) -> int:
        """Settle every voucher whose burn is already confirmed on-chain."""
        pending = await SettlementDAO.list_redemptions(session, status=RedemptionStatus.BURNED_ON_CHAIN.value)
        settled = 0
        for r in pending:
            if await SettlementService.auto_settle(session, r):
                settled += 1
        return settled

    @staticmethod
    async def clear_bank_payout(
        session: AsyncSession,
        *,
        redemption_id: int,
        treasury_admin: User,
        payload: BankClearingCallbackIn,
    ) -> RedemptionRequest:
        redemption = await SettlementDAO.get_by_id(session, redemption_id)
        if redemption is None:
            raise NotFoundError(f"Redemption request {redemption_id} not found")
        if redemption.status != RedemptionStatus.BURNED_ON_CHAIN.value:
            raise ValidationError(
                f"Redemption '{redemption.voucher_number}' is in status "
                f"'{redemption.status}' and cannot be cleared"
            )

        redemption.status = RedemptionStatus.CLEARED.value
        redemption.clearing_reference = payload.clearing_reference
        redemption.cleared_by = treasury_admin.id
        redemption.cleared_at = datetime.now(timezone.utc)
        await session.flush()

        await SystemLogService.record(
            session,
            actor=treasury_admin,
            action="REDEMPTION_PKR_CLEARED",
            module="settlement",
            entity_type="REDEMPTION",
            entity_id=redemption.id,
            tx_hash=redemption.burn_tx_hash,
            metadata={
                "voucher": redemption.voucher_number,
                "clearing_reference": payload.clearing_reference,
            },
        )
        await event_bus.publish(
            "settlement.cleared",
            {
                "redemption_id": redemption.id,
                "voucher": redemption.voucher_number,
                "clearing_reference": payload.clearing_reference,
            },
        )
        return redemption

    @staticmethod
    async def list_redemptions(
        session: AsyncSession,
        *,
        user_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> Sequence[RedemptionRequest]:
        return await SettlementDAO.list_redemptions(
            session, user_id=user_id, status=status
        )
