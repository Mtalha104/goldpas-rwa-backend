"""Uvicorn entry point for GoldPAS RWA FastAPI backend on port 8000."""

import uvicorn

from backend.config.settings import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "backend.app:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=settings.DEBUG,
    )


if __name__ == "__main__":
    main()
