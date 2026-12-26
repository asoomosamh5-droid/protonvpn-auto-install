from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import decode_token
from app.db.models import Role, User, UserRoleAssociation
from app.schemas.auth import TokenPayload


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        raise credentials_exception

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise credentials_exception

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise credentials_exception
        # Part 22 account lifecycle: only approved+active accounts may use
        # the platform (checked on EVERY request, so suspending/rejecting
        # an account kills its outstanding access tokens immediately).
        account_status = getattr(user, "account_status", None) or (
            "active" if user.is_active else "suspended")
        if account_status != "active" or not user.is_active:
            detail = {
                "pending": "Account pending admin approval",
                "rejected": "Account registration rejected",
                "suspended": "Account suspended",
            }.get(account_status, "Account not active")
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
        return user


async def get_current_superuser(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges",
        )
    return current_user


# ---------------- Phase 7 RBAC ----------------
# Code-defined permission map (single source of truth for enforcement);
# mirrors the DB-seeded roles in seed_data.py and extends them with
# Phase 6 personal features. DB role rows decide which roles a user
# actually has; enforcement never relies on the frontend hiding UI.

# Read permissions are granted to every role: they formalize the access
# all approved accounts already had through AuthGateMiddleware alone, so
# enforcement no longer depends on the middleware never exempting a path
# by mistake. Router-level dependencies (see the v1 routers) require
# them; write operations still require their narrower mutate perms.
_READ_PERMS = {
    "news:read", "events:read", "entities:read", "media:read",
    "social:read", "map:read", "stats:read", "ai:read",
    "sources:read", "reports:read", "meta:read",
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "ADMIN": {
        "users:manage", "audit:read", "settings:manage",
        "sources:mutate", "collect:trigger", "events:review", "ai:use",
        "media:create", "cameras:mutate", "cameras:read",
        "satellites:mutate", "satellites:read",
        "json-sources:read", "json-sources:mutate",
        "json-sources:test", "json-sources:preview",
    } | _READ_PERMS,
    "EDITOR": {
        "sources:mutate", "events:review", "ai:use", "media:create",
        "collect:trigger", "cameras:read",
        "satellites:read",
        "json-sources:read", "json-sources:mutate",
        "json-sources:test", "json-sources:preview",
    } | _READ_PERMS,
    "ANALYST": {
        "events:review", "ai:use", "collect:trigger",
        "json-sources:read", "cameras:read",
    } | _READ_PERMS,
    "VIEWER": {
        "json-sources:read", "cameras:read",
    } | _READ_PERMS,
}

# Personal features (own alerts/reports/notifications/monitoring rules)
# only require authentication + ownership checks in the handlers.
PERSONAL_FEATURES: dict[str, set[str]] = {
    role: set() for role in ROLE_PERMISSIONS
}


async def get_effective_roles(user: User) -> set[str]:
    """ADMIN if superuser; else DB-assigned roles (upper-cased).

    Fail-closed: an account with no assigned roles gets an empty set
    (authenticated personal features only, no permissions). The former
    legacy fallback to ANALYST silently escalated every role-less
    account — e.g. one approved before the VIEWER role was seeded —
    to events:review / ai:use / collect:trigger. Deployments must
    assign roles explicitly (registration assigns VIEWER when seeded).
    """
    if user.is_superuser:
        return {"ADMIN"}
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(Role.name).join(UserRoleAssociation,
                                   UserRoleAssociation.role_id == Role.id)
            .where(UserRoleAssociation.user_id == user.id))).scalars().all()
    roles = {r.upper() for r in rows if r}
    return roles


async def has_permission(user: User, permission: str) -> bool:
    roles = await get_effective_roles(user)
    return any(permission in ROLE_PERMISSIONS.get(r, set()) for r in roles)


def require_permission(permission: str):
    """Dependency factory: 403 (audited) when the caller lacks permission."""
    async def _dep(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if not await has_permission(current_user, permission):
            try:
                from app.services.audit import log_action
                async with AsyncSessionLocal() as session:
                    await log_action(session, user_id=current_user.id,
                                     action="auth.permission_denied",
                                     details={"permission": permission})
                    await session.commit()
            except Exception:
                pass  # audit failure must not mask the 403
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user
    return _dep
