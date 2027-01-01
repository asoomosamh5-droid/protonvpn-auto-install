import asyncio  # Batch 85
import hashlib  # Batch 85
import hmac  # Batch 85
import secrets  # Batch 85
from datetime import datetime, timedelta, timezone  # Batch 85: +timedelta
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field  # Batch 85: +EmailStr/Field
from sqlalchemy import func, or_, select

from app.api import deps
from app.api.deps import require_permission
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.redis_client import get_redis
from app.core.refresh_sessions import (
    is_refresh_session_valid,
    register_refresh_session,
    revoke_all_refresh_sessions,
    revoke_refresh_session,
)
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    create_password_reset_token,
    create_refresh_token,
    decode_token,
)
from app.db.models import (AuditLog, EmailVerificationCode, Role, User,  # Batch 85: +EmailVerificationCode
                           UserRoleAssociation)
from app.schemas.auth import (
    ChangePasswordRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    Token,
    UserCreate,
    UserLogin,
    UserRead,
)
from app.services.audit import log_action
from app.services.mailer import mail_configured, send_email  # Batch 85


logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])

VALID_ROLES = {"ADMIN", "ANALYST", "EDITOR", "VIEWER"}
VALID_STATUSES = {"pending", "active", "rejected", "suspended"}
# Pre-computed bcrypt hash used to equalize login timing for unknown users.
_DUMMY_HASH = get_password_hash("timing-equalization-dummy")
_LOCK_THRESHOLD = 10            # failed attempts ...
_LOCK_WINDOW_SECONDS = 900      # ... within 15 minutes -> locked out

# Batch 85: real-email verification codes for registration.
_CODE_TTL_SECONDS = 900          # codes live 15 minutes
_CODE_MAX_ATTEMPTS = 5           # wrong guesses before the code is burned
_DISPOSABLE_EMAIL_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamailblock.com",
    "10minutemail.com", "10minutemail.net", "tempmail.org", "temp-mail.org",
    "throwaway.email", "yopmail.com", "sharklasers.com", "grr.la",
    "dispostable.com", "fakeinbox.com", "mintemail.com", "mohmal.com",
    "maildrop.cc", "spamgourmet.com", "deadaddress.com", "nobulk.com",
    "mailnesia.com", "trashmail.com", "getnada.com", "crazymailing.com",
}


def _code_hash(email: str, code: str) -> str:
    return hashlib.sha256(f"{email.strip().lower()}:{code}".encode()).hexdigest()


async def _validate_deliverable_email(email: str) -> Optional[str]:
    """Batch 85: return an error detail or None when acceptable.
    Syntax is already enforced by EmailStr. Disposable domains are
    always rejected; deliverability (MX) is enforced when SMTP is
    configured (best-effort DNS otherwise, so the platform never
    hard-fails registrations on a DNS outage when mail is off)."""
    domain = email.rsplit("@", 1)[-1].strip().lower()
    if domain in _DISPOSABLE_EMAIL_DOMAINS:
        return "Disposable email addresses are not allowed — please use a real email address."
    if mail_configured():
        try:
            from email_validator import validate_email

            await asyncio.to_thread(validate_email, email, check_deliverability=True)
        except Exception:
            return "This email domain does not accept mail — please use a real email address."
    return None


async def _audit(session, user_id, action, resource_type=None, resource_id=None,
                 details=None, request: Request | None = None):
    await log_action(session, user_id=user_id, action=action,
                     resource_type=resource_type, resource_id=resource_id,
                     details=details or {},
                     ip_address=request.client.host if request and request.client else None,
                     user_agent=request.headers.get("user-agent") if request else None)


async def _role_names(session, user_id: int) -> list[str]:
    rows = (await session.execute(
        select(Role.name).join(UserRoleAssociation,
                               UserRoleAssociation.role_id == Role.id)
        .where(UserRoleAssociation.user_id == user_id))).scalars().all()
    return [r.upper() for r in rows]


def _status_of(user: User) -> str:
    return getattr(user, "account_status", None) or (
        "active" if user.is_active else "suspended")


def _user_read(user: User, roles: list[str]) -> UserRead:
    """Build the response explicitly: UserRead.roles would otherwise
    collide with the ORM `roles` relationship and trigger a lazy load
    during sync pydantic validation (MissingGreenlet in async code)."""
    return UserRead(
        id=user.id, email=user.email, username=user.username,
        full_name=user.full_name, is_active=user.is_active,
        is_superuser=user.is_superuser, account_status=_status_of(user),
        must_change_password=bool(getattr(user, "must_change_password", False)),
        roles=roles, last_login=user.last_login,
        avatar_url=user.avatar_url, created_at=user.created_at,
    )


async def _find_user(session, login_id: str) -> User | None:
    """Find by username (exact) or email (case-insensitive)."""
    ident = (login_id or "").strip()
    if not ident:
        return None
    return (await session.execute(select(User).where(or_(
        User.username == ident,
        func.lower(User.email) == ident.lower(),
    )))).scalars().first()


async def _lockout_key(user_id: int | None, login_id: str) -> str:
    return f"login_fail:{user_id if user_id else 'id:' + login_id.strip().lower()}"


async def _is_locked(key: str) -> bool:
    try:
        return int(await (await get_redis()).get(key) or 0) >= _LOCK_THRESHOLD
    except Exception:
        return False  # Redis outage must not lock everyone out (or in)


async def _record_failure(key: str) -> None:
    try:
        client = await get_redis()
        count = await client.incr(key)
        if count == 1:
            await client.expire(key, _LOCK_WINDOW_SECONDS)
    except Exception:
        pass


async def _clear_failures(key: str) -> None:
    try:
        await (await get_redis()).delete(key)
    except Exception:
        pass


async def _issue_token_pair(user_id: int) -> tuple[str, str]:
    """Issue an access+refresh pair and register the refresh session.

    Fails closed: if the session cannot be recorded in Redis the caller
    gets a 503 instead of an irrevocable stateless refresh token.
    """
    refresh_token = create_refresh_token({"sub": str(user_id)})
    decoded = decode_token(refresh_token) or {}
    jti = decoded.get("jti")
    if not jti:  # pragma: no cover - create_refresh_token always sets jti
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Authentication unavailable")
    try:
        await register_refresh_session(user_id, jti)
    except Exception:
        logger.exception("refresh session registration failed user_id=%s", user_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Authentication unavailable")
    access_token = create_access_token({"sub": str(user_id)})
    return access_token, refresh_token


async def _revoke_all_best_effort(user_id: int) -> None:
    """Best-effort mass revocation after a credential change: the DB
    change is already committed, so a Redis outage must not turn the
    request into an error — but it is logged loudly."""
    try:
        await revoke_all_refresh_sessions(user_id)
    except Exception:
        logger.exception("refresh session revocation failed user_id=%s", user_id)


class RegisterCodeRequest(BaseModel):
    email: EmailStr


class RegisterVerifyRequest(UserCreate):
    code: str = Field(..., min_length=4, max_length=12)


@router.get("/registration-policy")
async def registration_policy():
    """Batch 85: public — whether email verification codes are required
    (SMTP configured). The register page adapts its two-step flow."""
    configured = mail_configured()
    return {"verification_required": configured, "mail_configured": configured}


@router.post("/register/request-code")
async def register_request_code(payload: RegisterCodeRequest, request: Request):
    """Batch 85: email a 6-digit verification code to a real address.
    Generic-ish responses avoid account enumeration beyond what the
    legacy register endpoint already reveals (409)."""
    email = str(payload.email).strip().lower()
    err = await _validate_deliverable_email(email)
    if err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
    if not mail_configured():
        return {"status": "mail_not_configured", "verification_required": False,
                "mail_configured": False}
    async with AsyncSessionLocal() as session:
        existing = await session.execute(select(User).where(User.email == email))
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )
        code = f"{secrets.randbelow(1_000_000):06d}"
        expires = datetime.now(timezone.utc) + timedelta(seconds=_CODE_TTL_SECONDS)
        row = (await session.execute(select(EmailVerificationCode).where(
            EmailVerificationCode.email == email))).scalar_one_or_none()
        if row is None:
            row = EmailVerificationCode(email=email, code_hash=_code_hash(email, code),
                                        expires_at=expires, attempts=0)
            session.add(row)
        else:
            row.code_hash = _code_hash(email, code)
            row.expires_at = expires
            row.attempts = 0
        await _audit(session, None, "auth.register_code_requested", "user", None,
                     {"email": email}, request)
        await session.commit()
    sent = await send_email(
        email,
        "رمز التحقق — عبّاد إنتل | Verification code — ABBAD INTEL",
        f"رمز التحقق الخاص بك هو: {code}\nصالح لمدة 15 دقيقة. لا تشاركه مع أحد.\n\n"
        f"Your verification code is: {code}\nValid for 15 minutes. Do not share it.",
    )
    if not sent:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Could not send the verification email — try again later.")
    return {"status": "code_sent", "verification_required": True,
            "mail_configured": True, "expires_in_seconds": _CODE_TTL_SECONDS}


@router.post("/register/verify", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register_verify(payload: RegisterVerifyRequest, request: Request):
    """Batch 85: consume the emailed code, then create the account in
    PENDING APPROVAL (admin approval still gates first login)."""
    if not mail_configured():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Email verification is not enabled on this server.")
    email = str(payload.email).strip().lower()
    err = await _validate_deliverable_email(email)
    if err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
    async with AsyncSessionLocal() as session:
        row = (await session.execute(select(EmailVerificationCode).where(
            EmailVerificationCode.email == email))).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if row is None or row.expires_at < now:
            if row is not None:
                await session.delete(row)
                await session.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Invalid or expired verification code — request a new one.")
        if not hmac.compare_digest(row.code_hash, _code_hash(email, payload.code.strip())):
            row.attempts += 1
            if row.attempts >= _CODE_MAX_ATTEMPTS:
                await session.delete(row)
                await session.commit()
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                    detail="Too many wrong attempts — request a new code.")
            await session.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Invalid verification code.")
        await session.delete(row)
        user = await _create_pending_user(session, payload, request)
        await session.commit()
        await session.refresh(user)
        return _user_read(user, await _role_names(session, user.id))


async def _create_pending_user(session, user_in: UserCreate, request: Request) -> User:
    """Batch 85: shared pending-account creation (legacy register +
    verified-code register). Caller owns commit/rollback."""
    existing = await session.execute(select(User).where(User.email == user_in.email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    if user_in.username:
        dup = await session.execute(select(User).where(User.username == user_in.username))
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this username already exists",
            )
    user = User(
        email=user_in.email,
        username=user_in.username,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
        account_status="pending",
        is_active=False,
    )
    session.add(user)
    await session.flush()
    role = (await session.execute(select(Role).where(
        Role.name == "VIEWER"))).scalar_one_or_none()
    if role is not None:
        session.add(UserRoleAssociation(user_id=user.id, role_id=role.id,
                                        is_primary=True))
    await _audit(session, user.id, "auth.register", "user", user.id,
                 {"email": user_in.email, "username": user_in.username,
                  "status": "pending"}, request)
    return user


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate, request: Request):
    """Part 22 + Batch 85: public registration lands in PENDING APPROVAL
    with the least-privilege VIEWER role; it cannot log in until an
    admin approves. When SMTP is configured, direct registration is
    refused — the emailed-code flow (/register/request-code +
    /register/verify) must be used so only real inboxes sign up."""
    if mail_configured():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Email verification required — request a verification code first.")
    async with AsyncSessionLocal() as session:
        err = await _validate_deliverable_email(str(user_in.email))
        if err:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
        user = await _create_pending_user(session, user_in, request)
        await session.commit()
        await session.refresh(user)
        return _user_read(user, await _role_names(session, user.id))


@router.post("/login", response_model=Token)
async def login(user_in: UserLogin, request: Request):
    login_id = user_in.login_id
    async with AsyncSessionLocal() as session:
        user = await _find_user(session, login_id)
        key = await _lockout_key(user.id if user else None, login_id)
        if await _is_locked(key):
            await _audit(session, user.id if user else None, "auth.login_locked",
                         "user", user.id if user else None,
                         {"reason": "too_many_failures"}, request)
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
            )
        # Always run a bcrypt verify (dummy hash for unknown users) so the
        # response time does not reveal whether the account exists.
        ok = verify_password(user_in.password,
                             user.hashed_password if user else _DUMMY_HASH)
        if not user or not ok:
            await _record_failure(key)
            await _audit(session, user.id if user else None, "auth.login_failed",
                         "user", user.id if user else None,
                         {"reason": "invalid_credentials"}, request)
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username/email or password",
            )
        account_status = _status_of(user)
        if account_status != "active" or not user.is_active:
            detail = {
                "pending": "Account pending admin approval",
                "rejected": "Account registration rejected",
                "suspended": "Account suspended",
            }.get(account_status, "Inactive account")
            await _audit(session, user.id, "auth.login_failed", "user", user.id,
                         {"reason": f"account_{account_status}"}, request)
            await session.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
        await _clear_failures(key)
        user.last_login = datetime.now(timezone.utc)
        await _audit(session, user.id, "auth.login_success", "user", user.id, {}, request)
        await session.commit()
        user_id = user.id
        must_change = bool(getattr(user, "must_change_password", False))

    access_token, refresh_token = await _issue_token_pair(user_id)
    return Token(access_token=access_token, refresh_token=refresh_token,
                 must_change_password=must_change, account_status="active")


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/refresh", response_model=Token)
async def refresh(payload: RefreshRequest, request: Request):
    decoded = decode_token(payload.refresh_token)
    if decoded is None or decoded.get("type") != "refresh":
        async with AsyncSessionLocal() as session:
            await _audit(session, None, "auth.refresh_failed", "user", None,
                         {"reason": "invalid_token"}, request)
            await session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid refresh token",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid refresh token")
    # Legacy tokens issued before server-side sessions existed carry no
    # jti; reject them so every live session is revocable (one re-login).
    jti = decoded.get("jti")
    if not jti:
        async with AsyncSessionLocal() as session:
            await _audit(session, user_id, "auth.refresh_failed", "user", user_id,
                         {"reason": "legacy_token_without_session"}, request)
            await session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid refresh token")
    async with AsyncSessionLocal() as session:
        user = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
        if user is None or _status_of(user) != "active" or not user.is_active:
            await _audit(session, user_id, "auth.refresh_failed", "user", user_id,
                         {"reason": "inactive_or_missing"}, request)
            await session.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Invalid refresh token")
        must_change = bool(getattr(user, "must_change_password", False))
    # One-time rotation: the presented session must exist server-side
    # and is consumed before the replacement pair is issued. A reused
    # (already rotated/revoked) token fails here.
    try:
        session_valid = await is_refresh_session_valid(user_id, jti)
    except Exception:
        logger.exception("refresh session lookup failed user_id=%s", user_id)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Authentication unavailable")
    if not session_valid:
        async with AsyncSessionLocal() as session:
            await _audit(session, user_id, "auth.refresh_failed", "user", user_id,
                         {"reason": "revoked_or_unknown_session"}, request)
            await session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid refresh token")
    try:
        await revoke_refresh_session(jti)
    except Exception:
        logger.exception("refresh session consumption failed user_id=%s", user_id)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Authentication unavailable")
    access_token, refresh_token = await _issue_token_pair(user_id)
    async with AsyncSessionLocal() as session:
        await _audit(session, user_id, "auth.refresh", "user", user_id, {}, request)
        await session.commit()
    return Token(access_token=access_token,
                 refresh_token=refresh_token,
                 must_change_password=must_change, account_status="active")


@router.post("/logout")
async def logout(request: Request,
                 current_user: User = Depends(deps.get_current_user),
                 payload: Optional[RefreshRequest] = Body(default=None)):
    """Revoke the presented refresh session (if any) server-side, audit,
    and let the client discard its tokens. The short-lived access token
    itself expires within its TTL regardless. The body is optional for
    backward compatibility with clients that logout without one."""
    if payload and payload.refresh_token:
        decoded = decode_token(payload.refresh_token)
        if decoded and decoded.get("type") == "refresh":
            try:
                presented_user = int(decoded.get("sub"))
            except (TypeError, ValueError):
                presented_user = None
            jti = decoded.get("jti")
            # Only ever revoke the caller's own session.
            if jti and presented_user == current_user.id:
                try:
                    await revoke_refresh_session(jti)
                except Exception:
                    logger.exception("refresh session revocation on logout failed user_id=%s",
                                     current_user.id)
    async with AsyncSessionLocal() as session:
        await _audit(session, current_user.id, "auth.logout", "user",
                     current_user.id, {}, request)
        await session.commit()
    return {"ok": True}


@router.post("/change-password")
async def change_password(payload: ChangePasswordRequest, request: Request,
                          current_user: User = Depends(deps.get_current_user)):
    async with AsyncSessionLocal() as session:
        user = (await session.execute(select(User).where(
            User.id == current_user.id))).scalar_one_or_none()
        if user is None or not verify_password(payload.current_password,
                                               user.hashed_password):
            await _audit(session, current_user.id, "auth.password_change_failed",
                         "user", current_user.id, {"reason": "wrong_current"}, request)
            await session.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Current password is incorrect")
        user.hashed_password = get_password_hash(payload.new_password)
        user.must_change_password = False
        await _audit(session, user.id, "auth.password_changed", "user", user.id, {}, request)
        await session.commit()
    # Every other session dies with the credential change; the caller
    # receives a fresh pair so it stays logged in (frontend stores it).
    await _revoke_all_best_effort(current_user.id)
    access_token, refresh_token = await _issue_token_pair(current_user.id)
    return Token(access_token=access_token, refresh_token=refresh_token,
                 must_change_password=False, account_status="active")


@router.post("/password-reset/request")
async def password_reset_request(payload: PasswordResetRequest, request: Request):
    """Always generic 200 (no enumeration). Delivery is via an
    admin-issued token (User Management) because no SMTP is configured;
    the request itself is audit-logged for follow-up."""
    async with AsyncSessionLocal() as session:
        user = await _find_user(session, payload.login_id)
        await _audit(session, user.id if user else None,
                     "auth.password_reset_requested", "user",
                     user.id if user else None, {}, request)
        await session.commit()
    return {"ok": True,
            "message": "If the account exists, an administrator can issue a reset token from User Management."}


@router.post("/password-reset/confirm")
async def password_reset_confirm(payload: PasswordResetConfirm, request: Request):
    decoded = decode_token(payload.token)
    if decoded is None or decoded.get("type") != "password_reset":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid or expired reset token")
    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid or expired reset token")
    async with AsyncSessionLocal() as session:
        user = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
        if user is None or _status_of(user) != "active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Account is not active")
        user.hashed_password = get_password_hash(payload.new_password)
        user.must_change_password = False
        await _audit(session, user.id, "auth.password_reset_completed", "user",
                     user.id, {}, request)
        await session.commit()
    # A password reset must kill every session issued under the old
    # credential, including any held by an attacker.
    await _revoke_all_best_effort(user_id)
    return {"ok": True}


@router.get("/me", response_model=UserRead)
async def read_current_user(current_user: User = Depends(deps.get_current_user)):
    async with AsyncSessionLocal() as session:
        roles = await _role_names(session, current_user.id)
        if current_user.is_superuser and "ADMIN" not in roles:
            roles.append("ADMIN")
        return _user_read(current_user, roles)


# ---------------- admin: user & role management ----------------

class AdminUserUpdate(BaseModel):
    is_active: Optional[bool] = None
    roles: Optional[list[str]] = None
    account_status: Optional[str] = None


@router.get("/users")
async def list_users(request: Request,
                     admin: User = Depends(require_permission("users:manage")),
                     page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
                     q: Optional[str] = None,
                     account_status: Optional[str] = None):
    async with AsyncSessionLocal() as session:
        stmt = select(User)
        count_stmt = select(func.count()).select_from(User)
        conditions = []
        if q:
            like = f"%{q.strip()}%"
            conditions.append(or_(User.email.ilike(like), User.username.ilike(like),
                                  User.full_name.ilike(like)))
        if account_status:
            conditions.append(User.account_status == account_status)
        for cond in conditions:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)
        total = (await session.execute(count_stmt)).scalar_one()
        users = (await session.execute(stmt.order_by(User.id)
                                       .offset((page - 1) * size).limit(size))).scalars().all()
        out = []
        for u in users:
            out.append({
                "id": u.id, "email": u.email, "username": u.username,
                "full_name": u.full_name,
                "is_active": u.is_active, "is_superuser": u.is_superuser,
                "account_status": _status_of(u),
                "must_change_password": bool(getattr(u, "must_change_password", False)),
                "roles": await _role_names(session, u.id),
                "last_login": u.last_login, "created_at": u.created_at,
            })
        return {"items": out, "total": total, "page": page, "size": size}


@router.patch("/users/{user_id}")
async def update_user(user_id: int, payload: AdminUserUpdate, request: Request,
                      admin: User = Depends(require_permission("users:manage"))):
    async with AsyncSessionLocal() as session:
        target = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
        if not target:
            raise HTTPException(404, "user not found")
        changes: dict = {}
        new_status = payload.account_status
        if payload.is_active is not None and new_status is None:
            new_status = "active" if payload.is_active else "suspended"
        if new_status is not None and new_status != _status_of(target):
            if new_status not in VALID_STATUSES:
                raise HTTPException(422, f"Unknown account status: {new_status}")
            if user_id == admin.id and new_status != "active":
                raise HTTPException(422, "You cannot suspend/reject your own account")
            target.account_status = new_status
            target.is_active = new_status == "active"
            changes["account_status"] = new_status
        if payload.roles is not None:
            wanted = {r.upper() for r in payload.roles}
            unknown = wanted - VALID_ROLES
            if unknown:
                raise HTTPException(422, f"Unknown roles: {sorted(unknown)}")
            current = set(await _role_names(session, user_id))
            if target.is_superuser:
                current.add("ADMIN")
            if user_id == admin.id and "ADMIN" not in wanted and (
                    "ADMIN" in current or target.is_superuser):
                raise HTTPException(422, "You cannot remove your own ADMIN role")
            for name in wanted:
                role = (await session.execute(select(Role).where(
                    Role.name == name))).scalar_one_or_none()
                if role is None:
                    raise HTTPException(422, f"Role {name} is not seeded; run seed_data.py first")
                exists = (await session.execute(select(UserRoleAssociation).where(
                    UserRoleAssociation.user_id == user_id,
                    UserRoleAssociation.role_id == role.id))).scalar_one_or_none()
                if not exists:
                    session.add(UserRoleAssociation(user_id=user_id, role_id=role.id))
            await session.execute(
                UserRoleAssociation.__table__.delete().where(
                    UserRoleAssociation.user_id == user_id,
                    UserRoleAssociation.role_id.notin_(
                        select(Role.id).where(Role.name.in_(list(wanted)) if wanted else [ -1 ]))))
            target.is_superuser = "ADMIN" in wanted
            changes["roles"] = sorted(wanted)
        if changes:
            await _audit(session, admin.id, "user.update", "user", user_id, changes, request)
            await session.commit()
            # Suspension/rejection/deactivation kills every live session
            # immediately instead of waiting for refresh-token expiry.
            if _status_of(target) != "active" or not target.is_active:
                await _revoke_all_best_effort(user_id)
        return {"id": user_id, "is_active": target.is_active,
                "is_superuser": target.is_superuser,
                "account_status": _status_of(target),
                "roles": await _role_names(session, user_id) if payload.roles is not None else None}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, request: Request,
                      admin: User = Depends(require_permission("users:manage"))):
    """Hard delete only when the audit trail does not reference the user;
    otherwise refuse (protect audit attribution) and suggest suspension."""
    async with AsyncSessionLocal() as session:
        target = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
        if not target:
            raise HTTPException(404, "user not found")
        if user_id == admin.id:
            raise HTTPException(422, "You cannot delete your own account")
        audit_rows = (await session.execute(select(func.count()).select_from(AuditLog)
                                            .where(AuditLog.user_id == user_id))).scalar_one()
        if audit_rows:
            raise HTTPException(
                409, "User has audit history and cannot be deleted; suspend the account instead")
        await _audit(session, admin.id, "user.delete", "user", user_id,
                     {"email": target.email, "username": target.username}, request)
        await session.delete(target)
        try:
            await session.commit()
        except Exception:
            await session.rollback()
            raise HTTPException(409, "User is referenced by other records; suspend instead")
    await _revoke_all_best_effort(user_id)
    return {"id": user_id, "deleted": True}


@router.post("/users/{user_id}/password-reset-token")
async def issue_reset_token(user_id: int, request: Request,
                             admin: User = Depends(require_permission("users:manage"))):
    """Admin-issued reset token (30 min), returned once to the admin for
    out-of-band delivery — the local substitute for email delivery."""
    async with AsyncSessionLocal() as session:
        target = (await session.execute(select(User).where(
            User.id == user_id))).scalar_one_or_none()
        if not target:
            raise HTTPException(404, "user not found")
        await _audit(session, admin.id, "user.password_reset_issued", "user",
                     user_id, {}, request)
        await session.commit()
    return {"token": create_password_reset_token({"sub": str(user_id)}),
            "expires_in_minutes": 30}


@router.get("/audit-logs")
async def list_audit_logs(admin: User = Depends(require_permission("audit:read")),
                          page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
                          action: Optional[str] = None):
    async with AsyncSessionLocal() as session:
        stmt = select(AuditLog)
        count_stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action[:100])
            count_stmt = count_stmt.where(AuditLog.action == action[:100])
        total = (await session.execute(count_stmt)).scalar_one()
        rows = (await session.execute(stmt.order_by(AuditLog.created_at.desc())
                                      .offset((page - 1) * size).limit(size))).scalars().all()
        return {"items": [{
            "id": r.id, "user_id": r.user_id, "action": r.action,
            "resource_type": r.resource_type, "resource_id": r.resource_id,
            "details": r.details, "ip_address": r.ip_address,
            "created_at": r.created_at,
        } for r in rows], "total": total, "page": page, "size": size}
