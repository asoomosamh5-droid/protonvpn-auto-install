"""Batch 85: minimal SMTP mailer (stdlib smtplib, offloaded to a thread).

Used for registration verification codes. Delivery is configured via
environment (SMTP_HOST/PORT/USERNAME/PASSWORD/FROM/TLS). When SMTP is
not configured, mail_configured() is False and registration falls
back to admin-approval-only (see app/api/v1/auth.py).
"""

import asyncio
import smtplib
from email.message import EmailMessage

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def mail_configured() -> bool:
    return bool(settings.smtp_host and (settings.smtp_from or settings.smtp_username))


def _send_sync(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_username
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
        if settings.smtp_tls:
            server.starttls()
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)


async def send_email(to: str, subject: str, body: str) -> bool:
    """Send one plain-text email. Returns False (never raises) when mail
    is unconfigured or delivery fails; callers decide the UX."""
    if not mail_configured():
        return False
    try:
        await asyncio.to_thread(_send_sync, to, subject, body)
        return True
    except Exception:
        logger.warning("verification email send failed", exc_info=True)
        return False
