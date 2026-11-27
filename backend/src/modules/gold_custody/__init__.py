from backend.src.modules.gold_custody.routes.gold_custody_routes import router
from backend.src.modules.gold_custody.services.gold_custody_service import (
    GoldCustodyService,
)

__all__ = ["router", "GoldCustodyService"]
