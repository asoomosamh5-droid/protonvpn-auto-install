"""Batch 85 tests: chat fast-path (platform intents answer without
evidence fan-out; retrieval failures never break chat) and real-email
registration verification codes (request → verify → pending approval;
direct register blocked while SMTP is configured; legacy fallback
when SMTP is off). DB-backed like the rest of the suite."""

import re
import uuid

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import app.api.v1.ai as ai_module
import app.services.mailer as mailer
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, get_password_hash
from app.db.models import EmailVerificationCode, Role, User, UserRoleAssociation
from app.main import app

MARK = f"b85-{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def client():
    """One portal/loop for the whole module (like uvicorn in prod).

    A bare TestClient creates a fresh event loop per request; pooled
    asyncpg connections then belong to dead loops and the auth gate
    intermittently 503s (observed locally — a harness artifact, not
    app behavior). Boot-time seeds/scheduler are neutered for the
    fixture duration so lifespan stays inert.
    """
    import argus_import
    import seed_sources
    import app.services.scheduler as scheduler_mod

    saved = (seed_sources._seed_cameras, seed_sources._seed_managed_sources,
             argus_import.import_argus_cameras, scheduler_mod.start_scheduler)

    async def _noop(*a, **k):
        return 0

    seed_sources._seed_cameras = _noop
    seed_sources._seed_managed_sources = _noop
    argus_import.import_argus_cameras = _noop
    scheduler_mod.start_scheduler = lambda: None
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c
    finally:
        (seed_sources._seed_cameras, seed_sources._seed_managed_sources,
         argus_import.import_argus_cameras, scheduler_mod.start_scheduler) = saved


_sync_engine = None


def _sync_session():
    """Synchronous session via psycopg2 — independent of the app's
    async engine/loops, so test setup never poisons the pool."""
    global _sync_engine
    if _sync_engine is None:
        from sqlalchemy import create_engine

        _sync_engine = create_engine(settings.sync_database_url)
    from sqlalchemy.orm import sessionmaker

    return sessionmaker(bind=_sync_engine)()


def _make_user(email, *, superuser=False, role=None):
    s = _sync_session()
    try:
        u = User(email=email, hashed_password=get_password_hash("b85-pass-1234"),
                 is_active=True, account_status="active", is_superuser=superuser)
        s.add(u)
        s.flush()
        if role:
            r = s.execute(select(Role).where(Role.name == role)).scalar_one_or_none()
            if r is None:
                r = Role(name=role, description="b85 test role")
                s.add(r)
                s.flush()
            s.add(UserRoleAssociation(user_id=u.id, role_id=r.id))
        s.commit()
        return u.id
    finally:
        s.close()


def _delete_user(uid):
    s = _sync_session()
    try:
        s.execute(delete(User).where(User.id == uid))
        s.commit()
    finally:
        s.close()


def _headers(uid):
    return {"Authorization": f"Bearer {create_access_token({'sub': str(uid)})}"}


def _no_llm(monkeypatch):
    monkeypatch.setattr(settings, "ollama_enabled", False)
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_provider", "auto")


def test_chat_fastpath_greeting_and_counts(client, monkeypatch):
    _no_llm(monkeypatch)
    uid = _make_user(f"{MARK}-admin@example.com", superuser=True)
    try:
        r = client.post("/api/v1/ai/chat", headers=_headers(uid), json={"message": "مرحبا"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "ok" and d.get("platform_assistant") is True
        assert d.get("note") == "platform_assistant_fastpath"
        assert "عبّاد" in d["answer"]
        r = client.post("/api/v1/ai/chat", headers=_headers(uid),
                        json={"message": "كم مصدر أخبار لدى المنصة؟"})
        assert r.status_code == 200, r.text
        assert any(ch.isdigit() for ch in r.json()["answer"])
    finally:
        _delete_user(uid)


def test_chat_viewer_role_can_ask(client, monkeypatch):
    _no_llm(monkeypatch)
    uid = _make_user(f"{MARK}-viewer@example.com", role="VIEWER")
    try:
        r = client.post("/api/v1/ai/chat", headers=_headers(uid), json={"message": "hello"})
        assert r.status_code == 200, r.text
        assert "ABBAD INTEL" in r.json()["answer"]
    finally:
        _delete_user(uid)


def test_chat_survives_retrieval_failure(client, monkeypatch):
    _no_llm(monkeypatch)

    async def _boom(*a, **k):
        raise RuntimeError("simulated retrieval failure")

    monkeypatch.setattr(ai_module, "rag_chat", _boom)
    uid = _make_user(f"{MARK}-ragfail@example.com", superuser=True)
    try:
        # platform fast-path never touches retrieval
        r = client.post("/api/v1/ai/chat", headers=_headers(uid), json={"message": "مرحبا"})
        assert r.status_code == 200, r.text
        # free-form falls back to the platform assistant suggestions
        r = client.post("/api/v1/ai/chat", headers=_headers(uid),
                        json={"message": "سؤال حر عن شيء ما xyzqq"})
        assert r.status_code == 200, r.text
        assert r.json().get("answer")
    finally:
        _delete_user(uid)


def _mail_on(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "noreply@example.com")
    monkeypatch.setattr(settings, "smtp_password", "x")
    monkeypatch.setattr(settings, "smtp_from", "noreply@example.com")
    sent = []

    def _capture(to, subject, body):
        sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(mailer, "_send_sync", _capture)
    # deliverability DNS is exercised live in ops; in tests stub the
    # validator success path deterministically (disposable checks remain).
    import app.api.v1.auth as auth_module

    async def _ok(email):
        domain = email.rsplit("@", 1)[-1].strip().lower()
        if domain in auth_module._DISPOSABLE_EMAIL_DOMAINS:
            return "Disposable email addresses are not allowed — please use a real email address."
        return None

    monkeypatch.setattr(auth_module, "_validate_deliverable_email", _ok)
    return sent


def _cleanup_email(email):
    s = _sync_session()
    try:
        s.execute(delete(EmailVerificationCode).where(EmailVerificationCode.email == email))
        s.execute(delete(User).where(User.email == email))
        s.commit()
    finally:
        s.close()


def test_registration_code_flow(client, monkeypatch):
    sent = _mail_on(monkeypatch)
    email = f"{MARK}-new@example.com"
    try:
        r = client.get("/api/v1/auth/registration-policy")
        assert r.status_code == 200 and r.json()["verification_required"] is True
        # direct register refused while mail is configured
        r = client.post("/api/v1/auth/register",
                        json={"email": email, "password": "ProbePass1234!"})
        assert r.status_code == 400, r.text
        # disposable rejected at code request
        r = client.post("/api/v1/auth/register/request-code",
                        json={"email": f"{MARK}@mailinator.com"})
        assert r.status_code == 400, r.text
        # real code request
        r = client.post("/api/v1/auth/register/request-code", json={"email": email})
        assert r.status_code == 200 and r.json()["status"] == "code_sent", r.text
        assert len(sent) == 1 and sent[0]["to"] == email
        code = re.search(r"\b(\d{6})\b", sent[0]["body"]).group(1)
        # wrong code
        r = client.post("/api/v1/auth/register/verify",
                        json={"email": email, "code": "000000", "password": "ProbePass1234!"})
        assert r.status_code == 400, r.text
        # correct code -> pending account (admin approval still required)
        r = client.post("/api/v1/auth/register/verify",
                        json={"email": email, "code": code, "password": "ProbePass1234!",
                              "username": f"{MARK}u"})
        assert r.status_code == 201 and r.json()["account_status"] == "pending", r.text
        # code is single-use
        r = client.post("/api/v1/auth/register/verify",
                        json={"email": email, "code": code, "password": "ProbePass1234!"})
        assert r.status_code == 400, r.text
        # pending account still cannot log in
        r = client.post("/api/v1/auth/login",
                        json={"login_id": email, "password": "ProbePass1234!"})
        assert r.status_code in (401, 403), r.text
    finally:
        _cleanup_email(email)


def test_registration_legacy_when_mail_off(client, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_from", "")
    email = f"{MARK}-legacy@example.com"
    try:
        r = client.get("/api/v1/auth/registration-policy")
        assert r.json()["verification_required"] is False
        r = client.post("/api/v1/auth/register/request-code", json={"email": email})
        assert r.status_code == 200 and r.json()["status"] == "mail_not_configured"
        r = client.post("/api/v1/auth/register",
                        json={"email": email, "password": "ProbePass1234!"})
        assert r.status_code == 201 and r.json()["account_status"] == "pending", r.text
        # disposable still rejected on the legacy path
        r = client.post("/api/v1/auth/register",
                        json={"email": f"{MARK}@10minutemail.com", "password": "ProbePass1234!"})
        assert r.status_code == 400, r.text
    finally:
        _cleanup_email(email)
