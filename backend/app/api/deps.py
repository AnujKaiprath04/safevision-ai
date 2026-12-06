"""FastAPI dependencies: database handle, current user, role checks.

Usage in a route:

    @router.get("/users", dependencies=[Depends(require_roles(Role.ADMIN))])
"""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.database import get_db
from app.core.errors import AuthError, ForbiddenError
from app.core.security import decode_token
from app.models.common import parse_object_id
from app.models.user import Role

_bearer = HTTPBearer(auto_error=False)

Db = Annotated[AsyncDatabase, Depends(get_db)]


async def get_current_user(db: Db, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> dict[str, Any]:
    if creds is None or creds.scheme.lower() != "bearer":
        raise AuthError("Please sign in", code="not_authenticated")
    payload = decode_token(creds.credentials, "access")
    user = await db.users.find_one({"_id": parse_object_id(payload["sub"], "User")})
    if not user or not user.get("is_active", True):
        raise AuthError("Please sign in", code="not_authenticated")
    return user


CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[..., Coroutine[Any, Any, dict[str, Any]]]:
    """Dependency factory: allow the request only for the given roles."""
    allowed = {r.value for r in roles}

    async def checker(user: CurrentUser) -> dict[str, Any]:
        if user["role"] not in allowed:
            raise ForbiddenError("You don't have permission to do this")
        return user

    return checker


AdminUser = Annotated[dict[str, Any], Depends(require_roles(Role.ADMIN))]
