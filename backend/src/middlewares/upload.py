"""Secure file upload & SHA-256 hashing helpers (local disk or Supabase Storage)."""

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
    safe_stem = "".join(ch for ch in Path(filename).stem[:40] if ch.isalnum() or ch in "-_") or "document"
    stored_name = f"{uuid.uuid4().hex}_{safe_stem}{ext}"
    from backend.src.platform.storage import put_object

    rel_path = await put_object(category, stored_name, content)
    return rel_path, sha256_hex
