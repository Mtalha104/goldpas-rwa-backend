"""Routes for IGLD tokenization & minting."""

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.db_client import get_db_session
from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.middlewares.auth import get_current_user
from backend.src.middlewares.rbac import require_roles
from backend.src.modules.tokenization.controllers.tokenization_controller import (
    TokenizationController,
)
from backend.src.modules.tokenization.schemas.tokenization_schemas import (
    MintRecordOut,
    MintRequestIn,
)

router = APIRouter(prefix="/api/tokenization", tags=["IGLD Tokenization"])


@router.get("/mints", response_model=List[MintRecordOut])
async def list_mint_records(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    return await TokenizationController.list_mints(session, limit=limit)


@router.post("/mint", response_model=MintRecordOut)
async def mint_igld_against_bar(
    payload: MintRequestIn,
    treasury_admin: User = Depends(require_roles(RoleName.TREASURY_ADMIN)),
    session: AsyncSession = Depends(get_db_session),
):
    return await TokenizationController.mint(
        session, treasury_admin=treasury_admin, payload=payload
    )
