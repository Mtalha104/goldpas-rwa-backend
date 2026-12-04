"""Cron endpoint must reject calls without the shared secret."""

import pytest

from backend.config.settings import get_settings
from backend.src.errors.exceptions import AuthenticationError
from backend.src.platform.cron.routes import verify_cron


def test_cron_requires_matching_bearer_secret(monkeypatch):
    monkeypatch.setattr(get_settings(), "CRON_SECRET", "s3cret-value-1234")
    verify_cron("Bearer s3cret-value-1234")
    for bad in ["", "Bearer wrong", "s3cret-value-1234"]:
        with pytest.raises(AuthenticationError):
            verify_cron(bad)


def test_cron_disabled_when_no_secret(monkeypatch):
    monkeypatch.setattr(get_settings(), "CRON_SECRET", "")
    with pytest.raises(AuthenticationError):
        verify_cron("Bearer ")
