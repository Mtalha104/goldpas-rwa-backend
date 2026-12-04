"""Web3 contract gateway with configurable offline mock fallback for unit tests."""

import hashlib
import uuid
from decimal import ROUND_DOWN, Decimal
from typing import List

from web3 import Web3

from backend.config.settings import Settings, get_settings
from backend.db.logger import get_logger
from backend.db.web3_client import web3_client
from backend.src.errors.exceptions import BlockchainGatewayError
from backend.src.platform.chain_gateway.abis import (
    GOLD_VAULT_REGISTRY_ABI,
    INSTITUTIONAL_GOLD_TOKEN_ABI,
    KYC_COMPLIANCE_REGISTRY_ABI,
    SHARIAH_SUCCESSION_EXECUTOR_ABI,
)

logger = get_logger("chain_gateway")

WEI_PER_GRAM = Decimal("1000000000000000000")


def _to_bytes32(hex_or_text: str) -> bytes:
    cleaned = hex_or_text.removeprefix("0x")
    if len(cleaned) == 64:
        try:
            return bytes.fromhex(cleaned)
        except ValueError:
            pass
    return hashlib.sha256(hex_or_text.encode("utf-8")).digest()


def _mock_tx_hash(tag: str) -> str:
    seed = f"{tag}:{uuid.uuid4().hex}".encode("utf-8")
    return "0x" + hashlib.sha256(seed).hexdigest()


class ChainGateway:
    """Facade over the 4 GoldPAS RWA smart contracts."""

    def __init__(self) -> None:
        self._mock_whitelisted: set[str] = set()
        self._mock_frozen: set[str] = set()

    @property
    def settings(self) -> Settings:
        return get_settings()

    def _use_mock(self) -> bool:
        if web3_client.is_connected():
            return False
        if self.settings.CHAIN_MOCK_FALLBACK:
            return True
        raise BlockchainGatewayError(
            "EVM node is unreachable and CHAIN_MOCK_FALLBACK is disabled."
        )

    def whitelist_account(self, wallet_address: str, kyc_doc_hash: str) -> str:
        """Whitelist an investor wallet on KYCComplianceRegistry."""
        if self._use_mock():
            self._mock_whitelisted.add(wallet_address.lower())
            tx = _mock_tx_hash(f"whitelist:{wallet_address}")
            logger.info("[MOCK CHAIN] whitelistAccount(%s) -> %s", wallet_address, tx)
            return tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.KYC_COMPLIANCE_REGISTRY_ADDRESS),
            abi=KYC_COMPLIANCE_REGISTRY_ABI,
        )
        fn = contract.functions.whitelistAccount(
            Web3.to_checksum_address(wallet_address), _to_bytes32(kyc_doc_hash)
        )
        return web3_client.send_contract_tx(fn)

    def set_account_frozen(self, wallet_address: str, frozen: bool) -> str:
        """Freeze or unfreeze an account on KYCComplianceRegistry."""
        if self._use_mock():
            addr = wallet_address.lower()
            if frozen:
                self._mock_frozen.add(addr)
            else:
                self._mock_frozen.discard(addr)
            tx = _mock_tx_hash(f"freeze:{wallet_address}:{frozen}")
            logger.info("[MOCK CHAIN] setAccountFrozen(%s, %s) -> %s", wallet_address, frozen, tx)
            return tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.KYC_COMPLIANCE_REGISTRY_ADDRESS),
            abi=KYC_COMPLIANCE_REGISTRY_ABI,
        )
        fn = contract.functions.setAccountFrozen(
            Web3.to_checksum_address(wallet_address), frozen
        )
        return web3_client.send_contract_tx(fn)

    def register_verified_bar(
        self, serial_number: str, fine_weight_grams: Decimal, assay_doc_hash: str
    ) -> tuple[str, str]:
        """Register a Checker-verified physical gold bar on GoldVaultRegistry.

        Returns (onchain_bar_id, tx_hash).
        """
        onchain_bar_id = "0x" + hashlib.sha256(serial_number.encode("utf-8")).hexdigest()
        fine_milligrams = int((fine_weight_grams * Decimal("1000")).to_integral_value(rounding=ROUND_DOWN))

        if self._use_mock():
            tx = _mock_tx_hash(f"registerBar:{serial_number}")
            logger.info(
                "[MOCK CHAIN] registerVerifiedBar(%s, %dmg) -> %s",
                serial_number,
                fine_milligrams,
                tx,
            )
            return onchain_bar_id, tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.GOLD_VAULT_REGISTRY_ADDRESS),
            abi=GOLD_VAULT_REGISTRY_ABI,
        )
        fn = contract.functions.registerVerifiedBar(
            serial_number, fine_milligrams, _to_bytes32(assay_doc_hash)
        )
        tx = web3_client.send_contract_tx(fn)
        return onchain_bar_id, tx

    def mint_against_bar(
        self, bar_id_hex: str, recipient_wallet: str, grams: Decimal
    ) -> tuple[int, str]:
        """Mint 1:1 IGLD tokens (18 decimals = 1 gram) via InstitutionalGoldToken.

        Returns (amount_wei, tx_hash).
        """
        amount_wei = int((grams * WEI_PER_GRAM).to_integral_value())
        if self._use_mock():
            tx = _mock_tx_hash(f"mint:{bar_id_hex}:{recipient_wallet}:{amount_wei}")
            logger.info(
                "[MOCK CHAIN] mintAgainstBar(%s, %s, %d wei) -> %s",
                bar_id_hex,
                recipient_wallet,
                amount_wei,
                tx,
            )
            return amount_wei, tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS),
            abi=INSTITUTIONAL_GOLD_TOKEN_ABI,
        )
        fn = contract.functions.mintAgainstBar(
            _to_bytes32(bar_id_hex),
            Web3.to_checksum_address(recipient_wallet),
            amount_wei,
        )
        tx = web3_client.send_contract_tx(fn)
        return amount_wei, tx

    def transfer_igld(
        self, from_wallet: str, to_wallet: str, grams: Decimal
    ) -> str:
        """Execute custodial compliant IGLD transfer via InstitutionalGoldToken.transferFrom."""
        amount_wei = int((grams * WEI_PER_GRAM).to_integral_value())
        if self._use_mock():
            tx = _mock_tx_hash(f"transfer:{from_wallet}:{to_wallet}:{amount_wei}")
            logger.info(
                "[MOCK CHAIN] transferFrom(%s, %s, %d wei) -> %s",
                from_wallet,
                to_wallet,
                amount_wei,
                tx,
            )
            return tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS),
            abi=INSTITUTIONAL_GOLD_TOKEN_ABI,
        )
        fn = contract.functions.transferFrom(
            Web3.to_checksum_address(from_wallet),
            Web3.to_checksum_address(to_wallet),
            amount_wei,
        )
        return web3_client.send_contract_tx(fn)

    def get_igld_balance_wei(self, wallet_address: str) -> int:
        """Read live IGLD token balance in wei for an account."""
        if not web3_client.is_connected():
            return 0
        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS),
            abi=INSTITUTIONAL_GOLD_TOKEN_ABI,
        )
        return int(
            contract.functions.balanceOf(
                Web3.to_checksum_address(wallet_address)
            ).call()
        )

    def is_tx_confirmed(self, tx_hash: str) -> bool:
        """True only when the transaction is mined with a success status on the real chain."""
        if not tx_hash:
            return False
        if not web3_client.is_connected():
            return False
        try:
            receipt = web3_client.w3.eth.get_transaction_receipt(tx_hash)
        except Exception:  # unknown / not yet mined
            return False
        return bool(receipt and receipt.get("status") == 1)

    def burn_for_pkr_redemption(
        self, wallet_address: str, grams: Decimal, voucher_number: str
    ) -> str:
        """Burn IGLD tokens on InstitutionalGoldToken for PKR settlement."""
        amount_wei = int((grams * WEI_PER_GRAM).to_integral_value())
        if self._use_mock():
            tx = _mock_tx_hash(f"burn:{wallet_address}:{voucher_number}:{amount_wei}")
            logger.info(
                "[MOCK CHAIN] burnForPKRRedemption(%s, %d wei, %s) -> %s",
                wallet_address,
                amount_wei,
                voucher_number,
                tx,
            )
            return tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(self.settings.INSTITUTIONAL_GOLD_TOKEN_ADDRESS),
            abi=INSTITUTIONAL_GOLD_TOKEN_ABI,
        )
        fn = contract.functions.burnForPKRRedemption(
            Web3.to_checksum_address(wallet_address), amount_wei, voucher_number
        )
        return web3_client.send_contract_tx(fn)

    def execute_succession(
        self,
        deceased_wallet: str,
        heir_wallets: List[str],
        share_bps: List[int],
        case_hash: str,
    ) -> str:
        """Execute atomic Faraid inheritance split on ShariahSuccessionExecutor."""
        if self._use_mock():
            tx = _mock_tx_hash(f"succession:{deceased_wallet}:{sum(share_bps)}")
            logger.info(
                "[MOCK CHAIN] executeSuccession(%s, heirs=%d) -> %s",
                deceased_wallet,
                len(heir_wallets),
                tx,
            )
            return tx

        contract = web3_client.w3.eth.contract(
            address=Web3.to_checksum_address(
                self.settings.SHARIAH_SUCCESSION_EXECUTOR_ADDRESS
            ),
            abi=SHARIAH_SUCCESSION_EXECUTOR_ABI,
        )
        fn = contract.functions.executeSuccession(
            Web3.to_checksum_address(deceased_wallet),
            [Web3.to_checksum_address(w) for w in heir_wallets],
            share_bps,
            _to_bytes32(case_hash),
        )
        return web3_client.send_contract_tx(fn)


chain_gateway = ChainGateway()
