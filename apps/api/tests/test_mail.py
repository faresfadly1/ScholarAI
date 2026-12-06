"""Password reset and e-mail verification: delivery, tokens, enumeration and failure handling."""

import json
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, update

from app.db.session import SessionLocal
from app.models.entities import AuditLog, AuthToken, User
from app.services import mail

PASSWORD = "StrongPassword!2027"
NEW_PASSWORD = "BrandNewPassword!2028"


class Outbox:
    """Brevo HTTPS API stand-in: records each request and answers like the real API."""

    def __init__(self, statuses=None):
        self.sent, self.statuses = [], list(statuses or [])

    def __call__(self, url, headers=None, json=None, timeout=None):
        assert url == mail.BREVO_URL and headers["api-key"] == "test-brevo-key"
        status = self.statuses.pop(0) if self.statuses else 201
        if status < 300:
            self.sent.append(json)
            return httpx.Response(status, json={"messageId": f"<msg-{len(self.sent)}@brevo>"})
        return httpx.Response(status, json={"code": "unauthorized", "message": "for x@y.z"})

    def token(self, index=-1):
        html = self.sent[index]["htmlContent"]
        return re.search(r"#token=([A-Za-z0-9_\-]+)", html).group(1)


@pytest.fixture
def brevo(monkeypatch):
    outbox = Outbox()
    monkeypatch.setattr(mail.settings, "brevo_api_key", "test-brevo-key")
    monkeypatch.setattr(mail.settings, "mail_from_email", "sender@example.org")
    monkeypatch.setattr(mail.settings, "app_url", "https://scholarai.example.app")
    monkeypatch.setattr(mail.httpx, "post", outbox)
    monkeypatch.setattr(mail.time, "sleep", lambda s: None)
    return outbox


def _age_tokens(purpose):
    with SessionLocal() as db:
        db.execute(
            update(AuthToken)
            .where(AuthToken.purpose == purpose)
            .values(created_at=datetime.now(timezone.utc) - timedelta(minutes=5))
        )
        db.commit()


def _actions():
    with SessionLocal() as db:
        return [(a.action, a.resource_id) for a in db.scalars(select(AuditLog))]


def test_forgot_password_sends_a_branded_email_with_a_fragment_link(brevo, signed_in):
    response = signed_in.post("/api/auth/forgot-password", json={"email": "Student@Example.com"})
    assert response.status_code == 200
    email = brevo.sent[-1]
    assert email["to"][0]["email"] == "student@example.com"
    assert email["sender"] == {"name": "ScholarAI", "email": "sender@example.org"}
    assert email["subject"] == "Reset your ScholarAI password"
    token = brevo.token()
    link = f"https://scholarai.example.app/reset-password#token={token}"
    assert link in email["htmlContent"] and link in email["textContent"]
    assert "expires in 1 hour" in email["textContent"]
    assert token not in response.text  # never returned to the caller
    assert ("email.reset.sent", "<msg-2@brevo>") in _actions()  # [1] was the verification mail


def test_unknown_address_gets_the_same_answer_and_no_email(brevo, client):
    known = client.post(
        "/api/auth/register", json={"name": "A", "email": "a@example.com", "password": PASSWORD}
    )
    assert known.status_code == 201
    sent = len(brevo.sent)
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    existing = client.post("/api/auth/forgot-password", json={"email": "a@example.com"})
    assert unknown.status_code == existing.status_code == 200
    assert unknown.json() == existing.json()
    assert len(brevo.sent) == sent + 1


def test_complete_password_recovery(brevo, signed_in, client):
    signed_in.post("/api/auth/forgot-password", json={"email": "student@example.com"})
    token = brevo.token()
    with SessionLocal() as db:
        db.execute(update(User).values(email_verified=False))
        db.commit()
    reset = client.post("/api/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert reset.status_code == 200
    assert signed_in.get("/api/profile").status_code == 401  # every session revoked
    old = client.post(
        "/api/auth/login", json={"email": "student@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    new = client.post(
        "/api/auth/login", json={"email": "student@example.com", "password": NEW_PASSWORD}
    )
    assert new.status_code == 200 and new.json()["user"]["email_verified"] is True
    again = client.post("/api/auth/reset-password", json={"token": token, "password": PASSWORD})
    assert again.status_code == 400  # single use


def test_invalid_expired_tampered_and_superseded_tokens(brevo, signed_in, client):
    signed_in.post("/api/auth/forgot-password", json={"email": "student@example.com"})
    first = brevo.token()
    tampered = first[:-1] + ("A" if first[-1] != "A" else "B")
    for token, status in [(tampered, 400), ("x" * 40, 400), ("short", 422), ("y" * 500, 422)]:
        body = {"token": token, "password": NEW_PASSWORD}
        assert client.post("/api/auth/reset-password", json=body).status_code == status

    # a second request within a minute sends nothing and keeps the first link
    signed_in.post("/api/auth/forgot-password", json={"email": "student@example.com"})
    assert brevo.token() == first
    # later, a new link revokes the older one
    _age_tokens("reset")
    signed_in.post("/api/auth/forgot-password", json={"email": "student@example.com"})
    second = brevo.token()
    assert second != first
    body = {"token": first, "password": NEW_PASSWORD}
    assert client.post("/api/auth/reset-password", json=body).status_code == 400

    with SessionLocal() as db:
        db.execute(
            update(AuthToken).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        db.commit()
    body = {"token": second, "password": NEW_PASSWORD}
    assert client.post("/api/auth/reset-password", json=body).status_code == 400  # expired


def test_provider_failure_is_recorded_without_leaking_and_the_answer_is_unchanged(
    brevo, signed_in, caplog
):
    brevo.statuses = [500, 500]
    with caplog.at_level("ERROR", logger="scholarai"):
        response = signed_in.post(
            "/api/auth/forgot-password", json={"email": "student@example.com"}
        )
    assert response.status_code == 200
    assert ("email.reset.failed", "http_500:unauthorized") in _actions()
    events = [json.loads(r.message) for r in caplog.records if r.message.startswith("{")]
    failure = next(e for e in events if e["event"] == "email_delivery_failed")
    assert failure["provider"] == "brevo" and failure["purpose"] == "reset"
    assert "student@example.com" not in caplog.text and "token" not in caplog.text.lower()


def test_production_without_a_provider_records_the_failure(monkeypatch, signed_in):
    monkeypatch.setattr(mail.settings, "environment", "production")
    monkeypatch.setattr(mail.settings, "brevo_api_key", "")
    monkeypatch.setattr(mail.settings, "resend_api_key", "")
    monkeypatch.setattr(mail.settings, "smtp_host", "")
    assert mail.provider() is None
    response = signed_in.post("/api/auth/forgot-password", json={"email": "student@example.com"})
    assert response.status_code == 200
    assert ("email.reset.failed", "not_configured") in _actions()


def test_registration_survives_a_provider_outage(brevo, client):
    brevo.statuses = [503, 503]
    response = client.post(
        "/api/auth/register", json={"name": "B", "email": "b@example.com", "password": PASSWORD}
    )
    assert response.status_code == 201
    assert ("email.verify.failed", "http_503:unauthorized") in _actions()


def test_email_verification_and_resend(brevo, client):
    registered = client.post(
        "/api/auth/register", json={"name": "C", "email": "c@example.com", "password": PASSWORD}
    )
    client.headers["x-csrf-token"] = registered.json()["csrf_token"]
    assert brevo.sent[-1]["subject"] == "Verify your ScholarAI email address"
    assert "expires in 24 hours" in brevo.sent[-1]["textContent"]
    first = brevo.token()
    # resend right away is refused (cooldown); later it issues a new link and revokes the first
    assert client.post("/api/auth/resend-verification").status_code == 429
    _age_tokens("verify")
    resent = client.post("/api/auth/resend-verification")
    assert resent.status_code == 200
    second = brevo.token()
    assert client.post("/api/auth/verify-email", json={"token": first}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": second}).status_code == 200
    assert client.get("/api/auth/me").json()["user"]["email_verified"] is True
    assert client.post("/api/auth/verify-email", json={"token": second}).status_code == 400
    already = client.post("/api/auth/resend-verification")
    assert already.status_code == 200 and "already verified" in already.json()["message"]


def test_resend_verification_requires_sign_in(client):
    assert client.post("/api/auth/resend-verification").status_code == 401


def test_forgot_password_is_rate_limited(brevo, client):
    codes = [
        client.post("/api/auth/forgot-password", json={"email": f"n{i}@example.com"}).status_code
        for i in range(4)
    ]
    assert codes == [200, 200, 200, 429]


def test_templates_escape_user_content():
    email = mail.render(
        "verify", "<script>x</script>", "https://a.example/v#token=t", 24, "https://a.example"
    )
    assert "<script>x</script>" not in email.html and "&lt;script&gt;" in email.html
    assert email.html.startswith("<!DOCTYPE html>") and 'name="viewport"' in email.html
