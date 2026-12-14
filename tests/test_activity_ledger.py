from datetime import timedelta
from unittest.mock import patch

from models import ActivityEvent, User
from services.auth_service import create_access_token


def _admin_headers(db_session):
    admin = User(
        email="activity.admin@example.com",
        role="admin",
        is_superuser=True,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    token = create_access_token(subject=str(admin.id))
    return admin, {"Authorization": f"Bearer {token}"}


def test_page_view_is_privacy_bounded_and_expires_anonymous_records(client, db_session):
    response = client.post("/api/v1/analytics/page-view", json={"page_path": "/profile"})
    assert response.status_code == 202

    event = db_session.query(ActivityEvent).one()
    assert event.event_type == "page_view"
    assert event.user_id is None
    assert event.page_path == "/profile"
    assert event.expires_at - event.created_at >= timedelta(days=89)

    invalid = client.post(
        "/api/v1/analytics/page-view",
        json={"page_path": "/profile?email=candidate@example.com"},
    )
    assert invalid.status_code == 422


def test_admin_profile_reads_are_authorized_and_audited(
    client, db_session, test_user, test_profile, auth_headers
):
    forbidden = client.get(
        f"/api/v1/admin/users/{test_user.id}/profile",
        headers=auth_headers,
    )
    assert forbidden.status_code == 403

    admin, admin_headers = _admin_headers(db_session)
    response = client.get(
        f"/api/v1/admin/users/{test_user.id}/profile",
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["profile"]["first_name"] == test_profile.first_name
    assert response.json()["applications"] == []

    event = (
        db_session.query(ActivityEvent)
        .filter(ActivityEvent.event_type == "admin_profile_view")
        .one()
    )
    assert event.user_id == test_user.id
    assert event.actor_user_id == admin.id


def test_admin_activity_endpoint_requires_admin_and_lists_events(
    client, auth_headers, db_session
):
    db_session.add(ActivityEvent(event_type="sign_in"))
    db_session.commit()
    assert client.get("/api/v1/admin/activity", headers=auth_headers).status_code == 403

    _, admin_headers = _admin_headers(db_session)
    response = client.get("/api/v1/admin/activity", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()[0]["event_type"] == "sign_in"


def test_default_cv_email_requires_entitlement_and_uses_account_email(
    client, auth_headers, test_profile
):
    locked = client.post("/api/v1/profile/me/cv/email", headers=auth_headers)
    assert locked.status_code == 402

    test_profile.cv_download_unlocked = True
    with patch("api.v1.profile.send_pdf_attachment_email", return_value=True) as send_email:
        sent = client.post("/api/v1/profile/me/cv/email", headers=auth_headers)

    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"
    assert send_email.call_args.args[0] == "candidate@flexir.ai"
    assert send_email.call_args.args[1].endswith("_CV.pdf")
    assert send_email.call_args.args[2].startswith(b"%PDF")
