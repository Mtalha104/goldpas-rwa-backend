"""Application configuration loaded from environment variables."""

import json
import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

HARDHAT_DEV_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
OLD_DEV_JWT = "dev-secret-key-goldpas-rwa-do-not-use-in-prod"
LOCAL_ENVS = {"development", "dev", "local", "test"}

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized settings for the Gold-Backed RWA FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Amanat RWA Backend"
    APP_ENV: str = "development"
    DEBUG: bool = False
    PORT: int = 8000

    CORS_ORIGINS: List[str] = ["http://localhost:5173"]

    # Database
    # Database — must come from .env (no credentials in code)
    DATABASE_URL: str = ""
    SYNC_DATABASE_URL: str = ""

    # JWT
    # Must be set in .env. In development a random one is generated if missing.
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Blockchain
    RPC_URL: str = "http://127.0.0.1:8545"
    CHAIN_ID: int = 31337
    # Default is the public Hardhat key: only for the local test chain (blocked in production)
    RELAYER_PRIVATE_KEY: str = HARDHAT_DEV_KEY
    CHAIN_MOCK_FALLBACK: bool = False
    # Force zero gas price (private chains configured with min-gas-price=0)
    CHAIN_FREE_GAS: bool = False
    RPC_TIMEOUT_SECONDS: int = 10
    # Public chains take ~12 s per block; wait long enough for inclusion
    CHAIN_TX_TIMEOUT_SECONDS: int = 120
    # Block explorer for public chains, e.g. https://sepolia.etherscan.io
    BLOCK_EXPLORER_URL: str = ""

    # Smart contract addresses — from .env, otherwise read from chain/deployments.json
    DEPLOYMENTS_FILE: str = str(BACKEND_ROOT.parent / "chain" / "deployments.json")
    KYC_COMPLIANCE_REGISTRY_ADDRESS: str = ""
    GOLD_VAULT_REGISTRY_ADDRESS: str = ""
    INSTITUTIONAL_GOLD_TOKEN_ADDRESS: str = ""
    SHARIAH_SUCCESSION_EXECUTOR_ADDRESS: str = ""

    # Live gold price feed (no API keys required)
    # GOLD_RATE_MODE: "live" = auto-refresh PKR/g from world markets, "manual" = Treasury sets it
    GOLD_RATE_MODE: str = "live"
    GOLD_RATE_REFRESH_SECONDS: int = 300
    # How long a manual Treasury rate overrides the live feed before live pricing resumes
    GOLD_RATE_MANUAL_HOLD_SECONDS: int = 3600
    # Optional local market premium (%) on top of international spot, e.g. 1.5 for Karachi sarafa
    GOLD_RATE_LOCAL_PREMIUM_PCT: float = 0.0
    GOLD_RATE_HTTP_TIMEOUT_SECONDS: float = 6.0
    GOLD_SPOT_USD_URL: str = "https://api.gold-api.com/price/XAU"
    USD_PKR_FX_URL: str = "https://open.er-api.com/v6/latest/USD"
    GOLD_PKR_FALLBACK_URL: str = (
        "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/xau.json"
    )

    # Cash-out settlement: pay the bank automatically once the burn is confirmed on-chain
    SETTLEMENT_AUTO_PAYOUT: bool = True
    SETTLEMENT_PAYOUT_RAIL: str = "RAAST_SANDBOX"
    # Explicitly allow the sandbox rail on a deployed demo (no real bank integration)
    ALLOW_SANDBOX_PAYOUTS: bool = False

    # Document storage: "local" (disk, development) or "supabase" (serverless / production)
    STORAGE_BACKEND: str = "local"
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "amanat-documents"

    # True on Vercel / any serverless host (auto-detected from the VERCEL env var)
    SERVERLESS: bool = bool(os.environ.get("VERCEL"))
    # Set true when DATABASE_URL goes through PgBouncer in transaction mode (Supabase port 6543)
    DB_PGBOUNCER: bool = False

    # Vercel Cron: shared secret sent as "Authorization: Bearer <CRON_SECRET>"
    CRON_SECRET: str = ""

    # Uploads
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    @model_validator(mode="after")
    def _fill_contract_addresses(self) -> "Settings":
        fields = {
            "KYC_COMPLIANCE_REGISTRY_ADDRESS": "KYCComplianceRegistry",
            "GOLD_VAULT_REGISTRY_ADDRESS": "GoldVaultRegistry",
            "INSTITUTIONAL_GOLD_TOKEN_ADDRESS": "InstitutionalGoldToken",
            "SHARIAH_SUCCESSION_EXECUTOR_ADDRESS": "ShariahSuccessionExecutor",
        }
        if all(getattr(self, f) for f in fields):
            return self
        try:
            data = json.loads(Path(self.DEPLOYMENTS_FILE).read_text(encoding="utf-8"))
            for field, name in fields.items():
                if not getattr(self, field):
                    setattr(self, field, data["contracts"][name]["address"])
        except Exception as exc:
            logging.getLogger("settings").warning("Contract addresses not configured (%s)", exc)
        return self

    @model_validator(mode="after")
    def _check_security(self) -> "Settings":
        log = logging.getLogger("settings")
        local = self.APP_ENV.lower() in LOCAL_ENVS
        if not self.JWT_SECRET_KEY:
            if not local:
                raise ValueError("JWT_SECRET_KEY must be set outside development")
            self.JWT_SECRET_KEY = secrets.token_urlsafe(48)
            log.warning("JWT_SECRET_KEY not set — using a random key (logins reset on restart)")
        if not local:
            problems = []
            if self.DEBUG:
                problems.append("DEBUG must be false")
            if self.JWT_SECRET_KEY == OLD_DEV_JWT or len(self.JWT_SECRET_KEY) < 32:
                problems.append("JWT_SECRET_KEY is a development value or too short")
            if self.RELAYER_PRIVATE_KEY.lower() == HARDHAT_DEV_KEY:
                problems.append("RELAYER_PRIVATE_KEY is the public Hardhat test key")
            if self.CHAIN_MOCK_FALLBACK:
                problems.append("CHAIN_MOCK_FALLBACK must be false")
            if self.SETTLEMENT_AUTO_PAYOUT and self.SETTLEMENT_PAYOUT_RAIL.upper().endswith("SANDBOX") and not self.ALLOW_SANDBOX_PAYOUTS:
                problems.append("SETTLEMENT_PAYOUT_RAIL is the sandbox rail")
            if not self.DATABASE_URL:
                problems.append("DATABASE_URL must be set")
            if self.STORAGE_BACKEND.lower() == "local":
                problems.append("STORAGE_BACKEND=local loses files on serverless hosts; use supabase")
            if self.STORAGE_BACKEND.lower() == "supabase" and not (self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY):
                problems.append("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for supabase storage")
            if self.SERVERLESS and len(self.CRON_SECRET) < 16:
                problems.append("CRON_SECRET (16+ characters) is required for the scheduled payout job")
            if any("localhost" in o or "127.0.0.1" in o for o in self.CORS_ORIGINS):
                problems.append("CORS_ORIGINS still allows localhost")
            if problems:
                raise ValueError(f"Unsafe settings for APP_ENV={self.APP_ENV}: " + "; ".join(problems))
        return self

    @property
    def upload_base_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
