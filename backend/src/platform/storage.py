"""Document storage: local disk for development, Supabase Storage for serverless/production.

Stored paths look like:
  uploads/kyc/<file>                      (local)
  supabase:<bucket>/kyc/<file>            (Supabase Storage, private bucket)

Uses Supabase's Storage REST API with the service-role key, so no extra SDK is
needed. The bucket should be PRIVATE — files are only served through the
backend's role-checked endpoints.
"""

from pathlib import Path
from typing import Tuple

import httpx

from backend.config.settings import BACKEND_ROOT, get_settings
from backend.src.errors.exceptions import AppError, NotFoundError

MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
SUPABASE_PREFIX = "supabase:"


def media_type_for(name: str) -> str:
    return MEDIA.get(Path(name).suffix.lower(), "application/octet-stream")


def _supabase_headers() -> dict:
    """New-style keys (sb_secret_...) are not JWTs: send them only as `apikey` and the
    Supabase gateway authorises the request. Legacy service_role JWTs go in both headers."""
    key = get_settings().SUPABASE_SERVICE_ROLE_KEY
    if key.startswith("sb_"):
        return {"apikey": key}
    return {"Authorization": f"Bearer {key}", "apikey": key}


async def put_object(category: str, stored_name: str, content: bytes) -> str:
    s = get_settings()
    if s.STORAGE_BACKEND.lower() == "supabase":
        bucket = s.SUPABASE_STORAGE_BUCKET
        url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{category}/{stored_name}"
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                url,
                content=content,
                headers={**_supabase_headers(), "Content-Type": media_type_for(stored_name), "x-upsert": "false"},
            )
        if r.status_code >= 300:
            raise AppError(f"Document storage failed ({r.status_code})", status_code=502, error_code="STORAGE_ERROR")
        return f"{SUPABASE_PREFIX}{bucket}/{category}/{stored_name}"

    target_dir = s.upload_base_path / category
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / stored_name).write_bytes(content)
    return f"uploads/{category}/{stored_name}"


async def get_object(stored_path: str) -> Tuple[bytes, str]:
    """Return (bytes, media_type) for a stored document."""
    s = get_settings()
    if stored_path.startswith(SUPABASE_PREFIX):
        key = stored_path[len(SUPABASE_PREFIX):]
        url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{key}"
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(url, headers=_supabase_headers())
        if r.status_code == 404 or r.status_code == 400:
            raise NotFoundError("Document file not found in storage")
        if r.status_code >= 300:
            raise AppError(f"Document storage read failed ({r.status_code})", status_code=502, error_code="STORAGE_ERROR")
        return r.content, media_type_for(key)

    base = s.upload_base_path.resolve()
    path = (BACKEND_ROOT / stored_path).resolve()
    if base not in path.parents or not path.is_file():
        raise NotFoundError("Document file is missing")
    return path.read_bytes(), media_type_for(path.name)
