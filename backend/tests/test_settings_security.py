"""Production settings must refuse insecure values."""

import pytest

from backend.config.settings import HARDHAT_DEV_KEY, Settings

SAFE = dict(
    APP_ENV="production", DEBUG=False, JWT_SECRET_KEY="x" * 48, RELAYER_PRIVATE_KEY="0x" + "1" * 64,
    CHAIN_MOCK_FALLBACK=False, SETTLEMENT_PAYOUT_RAIL="RAAST_LIVE", _env_file=None,
    DATABASE_URL="postgresql+asyncpg://u:p@db.example.com/amanat", CORS_ORIGINS=["https://amanat.example.com"],
    STORAGE_BACKEND="supabase", SUPABASE_URL="https://x.supabase.co", SUPABASE_SERVICE_ROLE_KEY="k" * 40,
)


def test_safe_production_settings_load():
    assert Settings(**SAFE).APP_ENV == "production"


@pytest.mark.parametrize("override", [
    {"DEBUG": True},
    {"JWT_SECRET_KEY": ""},
    {"JWT_SECRET_KEY": "short"},
    {"RELAYER_PRIVATE_KEY": HARDHAT_DEV_KEY},
    {"CHAIN_MOCK_FALLBACK": True},
    {"SETTLEMENT_PAYOUT_RAIL": "RAAST_SANDBOX"},
    {"DATABASE_URL": ""},
    {"STORAGE_BACKEND": "local"},
    {"SUPABASE_SERVICE_ROLE_KEY": ""},
    {"CORS_ORIGINS": ["http://localhost:5173"]},
])
def test_unsafe_production_settings_are_refused(override):
    with pytest.raises(ValueError):
        Settings(**{**SAFE, **override})


def test_development_generates_a_random_secret_when_missing():
    s = Settings(APP_ENV="development", JWT_SECRET_KEY="", _env_file=None)
    assert len(s.JWT_SECRET_KEY) >= 32


def test_demo_deployment_can_opt_in_to_sandbox_payouts():
    assert Settings(**{**SAFE, "SETTLEMENT_PAYOUT_RAIL": "RAAST_SANDBOX", "ALLOW_SANDBOX_PAYOUTS": True})
