"""Routes for Investor Portfolio, fractional PKR buy, and P2P transfer."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.portfolio.controllers.portfolio_controller import (
    PortfolioController,
)
from backend.src.modules.portfolio.schemas.portfolio_schemas import (
    BuyFractionalGoldIn,
    P2PTransferIn,
    PortfolioSummaryOut,
    PortfolioTransactionOut,
)

router = APIRouter(prefix="/api/portfolio", tags=["Investor Portfolio"])


@router.get("/me", response_model=PortfolioSummaryOut)
async def get_my_portfolio(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await PortfolioController.get_summary(session, user=user)


@router.post("/buy", response_model=PortfolioTransactionOut)
async def buy_fractional_gold(
    payload: BuyFractionalGoldIn,
    investor: User = Depends(require_roles(RoleName.INVESTOR)),
    session: AsyncSession = Depends(get_db_session),
):
    return await PortfolioController.buy(session, investor=investor, payload=payload)


@router.post("/transfer", response_model=PortfolioTransactionOut)
async def p2p_transfer_igld(
    payload: P2PTransferIn,
    sender: User = Depends(require_roles(RoleName.INVESTOR)),
    session: AsyncSession = Depends(get_db_session),
):
    return await PortfolioController.transfer(session, sender=sender, payload=payload)
