"""Chain contract adapter for GoldVaultRegistry."""

from decimal import Decimal

from backend.src.platform.chain_gateway.gateway import chain_gateway


class GoldVaultRegistryContract:
    @staticmethod
    def register_verified_bar(
        *, serial_number: str, fine_weight_grams: Decimal, assay_doc_hash: str
    ) -> tuple[str, str]:
        return chain_gateway.register_verified_bar(
            serial_number=serial_number,
            fine_weight_grams=fine_weight_grams,
            assay_doc_hash=assay_doc_hash,
        )
