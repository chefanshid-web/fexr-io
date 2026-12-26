from datetime import datetime, timedelta, timezone
import pytest
from models import OTPCode, User
from services.auth_service import get_password_hash
from conftest import TestingSessionLocal

def test_verify_otp_admin_email_requires_real_emailed_code_and_gets_admin_role(client):
    # Static bypass codes must NOT work
    bypass_res = client.post("/api/v1/auth/verify-otp", json={"email": "chefanshid@gmail.com", "code": "777888"})
    assert bypass_res.status_code == 400

    # Real emailed OTP seeded in DB grants admin role
    code = "654321"
    db = TestingSessionLocal()
    try:
        db.add(OTPCode(
            email="chefanshid@gmail.com",
            code_hash=get_password_hash(code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            is_used=False
        ))
        db.commit()
    finally:
        db.close()

    res = client.post("/api/v1/auth/verify-otp", json={"email": "chefanshid@gmail.com", "code": code})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["role"] == "admin"
    assert data["is_admin"] is True
    assert data["is_super_admin"] is True
    assert "access_token" in data

def test_verify_otp_rejects_regular_gmail_user(client):
    # Seed OTP for regular user; admin-only OTP policy must still reject it with 403
    code = "123456"
    db = TestingSessionLocal()
    try:
        db.add(OTPCode(
            email="candidate.flexir@gmail.com",
            code_hash=get_password_hash(code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            is_used=False
        ))
        db.commit()
    finally:
        db.close()

    res = client.post("/api/v1/auth/verify-otp", json={"email": "candidate.flexir@gmail.com", "code": code})
    assert res.status_code == 403, res.text
    assert "administrator" in res.json()["detail"].lower()

def test_request_otp_rejects_regular_users_and_admin_direct_bypass(client):
    non_gmail = client.post("/api/v1/auth/request-otp", json={"email": "candidate@yahoo.com"})
    assert non_gmail.status_code == 403

    gmail = client.post("/api/v1/auth/request-otp", json={"email": "candidate@gmail.com"})
    assert gmail.status_code == 403

    admin_direct = client.post("/api/v1/auth/request-otp", json={"email": "chefanshid@gmail.com"})
    assert admin_direct.status_code == 400
    assert "password" in admin_direct.json()["detail"].lower()


def test_send_otp_never_hijacks_user_otp_to_owner_and_falls_back_to_smtp():
    from unittest.mock import patch
    import services.email_service as email_mod

    sent_via_smtp = []

    def fake_smtp(to_email, subject, html_content, attachments=None, plain_text=None):
        sent_via_smtp.append((to_email, subject))
        return True

    with patch.object(email_mod.settings, "RESEND_API_KEY", "re_live_testing_key"), \
         patch.object(email_mod.settings, "RESEND_FROM_EMAIL", ""), \
         patch.object(email_mod.settings, "SMTP_USER", "bot@gmail.com"), \
         patch.object(email_mod.settings, "SMTP_APP_PASSWORD", "app-pass"), \
         patch.object(email_mod, "send_smtp_email", side_effect=fake_smtp), \
         patch.object(email_mod, "resend") as mock_resend:
        ok = email_mod.send_otp_email("regular.candidate@gmail.com", "482910")
        assert ok is True
        assert not mock_resend.Emails.send.called
        assert len(sent_via_smtp) == 1
        assert sent_via_smtp[0][0] == "regular.candidate@gmail.com"
        assert "482910" in sent_via_smtp[0][1]

    # Even if Resend testing restriction fires when SMTP is unavailable, never redirect to CHEF_OWNER_EMAIL
    with patch.object(email_mod.settings, "ENVIRONMENT", "production"), \
         patch.object(email_mod.settings, "RESEND_API_KEY", "re_live_testing_key"), \
         patch.object(email_mod.settings, "RESEND_FROM_EMAIL", ""), \
         patch.object(email_mod.settings, "SMTP_USER", ""), \
         patch.object(email_mod.settings, "SMTP_APP_PASSWORD", ""), \
         patch.object(email_mod, "resend") as mock_resend:
        mock_resend.Emails.send.side_effect = Exception(
            "You can only send testing emails to your own email address (chefanshid@gmail.com)."
        )
        ok = email_mod.send_otp_email("victim.user@gmail.com", "112233")
        assert ok is False
        assert mock_resend.Emails.send.call_count == 1
        assert mock_resend.Emails.send.call_args[0][0]["to"] == ["victim.user@gmail.com"]


def test_admin_otp_delivery_failure_returns_503_and_does_not_lock_retry(client, db_session):
    from unittest.mock import patch
    import api.v1.auth as auth_mod

    admin_user = User(
        email="chefanshid@gmail.com",
        hashed_password=get_password_hash("AdminPass123!"),
        auth_provider="email",
        role="admin",
        is_superuser=True,
        credits=999,
    )
    db_session.add(admin_user)
    db_session.commit()

    with patch.object(auth_mod, "send_otp_email", return_value=False):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "chefanshid@gmail.com", "password": "AdminPass123!"},
        )
        assert res.status_code == 503
        assert "unable to send" in res.json()["detail"].lower()

    # Subsequent retry must succeed and persist exactly one active OTP record
    with patch.object(auth_mod, "send_otp_email", return_value=True):
        retry_res = client.post(
            "/api/v1/auth/login",
            json={"email": "chefanshid@gmail.com", "password": "AdminPass123!"},
        )
        assert retry_res.status_code == 200
        assert retry_res.json()["requires_otp"] is True
        assert db_session.query(OTPCode).filter(OTPCode.email == "chefanshid@gmail.com", OTPCode.is_used == False).count() == 1


def test_request_otp_never_sends_email_for_regular_users_behind_proxy(client):
    from unittest.mock import patch
    import api.v1.auth as auth_mod

    with patch.object(auth_mod, "send_otp_email", return_value=True) as mock_send:
        for ip in ("203.0.113.10", "198.51.100.25"):
            r = client.post(
                "/api/v1/auth/request-otp",
                json={"email": "user.blocked@gmail.com"},
                headers={"X-Forwarded-For": ip},
            )
            assert r.status_code == 403
        assert not mock_send.called


def test_render_env_prevents_silent_mock_otp_success(monkeypatch):
    from unittest.mock import patch
    import services.email_service as email_mod

    monkeypatch.setenv("RENDER", "true")
    with patch.object(email_mod.settings, "ENVIRONMENT", "development"), \
         patch.object(email_mod.settings, "RESEND_API_KEY", ""), \
         patch.object(email_mod.settings, "SMTP_USER", ""), \
         patch.object(email_mod.settings, "SMTP_APP_PASSWORD", ""):
        assert email_mod.send_otp_email("cloud.user@gmail.com", "998877") is False
