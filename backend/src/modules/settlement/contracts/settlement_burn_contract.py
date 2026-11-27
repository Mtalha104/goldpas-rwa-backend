"""Chain contract adapter for InstitutionalGoldToken.burnForPKRRedemption."""

from decimal import Decimal

from backend.src.platform.chain_gateway.gateway import chain_gateway


class SettlementBurnContract:
    @staticmethod
    def burn_for_pkr_redemption(
        *, wallet_address: str, grams: Decimal, voucher_number: str
    ) -> str:
        return chain_gateway.burn_for_pkr_redemption(
            wallet_address=wallet_address,
            grams=grams,
            voucher_number=voucher_number,
        )
