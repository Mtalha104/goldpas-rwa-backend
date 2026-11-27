"""Secure local file upload & SHA-256 hashing helpers."""

import hashlib
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import UploadFile

from backend.config.settings import get_settings
from backend.src.errors.exceptions import ValidationError


async def save_upload_with_sha256(
    file: UploadFile,
    category: str,
    allowed_extensions: Tuple[str, ...] = (".pdf", ".png", ".jpg", ".jpeg"),
) -> Tuple[str, str]:
    """Save uploaded file into uploads/<category>/ and return (relative_path, sha256_hex)."""
    if category not in {"assays", "kyc", "succession"}:
        raise ValidationError(f"Invalid upload category: {category}")

    settings = get_settings()
    filename = file.filename or "document.pdf"
    ext = Path(filename).suffix.lower() or ".pdf"
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(allowed_extensions)}"
        )

    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not content:
        raise ValidationError("Uploaded file is empty")
    if len(content) > max_bytes:
        raise ValidationError(
            f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB"
        )

    sha256_hex = hashlib.sha256(content).hexdigest()
    target_dir = settings.upload_base_path / category
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{Path(filename).stem[:40]}{ext}"
    target_path = target_dir / stored_name
    target_path.write_bytes(content)

    rel_path = f"uploads/{category}/{stored_name}"
    return rel_path, sha256_hex
