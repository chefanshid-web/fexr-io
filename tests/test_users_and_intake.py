"""
tests/test_users_and_intake.py
------------------------------
Unit tests for CV parsing, user notification preferences, and account soft-deletion.
"""

import io
from models import NotificationPreferences, User


def test_parse_cv_unauthenticated(client):
    """Verifies unauthenticated calls to parse-cv are rejected with 401."""
    files = {"file": ("resume.pdf", b"%PDF-1.4 mock content", "application/pdf")}
    resp = client.post("/api/v1/intake/parse-cv", files=files)
    assert resp.status_code == 401


def test_parse_cv_empty_file_rejected(client, auth_headers):
    """Verifies empty file upload returns 400 Bad Request."""
    files = {"file": ("empty.pdf", b"", "application/pdf")}
    resp = client.post("/api/v1/intake/parse-cv", headers=auth_headers, files=files)
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()


def test_parse_cv_success(client, auth_headers):
    """Verifies valid CV upload returns structured candidate details for pre-fill."""
    files = {"file": ("my_resume.pdf", b"%PDF-1.4 candidate resume data", "application/pdf")}
    resp = client.post("/api/v1/intake/parse-cv", headers=auth_headers, files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["first_name"] == "Tariq"
    assert data["last_name"] == "Al-Mansoor"
    assert "Python" in data["skills"]
    assert len(data["experience"]) > 0
    assert len(data["education"]) > 0


def test_get_and_update_notification_preferences(client, test_user, auth_headers, db_session):
    """Verifies default preference creation and updating communication toggles."""
    # 1. Fetch initial preferences (should auto-provision defaults)
    resp = client.get("/api/v1/users/me/preferences", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert str(data["user_id"]) == str(test_user.id)
    assert data["generation_complete_email"] is True
    assert data["product_updates_email"] is False
    assert data["gcc_market_alerts"] is True

    # 2. Update preferences
    patch_payload = {
        "generation_complete_email": False,
        "product_updates_email": True,
        "gcc_market_alerts": False,
    }
    update_resp = client.patch(
        "/api/v1/users/me/preferences",
        headers=auth_headers,
        json=patch_payload,
    )
    assert update_resp.status_code == 200
    updated_data = update_resp.json()
    assert updated_data["generation_complete_email"] is False
    assert updated_data["product_updates_email"] is True
    assert updated_data["gcc_market_alerts"] is False

    # 3. Verify in database
    db_prefs = (
        db_session.query(NotificationPreferences)
        .filter(NotificationPreferences.user_id == test_user.id)
        .first()
    )
    assert db_prefs is not None
    assert db_prefs.generation_complete_email is False
    assert db_prefs.product_updates_email is True


def test_delete_user_account_soft_deletes_and_deactivates(client, test_user, auth_headers, db_session):
    """Verifies soft-deletion of account and subsequent 403 authorization lock."""
    # 1. Delete account
    del_resp = client.delete("/api/v1/users/me", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "success"

    # 2. Check user is marked inactive in database
    db_session.refresh(test_user)
    assert test_user.is_active is False

    # 3. Subsequent authenticated calls should fail with 403 Forbidden
    next_call = client.get("/api/v1/auth/me", headers=auth_headers)
    assert next_call.status_code == 403
    assert "inactive" in next_call.json()["detail"].lower()


def test_submit_intake_with_target_fields_and_transferable_skills(client, test_user, auth_headers, db_session):
    """Verifies intake submission saves target career pivot fields and transferable skills."""
    payload = {
        "first_name": "Hamad",
        "last_name": "Al-Falasi",
        "phone": "+971 55 999 8888",
        "current_location": "Abu Dhabi, UAE",
        "target_job_title": "AI Product Manager",
        "target_company_type": "High-Growth Tech Startup",
        "target_industry": "Financial Technology",
        "transferable_skills": ["Product Strategy", "Agile Leadership", "Cross-functional Coordination"],
        "target_countries": ["UAE", "SAUDI_ARABIA"],
        "is_fresher": False,
        "skills_raw": "Python, SQL, Product Roadmapping, Scrum",
        "experience_raw": "5 years managing enterprise delivery teams across GCC fintech.",
        "education_raw": "B.Sc. in Engineering, Khalifa University",
    }
    resp = client.post("/api/v1/intake/submit", headers=auth_headers, json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["target_job_title"] == "AI Product Manager"
    assert data["target_company_type"] == "High-Growth Tech Startup"
    assert data["target_industry"] == "Financial Technology"
    assert "Product Strategy" in data["transferable_skills"]

    # Verify GET /intake/profile returns the new fields
    profile_resp = client.get("/api/v1/intake/profile", headers=auth_headers)
    assert profile_resp.status_code == 200
    p_data = profile_resp.json()
    assert p_data["target_job_title"] == "AI Product Manager"
    assert p_data["target_industry"] == "Financial Technology"
    assert len(p_data["transferable_skills"]) == 3

