"""Account e-mails (password reset, e-mail verification).

Tokens: 256-bit random, stored only as SHA-256, single use, one live token per account and purpose
(issuing a new one revokes the older links), 1 h for reset and 24 h for verification, and at most
one new e-mail per account and purpose per minute. The token travels in the URL *fragment*
(`#token=`), so it never reaches web-server or proxy request logs.

Delivery runs after the HTTP response (FastAPI background task), so a request for an existing
account takes as long as one for an unknown address. Providers, in order: Brevo HTTPS API, Resend
HTTPS API, SMTP (not usable on Render Free, which blocks SMTP ports), and a local file outbox in
development. Every attempt is recorded for the account (`audit_logs`: `email.<purpose>.sent` with
the provider message id, or `email.<purpose>.failed` with the error class) and failures are logged
as `email_delivery_failed`. Tokens and e-mail addresses never appear in logs or API responses.
"""

from __future__ import annotations

import json
import logging
import secrets
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import httpx
from sqlalchemy import delete, select

from app.auth.security import digest
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import AuditLog, AuthToken
from app.services.email_templates import Email, render

logger = logging.getLogger("scholarai")
TOKEN_HOURS = {"reset": 1, "verify": 24}
ROUTES = {"reset": "reset-password", "verify": "verify-email"}
COOLDOWN = timedelta(seconds=60)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
RESEND_URL = "https://api.resend.com/emails"


class DeliveryError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def provider() -> str | None:
    if settings.brevo_api_key:
        return "brevo"
    if settings.resend_api_key:
        return "resend"
    if settings.smtp_host:
        return "smtp"
    if settings.environment != "production":
        return "outbox"
    return None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def issue_token(db, user, purpose: str) -> str | None:
    """A new single-use token (older ones for the purpose are revoked), or None in the cooldown."""
    now = datetime.now(timezone.utc)
    latest = db.scalar(
        select(AuthToken.created_at)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == purpose)
        .order_by(AuthToken.created_at.desc())
        .limit(1)
    )
    if latest is not None and _aware(latest) > now - COOLDOWN:
        return None
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose))
    token = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=digest(token),
            purpose=purpose,
            created_at=now,
            expires_at=now + timedelta(hours=TOKEN_HOURS[purpose]),
        )
    )
    db.commit()
    return token


def link(purpose: str, token: str) -> str:
    return f"{settings.app_url.rstrip('/')}/{ROUTES[purpose]}#token={token}"


def _sender() -> tuple[str, str]:
    return settings.mail_from_name, settings.mail_from_email or settings.smtp_from


def _error_code(response: httpx.Response) -> str:
    # the provider's error code only; the body may echo the recipient address
    try:
        data = response.json()
    except ValueError:
        return ""
    return str(data.get("code") or data.get("name") or "") if isinstance(data, dict) else ""


def _post(url: str, headers: dict, body: dict) -> dict:
    """HTTPS API call with one retry for network errors, 429 and 5xx."""
    for attempt in (1, 2):
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=15)
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise DeliveryError(f"network:{type(exc).__name__}") from None
        else:
            if response.status_code < 300:
                return response.json() if response.content else {}
            retryable = response.status_code == 429 or response.status_code >= 500
            if not retryable or attempt == 2:
                raise DeliveryError(f"http_{response.status_code}:{_error_code(response)}"[:90])
        time.sleep(1.5)
    raise DeliveryError("unreachable")


def _send(kind: str, to: str, name: str, message: Email) -> str:
    sender_name, sender_email = _sender()
    if kind == "brevo":
        body = {
            "sender": {"name": sender_name, "email": sender_email},
            "to": [{"email": to, "name": name or to}],
            "subject": message.subject,
            "htmlContent": message.html,
            "textContent": message.text,
            "tags": ["account-security"],
        }
        if settings.mail_reply_to:
            body["replyTo"] = {"email": settings.mail_reply_to}
        headers = {"api-key": settings.brevo_api_key, "accept": "application/json"}
        return str(_post(BREVO_URL, headers, body).get("messageId", ""))
    if kind == "resend":
        body = {
            "from": f"{sender_name} <{sender_email}>",
            "to": [to],
            "subject": message.subject,
            "html": message.html,
            "text": message.text,
        }
        headers = {"Authorization": f"Bearer {settings.resend_api_key}"}
        return str(_post(RESEND_URL, headers, body).get("id", ""))
    if kind == "smtp":
        mail = EmailMessage()
        mail["Subject"], mail["From"], mail["To"] = message.subject, sender_email, to
        mail.set_content(message.text)
        mail.add_alternative(message.html, subtype="html")
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                client.starttls()
                if settings.smtp_user:
                    client.login(settings.smtp_user, settings.smtp_password)
                client.send_message(mail)
        except (OSError, smtplib.SMTPException) as exc:
            raise DeliveryError(f"smtp:{type(exc).__name__}") from None
        return ""
    if kind == "outbox":  # development only: inspect links without a provider
        directory = Path(".data/mail")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / f"{secrets.token_hex(12)}.json"
        url = next(w for w in message.text.split() if "#token=" in w)
        path.write_text(json.dumps({"to": to, "subject": message.subject, "url": url}))
        path.chmod(0o600)
        return path.name
    raise DeliveryError("not_configured")


def deliver(user_id: str, to: str, name: str, purpose: str, token: str) -> bool:
    """Send one account e-mail and record the outcome. Never raises."""
    kind = provider()
    message = render(purpose, name, link(purpose, token), TOKEN_HOURS[purpose], settings.app_url)
    try:
        reference, outcome = _send(kind or "", to, name, message), "sent"
    except DeliveryError as exc:
        reference, outcome = exc.code, "failed"
    except Exception as exc:  # noqa: BLE001 - a mail problem must never break sign-up or reset
        reference, outcome = f"error:{type(exc).__name__}", "failed"
    event = {
        "event": "email_delivery" if outcome == "sent" else "email_delivery_failed",
        "purpose": purpose,
        "provider": kind or "none",
        "user_id": user_id,
        "result": reference[:100],
    }
    (logger.info if outcome == "sent" else logger.error)(json.dumps(event))
    try:
        with SessionLocal() as db:
            db.add(
                AuditLog(
                    user_id=user_id,
                    action=f"email.{purpose}.{outcome}",
                    resource_id=(reference or kind or "none")[:100],
                )
            )
            db.commit()
    except Exception as exc:  # noqa: BLE001 - recording must not hide the delivery result
        logger.error(json.dumps({"event": "email_audit_failed", "error": type(exc).__name__}))
    return outcome == "sent"


def schedule(background, db, user, purpose: str) -> bool:
    """Issue a token and queue the e-mail after the response. False during the cooldown."""
    token = issue_token(db, user, purpose)
    if token is None:
        return False
    background.add_task(deliver, user.id, user.email, user.name, purpose, token)
    return True


def send_token(db, user, purpose):
    """Synchronous issue-and-send (kept for scripts)."""
    token = issue_token(db, user, purpose)
    return deliver(user.id, user.email, user.name, purpose, token) if token else False
