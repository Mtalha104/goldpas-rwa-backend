"""Chain contract adapter for InstitutionalGoldToken minting."""

from decimal import Decimal

from backend.src.platform.chain_gateway.gateway import chain_gateway


class InstitutionalGoldTokenContract:
    @staticmethod
    def mint_against_bar(
        *, bar_id_hex: str, recipient_wallet: str, grams: Decimal
    ) -> tuple[int, str]:
        return chain_gateway.mint_against_bar(
            bar_id_hex=bar_id_hex, recipient_wallet=recipient_wallet, grams=grams
        )
