"""Server-side refresh-token sessions (Redis).

Refresh tokens are JWTs carrying a ``jti`` claim. A token is only
accepted by ``POST /auth/refresh`` while its session key exists:

- ``refresh:{jti}``        -> user id (TTL = refresh-token lifetime)
- ``user_refresh:{user_id}`` -> set of live jtis for that user

Lifecycle:
- login registers a session; every refresh *rotates* it (the presented
  jti is deleted and a new pair issued), so a stolen token works at
  most until the legitimate client next refreshes;
- logout revokes the presented session;
- password change / completed reset / admin suspension revokes *all*
  sessions of the user.

Callers fail closed: if Redis is unreachable, ``/auth/refresh`` and
login cannot issue/rotate tokens (503) instead of falling back to
stateless, irrevocable tokens. Access tokens stay short-lived (30 min)
and are not individually revocable; account suspension still blocks
them immediately via the AuthGate user lookup.
"""

from app.core.config import settings
from app.core.logging import get_logger
from app.core.redis_client import get_redis

logger = get_logger(__name__)


def _ttl_seconds() -> int:
    return max(int(settings.refresh_token_expire_minutes) * 60, 60)


def _session_key(jti: str) -> str:
    return f"refresh:{jti}"


def _user_key(user_id: int) -> str:
    return f"user_refresh:{user_id}"


async def register_refresh_session(user_id: int, jti: str) -> None:
    client = await get_redis()
    ttl = _ttl_seconds()
    await client.set(_session_key(jti), str(user_id), ex=ttl)
    await client.sadd(_user_key(user_id), jti)
    await client.expire(_user_key(user_id), ttl)


async def is_refresh_session_valid(user_id: int, jti: str) -> bool:
    if not jti:
        return False
    client = await get_redis()
    owner = await client.get(_session_key(jti))
    return owner == str(user_id)


async def revoke_refresh_session(jti: str) -> None:
    if not jti:
        return
    client = await get_redis()
    owner = await client.get(_session_key(jti))
    await client.delete(_session_key(jti))
    if owner is not None:
        await client.srem(_user_key(int(owner)), jti)


async def revoke_all_refresh_sessions(user_id: int) -> int:
    client = await get_redis()
    jtis = await client.smembers(_user_key(user_id)) or set()
    revoked = 0
    for jti in jtis:
        await client.delete(_session_key(str(jti)))
        revoked += 1
    await client.delete(_user_key(user_id))
    logger.info("revoked %s refresh session(s) for user %s", revoked, user_id)
    return revoked
