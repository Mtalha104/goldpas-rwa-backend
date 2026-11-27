"""Role-Based Access Control (RBAC) FastAPI dependencies."""

from typing import Callable

from fastapi import Depends

from backend.db.models import User
from backend.src.constants.enums import RoleName
from backend.src.errors.exceptions import AuthorizationError
from backend.src.middlewares.auth import get_current_user


def require_roles(*allowed_roles: RoleName) -> Callable:
    """Return a FastAPI dependency enforcing that the caller holds one of allowed_roles."""
    allowed_values = {r.value if isinstance(r, RoleName) else str(r) for r in allowed_roles}

    async def _guard(current_user: User = Depends(get_current_user)) -> User:
        user_role = current_user.role.name if current_user.role else None
        if user_role not in allowed_values:
            raise AuthorizationError(
                f"Role '{user_role}' is not authorized for this action. "
                f"Required: {', '.join(sorted(allowed_values))}"
            )
        return current_user

    return _guard
