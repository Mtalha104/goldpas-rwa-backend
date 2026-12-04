"""Web3 provider and relayer account signer for Hardhat / Hyperledger Besu."""

from typing import Optional

from eth_account import Account
from eth_account.signers.local import LocalAccount
from web3 import Web3

from backend.config.settings import Settings, get_settings
from backend.db.logger import get_logger

logger = get_logger("web3_client")


class Web3Client:
    """Manages Web3 HTTP provider connection and relayer transaction signing."""

    def __init__(self) -> None:
        self._w3: Optional[Web3] = None
        self._w3_rpc_url: Optional[str] = None
        self._relayer: Optional[LocalAccount] = None
        self._relayer_key: Optional[str] = None

    @property
    def settings(self) -> Settings:
        return get_settings()

    @property
    def w3(self) -> Web3:
        rpc_url = self.settings.RPC_URL
        if self._w3 is None or self._w3_rpc_url != rpc_url:
            self._w3 = Web3(
                Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 5})
            )
            self._w3_rpc_url = rpc_url
        return self._w3

    @property
    def relayer(self) -> LocalAccount:
        key = self.settings.RELAYER_PRIVATE_KEY
        if self._relayer is None or self._relayer_key != key:
            self._relayer = Account.from_key(key)
            self._relayer_key = key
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
            tx_params["gas"] = max(100_000, int(estimated * 1.25))
        except Exception:
            tx_params["gas"] = 600_000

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
