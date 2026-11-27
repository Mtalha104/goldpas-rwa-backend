"""Pure domain check validating Assay PDF SHA-256 integrity."""

import re

from backend.src.errors.exceptions import ValidationError

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def validate_assay_document_hash(assay_doc_hash: str) -> str:
    """Ensure assay document SHA-256 digest is present and well-formed."""
    cleaned = assay_doc_hash.strip().lower()
    if not _SHA256_RE.match(cleaned):
        raise ValidationError(
            "Assay document SHA-256 hash must be a valid 64-character hexadecimal digest"
        )
    return cleaned
