"""Storage layer: local round-trip and Supabase request shape (HTTP mocked)."""

import asyncio

import httpx
import pytest

from backend.config.settings import get_settings
from backend.src.platform import storage


def test_local_round_trip(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "STORAGE_BACKEND", "local")
    monkeypatch.setattr(s, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(storage, "BACKEND_ROOT", tmp_path)
    path = asyncio.run(storage.put_object("kyc", "a_test.png", b"img"))
    assert path == "uploads/kyc/a_test.png"
    data, media = asyncio.run(storage.get_object(path))
    assert data == b"img" and media == "image/png"


def test_local_rejects_path_traversal(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(storage, "BACKEND_ROOT", tmp_path)
    with pytest.raises(Exception):
        asyncio.run(storage.get_object("../../etc/passwd"))


def test_supabase_put_and_get(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "STORAGE_BACKEND", "supabase")
    monkeypatch.setattr(s, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(s, "SUPABASE_SERVICE_ROLE_KEY", "svc")
    monkeypatch.setattr(s, "SUPABASE_STORAGE_BUCKET", "docs")
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.method, str(req.url), req.headers.get("authorization")))
        return httpx.Response(200, content=b"pdfbytes")

    real = httpx.AsyncClient
    monkeypatch.setattr(storage.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler)))
    path = asyncio.run(storage.put_object("kyc", "x.pdf", b"pdfbytes"))
    assert path == "supabase:docs/kyc/x.pdf"
    data, media = asyncio.run(storage.get_object(path))
    assert data == b"pdfbytes" and media == "application/pdf"
    assert seen[0] == ("POST", "https://proj.supabase.co/storage/v1/object/docs/kyc/x.pdf", "Bearer svc")
    assert seen[1][1] == "https://proj.supabase.co/storage/v1/object/authenticated/docs/kyc/x.pdf"


def test_new_style_secret_key_sent_only_as_apikey(monkeypatch):
    monkeypatch.setattr(get_settings(), "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_abc")
    assert storage._supabase_headers() == {"apikey": "sb_secret_abc"}
    monkeypatch.setattr(get_settings(), "SUPABASE_SERVICE_ROLE_KEY", "eyJhbGciOi.legacy.jwt")
    assert storage._supabase_headers()["Authorization"] == "Bearer eyJhbGciOi.legacy.jwt"
