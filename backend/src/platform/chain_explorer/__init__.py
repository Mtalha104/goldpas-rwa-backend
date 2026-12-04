"""Blockchain Explorer platform module."""

from backend.src.platform.chain_explorer.public_routes import router as public_router
from backend.src.platform.chain_explorer.routes import router

__all__ = ["router", "public_router"]
