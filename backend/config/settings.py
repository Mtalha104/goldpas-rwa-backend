"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized settings for the Gold-Backed RWA FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "GoldPAS RWA Backend"
    APP_ENV: str = "development"
    DEBUG: bool = True
    PORT: int = 8000

    CORS_ORIGINS: List[str] = ["http://localhost:5173"]

    # Database
    DATABASE_URL: str = (
        "postgresql+asyncpg://goldpas:goldpas_secret@localhost:5432/goldpas_rwa"
    )
    SYNC_DATABASE_URL: str = (
        "postgresql+psycopg2://goldpas:goldpas_secret@localhost:5432/goldpas_rwa"
    )

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-key-goldpas-rwa-do-not-use-in-prod"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Blockchain
    RPC_URL: str = "http://127.0.0.1:8545"
    CHAIN_ID: int = 31337
    RELAYER_PRIVATE_KEY: str = (
        "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
    )
    CHAIN_MOCK_FALLBACK: bool = True

    # Smart Contract Addresses
    KYC_COMPLIANCE_REGISTRY_ADDRESS: str = "0x5FbDB2315678afecb367f032d93F642f64180aa3"
    GOLD_VAULT_REGISTRY_ADDRESS: str = "0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512"
    INSTITUTIONAL_GOLD_TOKEN_ADDRESS: str = (
        "0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0"
    )
    SHARIAH_SUCCESSION_EXECUTOR_ADDRESS: str = (
        "0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9"
    )

    # Uploads
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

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
