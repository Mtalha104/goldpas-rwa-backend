"""FastAPI application factory for GoldPAS RWA Tokenization System."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config.settings import get_settings
from backend.src.errors.handlers import register_exception_handlers
from backend.src.modules.dashboard import router as dashboard_router
from backend.src.modules.gold_custody import router as gold_custody_router
from backend.src.modules.portfolio import router as portfolio_router
from backend.src.modules.settlement import router as settlement_router
from backend.src.modules.succession import router as succession_router
from backend.src.modules.tokenization import router as tokenization_router
from backend.src.modules.workflow import router as workflow_router
from backend.src.platform.chain_explorer import public_router as public_explorer_router
from backend.src.platform.chain_explorer import router as chain_explorer_router
from backend.src.platform.core_lookup import router as lookup_router
from backend.src.platform.iam import router as iam_router
from backend.src.platform.reconciliation import router as reconciliation_router
from backend.src.platform.cron import router as cron_router
from backend.src.platform.system_logs import router as logs_router
from backend.src.realtime import router as sse_router


def create_app() -> FastAPI:
    """Create and configure the GoldPAS RWA FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Modular 7-layer backend for Shariah-compliant Gold-Backed RWA Tokenization",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Platform routers
    app.include_router(iam_router)
    app.include_router(lookup_router)
    app.include_router(logs_router)
    app.include_router(chain_explorer_router)
    app.include_router(public_explorer_router)
    app.include_router(reconciliation_router)
    app.include_router(cron_router)
    app.include_router(sse_router)

    # Domain module routers
    app.include_router(workflow_router)
    app.include_router(gold_custody_router)
    app.include_router(tokenization_router)
    app.include_router(portfolio_router)
    app.include_router(settlement_router)
    app.include_router(succession_router)
    app.include_router(dashboard_router)

    @app.on_event("startup")
    async def _settle_confirmed_payouts() -> None:
        """Pay out any cash-out whose burn was confirmed while the server was down.

        Skipped on serverless hosts, where every cold start would run it; there the
        /api/cron/settle-payouts job does the same work on a schedule.
        """
        import logging

        if settings.SERVERLESS:
            return

        from backend.db.db_client import AsyncSessionLocal
        from backend.src.modules.settlement.services.settlement_service import SettlementService

        try:
            async with AsyncSessionLocal() as session:
                n = await SettlementService.sweep_pending(session)
                await session.commit()
                if n:
                    logging.getLogger(__name__).info("Auto-paid %d confirmed cash-out(s) on startup", n)
        except Exception as exc:  # never block startup
            logging.getLogger(__name__).warning("Startup payout sweep skipped: %s", exc)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": settings.APP_NAME}

    return app


app = create_app()
