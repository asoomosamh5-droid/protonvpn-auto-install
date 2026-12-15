"""Part 22 bootstrap admin (idempotent, env-only secrets).

Creates (or promotes) the initial administrator account:

    INITIAL_ADMIN_USERNAME   login name (default: john123)
    INITIAL_ADMIN_PASSWORD   required; never accepted from argv/defaults
    INITIAL_ADMIN_EMAIL      optional; default <username>@abbad.intel
                             (.local/.example special-use domains are
                             rejected by EmailStr; .intel is accepted and
                             clearly an internal placeholder — no mail is
                             ever sent to it, there is no SMTP)
    INITIAL_ADMIN_FULL_NAME  optional display name

The account is created active + superuser with the ADMIN role and
must_change_password=true so the first login forces rotation. Re-running
never overwrites an existing password — it only ensures the flags/role.

Run inside the backend container (DB is network-internal):
    docker compose -f docker-compose.local-prod.yml exec backend \
        python bootstrap_admin.py
"""
import asyncio
import os
import sys

from sqlalchemy import func, or_, select

from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.db.models import Role, User, UserRoleAssociation


async def _ensure_admin_role(session) -> Role:
    role = (await session.execute(select(Role).where(
        Role.name == "ADMIN"))).scalar_one_or_none()
    if role is None:
        role = Role(name="ADMIN",
                    description="Full platform administrator (Part 22 bootstrap)")
        session.add(role)
        await session.flush()
    return role


async def main() -> int:
    username = (os.environ.get("INITIAL_ADMIN_USERNAME") or "john123").strip()
    password = os.environ.get("INITIAL_ADMIN_PASSWORD") or ""
    email = (os.environ.get("INITIAL_ADMIN_EMAIL")
             or f"{username}@abbad.intel").strip().lower()
    full_name = (os.environ.get("INITIAL_ADMIN_FULL_NAME") or "").strip() or None
    if not username:
        print("INITIAL_ADMIN_USERNAME is empty; refusing to proceed.", file=sys.stderr)
        return 2
    if len(password) < 10:
        print("INITIAL_ADMIN_PASSWORD must be set (min 10 chars); refusing "
              "to create a weakly-passworded admin.", file=sys.stderr)
        return 2

    async with AsyncSessionLocal() as session:
        user = (await session.execute(select(User).where(or_(
            User.username == username,
            func.lower(User.email) == email,
        )))).scalars().first()
        role = await _ensure_admin_role(session)
        if user is None:
            user = User(
                email=email,
                username=username,
                full_name=full_name,
                hashed_password=get_password_hash(password),
                is_active=True,
                is_superuser=True,
                account_status="active",
                must_change_password=True,
            )
            session.add(user)
            await session.flush()
            session.add(UserRoleAssociation(user_id=user.id, role_id=role.id,
                                            is_primary=True))
            await session.commit()
            print(f"Bootstrap admin created: username={username} id={user.id} "
                  "(must_change_password=true)")
        else:
            changed = []
            if not user.is_superuser:
                user.is_superuser = True
                changed.append("is_superuser")
            if not user.is_active or (user.account_status or "") != "active":
                user.is_active = True
                user.account_status = "active"
                changed.append("activated")
            if user.username is None:
                user.username = username
                changed.append("username")
            assoc = (await session.execute(select(UserRoleAssociation).where(
                UserRoleAssociation.user_id == user.id,
                UserRoleAssociation.role_id == role.id))).scalar_one_or_none()
            if assoc is None:
                session.add(UserRoleAssociation(user_id=user.id, role_id=role.id,
                                                is_primary=True))
                changed.append("role")
            await session.commit()
            print(f"Bootstrap admin already exists: username={username} "
                  f"id={user.id} updated={changed or 'none'} "
                  "(password left unchanged)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
