"""Chain contract adapter for KYCComplianceRegistry freeze & ShariahSuccessionExecutor."""

from typing import List

from backend.src.platform.chain_gateway.gateway import chain_gateway


class SuccessionExecutorContract:
    @staticmethod
    def freeze_deceased_wallet(wallet_address: str) -> str:
        return chain_gateway.set_account_frozen(wallet_address, True)

    @staticmethod
    def execute_succession(
        *,
        deceased_wallet: str,
        heir_wallets: List[str],
        share_bps: List[int],
        case_hash: str,
    ) -> str:
        return chain_gateway.execute_succession(
            deceased_wallet=deceased_wallet,
            heir_wallets=heir_wallets,
            share_bps=share_bps,
            case_hash=case_hash,
        )
