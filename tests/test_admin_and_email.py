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
    """Creates the sole Super-Admin user (ADMIN_EMAIL)."""
    user = User(
        email="chefanshid@gmail.com",
        role="admin",
        credits=500,
        is_superuser=True,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def secondary_admin_user(db_session):
    """Creates a secondary admin user (not ADMIN_EMAIL)."""
    user = User(
        email="helper.admin@gmail.com",
        role="admin",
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
    """Returns valid JWT authorization headers for Super-Admin."""
    token = create_access_token(subject=str(admin_user.id))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def secondary_admin_headers(secondary_admin_user):
    """Returns valid JWT authorization headers for secondary admin."""
    token = create_access_token(subject=str(secondary_admin_user.id))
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
        is_unlocked=True,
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


def test_email_application_package_locked_returns_402(client, test_user, auth_headers, db_session):
    """Verifies POST /applications/{id}/email returns 402 Payment Required when application is locked."""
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
        is_unlocked=False,
    )
    db_session.add(application)
    db_session.commit()

    with patch("api.v1.applications.EmailService.send_package_email") as mock_email:
        resp = client.post(
            f"/api/v1/applications/{application.id}/email",
            headers=auth_headers,
        )
        assert resp.status_code == 402
        assert not mock_email.called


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
            otp_params = mock_resend.Emails.send.call_args[0][0]
            assert "FLEXIR.AI" in otp_params["from"]
            assert "FLEXIR.AI" in otp_params["subject"]
            mock_resend.Emails.send.reset_mock()

            assert send_package_email("test@example.com", "app-456") is True
            assert mock_resend.Emails.send.called
            pkg_params = mock_resend.Emails.send.call_args[0][0]
            assert "FLEXIR.AI" in pkg_params["from"]
            assert "FLEXIR.AI" in pkg_params["html"]
    finally:
        patch.object(email_mod, "resend").stop()

    # 3. Resend error fallback to console mode without crash
    with patch.object(email_mod, "resend") as mock_err_resend:
        mock_err_resend.Emails.send.side_effect = Exception("Resend quota exceeded")
        with patch.object(email_mod.settings, "RESEND_API_KEY", "re_live_test_api_key"):
            assert send_otp_email("test@example.com", "999888") is True
            assert send_package_email("test@example.com", "app-789") is True


def test_super_admin_god_mode_promote_demote_and_secondary_admin_lockout(
    client, db_session, admin_user, admin_headers, secondary_admin_user, secondary_admin_headers, test_user
):
    """
    Verifies Super-Admin God Mode (chefanshid@gmail.com):
      - Super-Admin can promote an existing user or pre-register a new email to role='admin'
      - Super-Admin can demote/remove a secondary admin back to role='user'
      - Secondary admin gets 403 Forbidden trying to promote, demote, or modify Super-Admin
      - Super-Admin cannot be demoted (403 Forbidden)
    """
    # 1. Secondary admin cannot promote via POST /admin/users/promote (403)
    res_sec_promote = client.post(
        "/api/v1/admin/users/promote",
        headers=secondary_admin_headers,
        json={"email": test_user.email},
    )
    assert res_sec_promote.status_code == 403

    # 2. Secondary admin cannot promote via PATCH /admin/users/{id} (403)
    res_sec_patch = client.patch(
        f"/api/v1/admin/users/{test_user.id}",
        headers=secondary_admin_headers,
        json={"is_admin": True},
    )
    assert res_sec_patch.status_code == 403

    # 3. Secondary admin cannot modify Super-Admin at all (403)
    res_sec_mod_super = client.patch(
        f"/api/v1/admin/users/{admin_user.id}",
        headers=secondary_admin_headers,
        json={"credits_to_add": 10},
    )
    assert res_sec_mod_super.status_code == 403

    # 4. Secondary admin cannot remove Super-Admin via DELETE /admin/admins/{id} (403)
    res_sec_del = client.delete(
        f"/api/v1/admin/admins/{admin_user.id}",
        headers=secondary_admin_headers,
    )
    assert res_sec_del.status_code == 403

    # 5. Super-Admin promotes a pre-registered (not yet signed in) email to role='admin'
    res_prereg = client.post(
        "/api/v1/admin/users/promote",
        headers=admin_headers,
        json={"email": "prereg.partner@gmail.com"},
    )
    assert res_prereg.status_code == 200, res_prereg.text
    d_pre = res_prereg.json()
    assert d_pre["email"] == "prereg.partner@gmail.com"
    assert d_pre["role"] == "admin"
    assert d_pre["is_admin"] is True
    assert d_pre["is_super_admin"] is False

    # 6. Super-Admin removes secondary admin via DELETE /admin/admins/{id}
    res_remove = client.delete(
        f"/api/v1/admin/admins/{secondary_admin_user.id}",
        headers=admin_headers,
    )
    assert res_remove.status_code == 200
    assert res_remove.json()["role"] == "user"
    assert res_remove.json()["is_admin"] is False

    # 7. Super-Admin demotes pre-registered admin by email via POST /admin/users/demote
    res_demote = client.post(
        "/api/v1/admin/users/demote",
        headers=admin_headers,
        json={"email": "prereg.partner@gmail.com"},
    )
    assert res_demote.status_code == 200
    assert res_demote.json()["role"] == "user"
    assert res_demote.json()["is_admin"] is False

    # 8. Super-Admin cannot be demoted even by itself (403)
    res_self_demote = client.post(
        "/api/v1/admin/users/demote",
        headers=admin_headers,
        json={"email": "chefanshid@gmail.com"},
    )
    assert res_self_demote.status_code == 403

