"""
tests/test_admin_proxy_candidate.py
-----------------------------------
End-to-end tests for Admin Candidate Proxy Mode:
  - Non-admin users receive 403 Forbidden on all proxy endpoints and on candidate_override.
  - Admin (chefanshid@gmail.com) can parse a 3rd-party CV, search jobs, generate a
    100% white-labeled application bundle (+ Line Manager outreach) at 0 AED,
    dispatch it to the candidate's email via send_proxy_application_bundle, and download
    white-labeled PDFs without mutating the Admin's own Profile.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from bots import network_bot
from models import Profile, User
from services.auth_service import create_access_token


def test_admin_proxy_end_to_end_preserves_admin_profile_and_white_label_bundle(client, db_session):
    admin_user = User(
        email="chefanshid@gmail.com",
        role="admin",
        is_superuser=True,
        is_active=True,
        credits=9999,
        vacancy_credits=9999,
        contact_credits=9999,
    )
    db_session.add(admin_user)
    db_session.commit()

    # Create Admin's own Profile to prove proxy execution never mutates it
    admin_profile = Profile(
        user_id=admin_user.id,
        first_name="Anshid",
        last_name="AdminOwner",
        current_location="Abu Dhabi, UAE",
        target_job_title="Hospitality Director",
        target_industry="Hospitality",
        skills=["Hospitality Strategy", "P&L Management"],
        transferable_skills=["Executive Operations"],
        experience=[{"title": "Hospitality Director", "details": "Luxury operations"}],
        education=[{"degree": "MBA", "institution": "Hospitality Institute"}],
        completion_percentage=100,
    )
    db_session.add(admin_profile)
    db_session.commit()

    admin_token = create_access_token(subject=str(admin_user.id))
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Parse third-party candidate CV
    proxy_cv_bytes = (
        b"Sarah Al-Hashimi\n"
        b"Dubai, UAE | sarah.alhashimi@gmail.com | +971 50 555 8899\n"
        b"https://www.linkedin.com/in/sarah-alhashimi\n"
        b"Target Role: Registered Nurse\n"
        b"Skills: Patient Care, EMR, JCI Standards, BLS, Critical Care\n"
        b"Experience: ICU Registered Nurse at Mediclinic Dubai (2021 - 2026)\n"
    )
    parse_resp = client.post(
        "/api/v1/admin/proxy/parse-cv",
        headers=admin_headers,
        files={"file": ("sarah_nurse_cv.txt", proxy_cv_bytes, "text/plain")},
    )
    assert parse_resp.status_code == 200
    parsed = parse_resp.json()
    assert parsed["full_name"] == "Sarah Al-Hashimi"
    assert parsed["email"] == "sarah.alhashimi@gmail.com"
    assert "Nurse" in parsed["target_job_title"]
    assert "Patient Care" in parsed["skills"]

    # 2. Search jobs on behalf of proxy candidate (live LinkedIn Guest backup when JSearch is 403)
    mock_jsearch_fail = MagicMock()
    mock_jsearch_fail.status_code = 403
    mock_jsearch_fail.text = "fallback"
    mock_guest_nurse = MagicMock()
    mock_guest_nurse.status_code = 200
    mock_guest_nurse.text = (
        '<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4091777001">'
        '<a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/registered-nurse-4091777001">Link</a>'
        '<h3 class="base-search-card__title">Registered Nurse - ICU</h3>'
        '<h4 class="base-search-card__subtitle">Cleveland Clinic Abu Dhabi</h4>'
        '<span class="job-search-card__location">Abu Dhabi, UAE</span>'
        '</div></li></ul>'
    )

    with patch("httpx.Client.get", return_value=mock_jsearch_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_guest_nurse)):
        search_resp = client.post(
            "/api/v1/admin/proxy/search-jobs",
            headers=admin_headers,
            json={
                "target_job_title": parsed["target_job_title"],
                "location": "United Arab Emirates",
                "worldwide": False,
                "limit": 10,
            },
        )
    assert search_resp.status_code == 200
    jobs = search_resp.json()
    assert len(jobs) >= 1
    first_job = jobs[0]

    # 3. Generate white-label bundle at 0 AED + email to candidate's Gmail
    sent_bundles = []

    def fake_send_proxy(**kwargs):
        sent_bundles.append(kwargs)
        return True

    with patch.object(
        network_bot,
        "detect_email_pattern_sync",
        return_value={"domain": "clevelandclinicabudhabi.ae", "pattern": "first.last", "emails_found": [], "pages_scanned": 1},
    ), patch.object(
        network_bot,
        "verify_domain_mx",
        return_value={"mx_valid": True, "mx_records": ["mx1.ccad.ae"], "reason": "mx_active"},
    ), patch("services.email_service.send_proxy_application_bundle", side_effect=fake_send_proxy):
        gen_resp = client.post(
            "/api/v1/admin/proxy/generate-bundle",
            headers=admin_headers,
            json={
                "job_title": first_job["job_title"],
                "company_name": first_job["company_name"],
                "location": "Abu Dhabi, UAE",
                "job_description": first_job["job_description"],
                "apply_url": first_job.get("apply_url") or "https://www.linkedin.com/jobs/",
                "source": first_job.get("publisher") or "LinkedIn",
                "include_manager_addon": True,
                "delivery_email": "sarah.alhashimi@gmail.com",
                "candidate_override": {
                    "full_name": "Sarah Al-Hashimi",
                    "email": "sarah.alhashimi@gmail.com",
                    "phone": "+971 50 555 8899",
                    "location": "Dubai, UAE",
                    "linkedin_url": "https://www.linkedin.com/in/sarah-alhashimi",
                    "target_job_title": "Registered Nurse",
                    "raw_cv_text": parsed["raw_cv_text"],
                    "skills": parsed["skills"],
                    "experience_summary": "ICU Registered Nurse at Mediclinic Dubai (2021 - 2026)",
                },
            },
        )

    assert gen_resp.status_code == 200
    gdata = gen_resp.json()
    assert gdata["is_unlocked"] is True
    assert gdata["is_free"] is True
    assert gdata["payment_required"] is False
    assert gdata["delivery_email"] == "sarah.alhashimi@gmail.com"
    assert gdata["line_manager"] is not None
    assert gdata["line_manager"]["mx_valid"] is True
    assert gdata["drafted_message"]
    assert gdata["followup_message"]

    # Verify white-label content & email delivery
    cv_asset = next(a for a in gdata["assets"] if a["asset_type"] == "cv")
    assert "Sarah Al-Hashimi" in cv_asset["content_text"]
    assert "Anshid" not in cv_asset["content_text"]
    assert "flexir.ai" not in cv_asset["content_text"].lower()
    assert "fexr" not in cv_asset["content_text"].lower()

    assert len(sent_bundles) == 1
    assert sent_bundles[0]["email"] == "sarah.alhashimi@gmail.com"
    assert sent_bundles[0]["candidate_name"] == "Sarah Al-Hashimi"

    # Verify proxy PDF download uses proxy candidate's name and zero Admin data
    pdf_resp = client.get(
        f"/api/v1/applications/{gdata['application_id']}/download-pdf/cv",
        headers=admin_headers,
    )
    assert pdf_resp.status_code == 200
    assert "Sarah_Al-Hashimi" in pdf_resp.headers["content-disposition"]

    # Confirm Admin's own DB profile and credits were NOT altered
    db_session.refresh(admin_user)
    db_session.refresh(admin_profile)
    assert admin_user.vacancy_credits == 9999
    assert admin_user.contact_credits == 9999
    assert admin_profile.first_name == "Anshid"
    assert admin_profile.target_job_title == "Hospitality Director"
    assert "Executive Operations" in (admin_profile.transferable_skills or [])


def test_non_admin_user_blocked_with_403_on_proxy_endpoints(client, db_session):
    normal_user = User(
        email="regular.user@gmail.com",
        role="user",
        is_superuser=False,
        is_active=True,
        credits=10,
    )
    db_session.add(normal_user)
    db_session.commit()

    user_token = create_access_token(subject=str(normal_user.id))
    user_headers = {"Authorization": f"Bearer {user_token}"}

    r1 = client.post(
        "/api/v1/admin/proxy/parse-cv",
        headers=user_headers,
        files={"file": ("cv.txt", b"Test Resume Content Here 1234567890", "text/plain")},
    )
    assert r1.status_code == 403

    r2 = client.post(
        "/api/v1/admin/proxy/search-jobs",
        headers=user_headers,
        json={"target_job_title": "Software Engineer"},
    )
    assert r2.status_code == 403

    r3 = client.post(
        "/api/v1/admin/proxy/generate-bundle",
        headers=user_headers,
        json={
            "job_title": "Software Engineer",
            "company_name": "Careem",
            "candidate_override": {
                "full_name": "Unauthorized Proxy",
                "target_job_title": "Software Engineer",
                "raw_cv_text": "test",
            },
        },
    )
    assert r3.status_code == 403

    r4 = client.post(
        "/api/v1/applications/generate",
        headers=user_headers,
        json={
            "job_title": "Software Engineer",
            "company_name": "Careem",
            "candidate_override": {
                "full_name": "Unauthorized Proxy",
                "target_job_title": "Software Engineer",
                "raw_cv_text": "test",
            },
        },
    )
    assert r4.status_code == 403
