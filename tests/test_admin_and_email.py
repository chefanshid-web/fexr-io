"""
tests/test_admin_and_email.py
-----------------------------
Unit tests for Admin Dashboard user management, credit grants, admin promotions,
and application package email dispatch.
"""

from unittest.mock import patch
import pytest
from models import CreditLedger, JobApplication, JobPosting, User
from services.auth_service import create_access_token


@pytest.fixture
def admin_user(db_session):
    """Creates a verified admin user."""
    user = User(
        email="admin@fexr.io",
        credits=500,
        is_superuser=True,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def admin_headers(admin_user):
    """Returns valid JWT authorization headers for admin_user."""
    token = create_access_token(subject=str(admin_user.id))
    return {"Authorization": f"Bearer {token}"}


def test_admin_get_users_gate_and_listing(client, test_user, auth_headers, admin_headers):
    """Verifies non-admin gets 403 and admin gets full user list."""
    # 1. Candidate forbidden
    resp_forbidden = client.get("/api/v1/admin/users", headers=auth_headers)
    assert resp_forbidden.status_code == 403

    # 2. Admin retrieves users
    resp_admin = client.get("/api/v1/admin/users", headers=admin_headers)
    assert resp_admin.status_code == 200
    user_list = resp_admin.json()
    assert len(user_list) >= 2
    emails = [u["email"] for u in user_list]
    assert test_user.email in emails


def test_admin_update_user_add_credits_and_promote(client, test_user, admin_headers, db_session):
    """Verifies adding +100 credits and promoting candidate to admin."""
    initial_credits = test_user.credits

    # 1. Add +100 credits
    resp = client.patch(
        f"/api/v1/admin/users/{test_user.id}",
        headers=admin_headers,
        json={"credits_to_add": 100},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["credits"] == initial_credits + 100

    # Verify credit ledger entry created
    ledger = (
        db_session.query(CreditLedger)
        .filter(CreditLedger.user_id == test_user.id, CreditLedger.reason == "admin_grant")
        .first()
    )
    assert ledger is not None
    assert ledger.amount == 100

    # 2. Promote candidate to admin
    promote_resp = client.patch(
        f"/api/v1/admin/users/{test_user.id}",
        headers=admin_headers,
        json={"is_admin": True},
    )
    assert promote_resp.status_code == 200
    assert promote_resp.json()["is_admin"] is True

    # 3. Newly promoted user can now access admin endpoints
    promoted_token = create_access_token(subject=str(test_user.id))
    promoted_headers = {"Authorization": f"Bearer {promoted_token}"}
    access_resp = client.get("/api/v1/admin/users", headers=promoted_headers)
    assert access_resp.status_code == 200


def test_admin_get_support_tickets_endpoint(client, admin_headers, auth_headers):
    """Verifies GET /admin/support/tickets endpoint."""
    # Non-admin forbidden
    resp_forbidden = client.get("/api/v1/admin/support/tickets", headers=auth_headers)
    assert resp_forbidden.status_code == 403

    # Admin access allowed
    resp_admin = client.get("/api/v1/admin/support/tickets", headers=admin_headers)
    assert resp_admin.status_code == 200
    assert isinstance(resp_admin.json(), list)


def test_email_application_package(client, test_user, auth_headers, db_session):
    """Verifies POST /applications/{id}/email triggers EmailService."""
    # Create sample application
    posting = JobPosting(
        user_id=test_user.id,
        source="paste",
        job_title="Lead Architect",
        company_name="TechCo",
        description_text="Cloud role in Dubai",
        extracted_keywords=["Cloud"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=test_user.id,
        job_posting_id=posting.id,
        fit_score=85,
    )
    db_session.add(application)
    db_session.commit()

    with patch("api.v1.applications.EmailService.send_package_email") as mock_email:
        mock_email.return_value = True

        resp = client.post(
            f"/api/v1/applications/{application.id}/email",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert test_user.email in data["message"]
        assert mock_email.called

        # Verify EmailDeliveryLog entry created
        from models import EmailDeliveryLog
        log_entry = (
            db_session.query(EmailDeliveryLog)
            .filter(EmailDeliveryLog.application_id == application.id)
            .first()
        )
        assert log_entry is not None
        assert log_entry.recipient_email == test_user.email
        assert log_entry.status == "sent"


def test_email_service_resend_and_mock_fallback():
    """Verifies EmailService switches between Resend SDK and mock console mode cleanly."""
    from services.email_service import send_otp_email, send_package_email
    import services.email_service as email_mod

    # 1. Mock mode fallback when no key is set or key is placeholder
    with patch.object(email_mod.settings, "RESEND_API_KEY", ""):
        assert send_otp_email("test@example.com", "123456") is True
        assert send_package_email("test@example.com", "app-123", ["cv"]) is True

    # 2. Resend SDK mode when valid key is set
    mock_resend = patch.object(email_mod, "resend").start()
    try:
        with patch.object(email_mod.settings, "RESEND_API_KEY", "re_live_test_api_key"):
            assert send_otp_email("test@example.com", "654321") is True
            assert mock_resend.Emails.send.called
            mock_resend.Emails.send.reset_mock()

            assert send_package_email("test@example.com", "app-456") is True
            assert mock_resend.Emails.send.called
    finally:
        patch.object(email_mod, "resend").stop()

    # 3. Resend error fallback to console mode without crash
    with patch.object(email_mod, "resend") as mock_err_resend:
        mock_err_resend.Emails.send.side_effect = Exception("Resend quota exceeded")
        with patch.object(email_mod.settings, "RESEND_API_KEY", "re_live_test_api_key"):
            assert send_otp_email("test@example.com", "999888") is True
            assert send_package_email("test@example.com", "app-789") is True

