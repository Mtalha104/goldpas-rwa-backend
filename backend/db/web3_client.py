"""Web3 provider and relayer account signer for Hardhat / Hyperledger Besu."""

from typing import Optional

from eth_account import Account
from eth_account.signers.local import LocalAccount
from web3 import Web3

from backend.config.settings import get_settings
from backend.db.logger import get_logger

logger = get_logger("web3_client")


class Web3Client:
    """Manages Web3 HTTP provider connection and relayer transaction signing."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._w3: Optional[Web3] = None
        self._relayer: Optional[LocalAccount] = None

    @property
    def w3(self) -> Web3:
        if self._w3 is None:
            self._w3 = Web3(
                Web3.HTTPProvider(self.settings.RPC_URL, request_kwargs={"timeout": 2})
            )
        return self._w3

    @property
    def relayer(self) -> LocalAccount:
        if self._relayer is None:
            self._relayer = Account.from_key(self.settings.RELAYER_PRIVATE_KEY)
        return self._relayer

    def is_connected(self) -> bool:
        """Check whether the EVM RPC node is reachable."""
        try:
            return bool(self.w3.is_connected())
        except Exception as exc:
            logger.debug("Web3 node not reachable: %s", exc)
            return False

    def send_contract_tx(self, tx_func, value: int = 0) -> str:
        """Build, sign, broadcast, and wait for a contract transaction."""
        nonce = self.w3.eth.get_transaction_count(self.relayer.address, "pending")
        tx_params = {
            "from": self.relayer.address,
            "nonce": nonce,
            "chainId": self.settings.CHAIN_ID,
            "gasPrice": 0,  # Hardhat / Besu min-gas-price=0
            "value": value,
        }
        try:
            estimated = tx_func.estimate_gas({"from": self.relayer.address, "value": value})
            tx_params["gas"] = int(estimated * 1.2)
        except Exception:
            tx_params["gas"] = 500_000

        built_tx = tx_func.build_transaction(tx_params)
        signed_tx = self.w3.eth.account.sign_transaction(
            built_tx, private_key=self.settings.RELAYER_PRIVATE_KEY
        )
        tx_hash_bytes = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash_bytes, timeout=30)
        if receipt.get("status", 0) != 1:
            raise RuntimeError(f"On-chain transaction reverted: {tx_hash_bytes.hex()}")
        return Web3.to_hex(tx_hash_bytes)


web3_client = Web3Client()
