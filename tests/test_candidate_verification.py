"""
tests/test_candidate_verification.py
-------------------------------------
Unit tests for the Parse -> Verify -> Generate SSOT guardrails.
"""

import pytest

from schemas import CandidateProfile, ExperienceItem, ParseCVResponse
from services.candidate_verification import (
    build_candidate_profile_from_structured_cv,
    build_experience_items,
    detect_cv_cover_letter_conflicts,
    mark_conflict_review_flags,
    normalize_month_year,
    resolve_photo_binding,
)


def test_normalize_month_year_tokens():
    assert normalize_month_year("September 2025")[0] == "Sep 2025"
    assert normalize_month_year("2025-09")[0] == "Sep 2025"
    assert normalize_month_year("Present") == ("Present", False, "")
    assert normalize_month_year("2024") == ("2024", True, "month missing")
    assert normalize_month_year("3 years") == ("", True, "unrecognized date format")
    assert normalize_month_year("")[0] == ""


def test_split_tenure_merges_into_additional_ranges():
    work = [
        {
            "job_title": "Chef de Partie",
            "company": "Emirates Palace",
            "outlet": "Sand & Koal",
            "start_date": "Sep 2025",
            "end_date": "Mar 2026",
            "highlights": ["A"],
        },
        {
            "job_title": "Chef de Partie",
            "company": "Emirates Palace",
            "outlet": "Sand & Koal",
            "start_date": "Apr 2026",
            "end_date": "Present",
            "highlights": ["B"],
        },
    ]
    items = build_experience_items(work)
    assert len(items) == 1
    item = items[0]
    assert (item.start_date, item.end_date) == ("Sep 2025", "Mar 2026")
    assert item.additional_date_ranges == ["Apr 2026 – Present"]
    assert set(item.bullets) == {"A", "B"}
    assert item.needs_review is False


def test_malformed_dates_flag_review():
    items = build_experience_items(
        [
            {
                "job_title": "Cook",
                "company": "X",
                "start_date": "sometime",
                "end_date": "",
            },
            {
                "job_title": "Sous Chef",
                "company": "Y",
                "start_date": "2024",
                "end_date": "Present",
            },
            {
                "job_title": "Reversed",
                "company": "Z",
                "start_date": "Dec 2025",
                "end_date": "Jan 2025",
            },
        ]
    )
    assert items  # built
    for item in items:
        assert item.needs_review is True
        assert item.review_note
    assert items[0].start_date == ""
    assert items[1].start_date == "2024"


def test_photo_binding_rejects_stock_and_ai():
    mode, url, warnings = resolve_photo_binding(
        profile=None, uploaded_photo="https://images.unsplash.com/photo-123.jpg"
    )
    assert (mode, url) == ("none", None)
    assert warnings and "stock" in warnings[0].lower()

    mode, url, warnings = resolve_photo_binding(
        profile=None, uploaded_photo="https://cdn.example.com/ai-generated-avatar.png"
    )
    assert (mode, url) == ("none", None)
    assert warnings


def test_photo_binding_uploaded_data_url():
    mode, url, warnings = resolve_photo_binding(
        profile=None, uploaded_photo="data:image/png;base64,AAAA"
    )
    assert mode == "uploaded"
    assert url == "data:image/png;base64,AAAA"
    assert warnings == []


def test_photo_binding_original_from_profile():
    class _Profile:
        photo_data = "data:image/jpeg;base64,BBBB"

    mode, url, warnings = resolve_photo_binding(profile=_Profile())
    assert mode == "original"
    assert url == "data:image/jpeg;base64,BBBB"
    assert warnings == []


def test_photo_binding_blocks_unbound_external_url():
    mode, url, warnings = resolve_photo_binding(
        profile=None, uploaded_photo="https://cdn.example.com/me.jpg"
    )
    assert (mode, url) == ("none", None)
    assert warnings


def test_photo_binding_never_falls_back():
    class _Profile:
        photo_data = None

    mode, url, warnings = resolve_photo_binding(profile=_Profile())
    assert (mode, url) == ("none", None)
    assert warnings == []

    mode, url, _ = resolve_photo_binding(
        profile=_Profile(), uploaded_photo="data:image/png;base64,AAAA", requested_mode="none"
    )
    assert (mode, url) == ("none", None)


def test_cover_letter_conflict_detection():
    items = build_experience_items(
        [
            {
                "job_title": "Chef",
                "company": "Emirates Palace",
                "start_date": "Sep 2025",
                "end_date": "Mar 2026",
            }
        ]
    )
    assert detect_cv_cover_letter_conflicts(items, "I led the team from Sep 2025 to Mar 2026.") == []
    conflicts = detect_cv_cover_letter_conflicts(
        items, "At Emirates Palace I worked from Jan 2024 to Dec 2024."
    )
    assert conflicts and "Jan 2024 – Dec 2024" in conflicts[0]

    experience = build_experience_items(
        [
            {
                "job_title": "Chef",
                "company": "Emirates Palace",
                "start_date": "Sep 2025",
                "end_date": "Mar 2026",
            }
        ]
    )
    profile = CandidateProfile(
        full_name="Test Candidate",
        headline_role="Chef",
        email="",
        phone="",
        location="",
        summary="",
        experience=experience,
    )
    marked = mark_conflict_review_flags(profile, "At Emirates Palace I worked from Jan 2024.")
    assert marked
    assert profile.experience[0].needs_review is True


def test_build_candidate_profile_from_structured_cv():
    data = {
        "first_name": "Amina",
        "last_name": "Yusuf",
        "email": "amina@example.com",
        "phone": "+971 50 111 2222",
        "current_location": "Dubai, UAE",
        "summary": "Operations leader.",
        "skills": ["Leadership", "Leadership", "P&L"],
        "work_history": [
            {
                "job_title": "Operations Manager",
                "company": "Acme",
                "start_date": "2022-01",
                "end_date": "Present",
                "is_current": True,
                "highlights": ["Cut costs 18%."],
            }
        ],
        "education_items": [
            {"degree": "B.Sc. in Business", "institution": "AUS", "year": "2020"}
        ],
        "languages": ["English", "Arabic"],
    }
    result = build_candidate_profile_from_structured_cv(data, session_id="sid-123")
    assert isinstance(result, ParseCVResponse)
    assert result.session_id == "sid-123"
    profile = result.profile
    assert isinstance(profile, CandidateProfile)
    assert profile.full_name == "Amina Yusuf"
    assert profile.headline_role == "Operations Manager"
    assert profile.skills == ["Leadership", "P&L"]
    assert profile.experience[0].start_date == "Jan 2022"
    assert profile.experience[0].end_date == "Present"
    assert profile.experience[0].additional_date_ranges == []
    assert profile.education == ["B.Sc. in Business, AUS (2020)"]
    assert profile.photo_mode == "none"
    assert profile.photo_url is None


def test_verified_endpoint_returns_ssot_profile(client, auth_headers):
    files = {
        "file": (
            "mock_resume.pdf",
            b"%PDF-1.4 candidate resume data",
            "application/pdf",
        )
    }
    resp = client.post("/api/v1/intake/parse-cv/verified", headers=auth_headers, files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"]
    profile = data["profile"]
    assert profile["full_name"].startswith("Tariq")
    assert profile["photo_mode"] == "none"
    assert profile["experience"]
    for item in profile["experience"]:
        assert item["id"]
        assert item["job_title"]
        assert isinstance(item["additional_date_ranges"], list)
        assert isinstance(item["bullets"], list)
    assert isinstance(data["warnings"], list)


def test_verified_endpoint_rejects_empty_file(client, auth_headers):
    files = {"file": ("empty.pdf", b"", "application/pdf")}
    resp = client.post("/api/v1/intake/parse-cv/verified", headers=auth_headers, files=files)
    assert resp.status_code == 400


def test_submit_intake_and_profile_patch_persist_verified_ssot_and_photo_mode(
    client, auth_headers, db_session, test_user
):
    verified_payload = {
        "full_name": "Nadia Al-Kuwari",
        "headline_role": "Sous Chef",
        "email": test_user.email,
        "phone": "+971 50 777 8899",
        "location": "Abu Dhabi, UAE",
        "summary": "Culinary leader specializing in luxury hospitality.",
        "skills": ["HACCP", "Menu Engineering", "Team Leadership"],
        "experience": [
            {
                "id": "exp-1",
                "job_title": "Chef de Partie",
                "employer": "Emirates Palace Mandarin Oriental",
                "outlet_or_department": "Sand & Koal BBQ Restaurant",
                "location": "Abu Dhabi, UAE",
                "start_date": "Sep 2025",
                "end_date": "Present",
                "additional_date_ranges": ["Jan 2024 – Mar 2025"],
                "bullets": ["Led grill operations across 180-seat beachfront venue."],
                "needs_review": False,
                "review_note": None,
            }
        ],
        "education": ["Culinary Arts Diploma, EAHM (2021)"],
        "languages": ["English", "Arabic"],
        "photo_mode": "uploaded",
        "photo_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    }
    intake_body = {
        "first_name": "Nadia",
        "last_name": "Al-Kuwari",
        "phone": "+971 50 777 8899",
        "current_location": "Abu Dhabi, UAE",
        "target_countries": ["uae"],
        "target_country": "AE",
        "target_job_title": "Sous Chef",
        "target_industry": "Hospitality, Food & Beverage",
        "photo_mode": "uploaded",
        "photo_data": verified_payload["photo_url"],
        "verified_profile": verified_payload,
        "skills_raw": "HACCP, Menu Engineering, Team Leadership",
        "experience_raw": "Chef de Partie at Emirates Palace Mandarin Oriental (Sep 2025 – Present)",
        "education_raw": "Culinary Arts Diploma, EAHM (2021)",
    }
    resp = client.post("/api/v1/intake/submit", headers=auth_headers, json=intake_body)
    assert resp.status_code == 200
    saved = resp.json()
    assert saved["photo_mode"] == "uploaded"
    assert saved["photo_data"] == verified_payload["photo_url"]
    assert saved["verified_profile"]["experience"][0]["employer"] == "Emirates Palace Mandarin Oriental"
    assert saved["work_history"][0]["start_date"] == "Sep 2025"

    # Switching photo_mode to "none" clears photo_data strictly
    patch_resp = client.patch(
        "/api/v1/profile/me",
        headers=auth_headers,
        json={"photo_mode": "none", "photo_data": ""},
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["photo_mode"] == "none"
    assert patched["photo_data"] is None


def test_ssot_consumption_and_cover_letter_conflict_reconciliation(db_session, test_user, monkeypatch):
    from bots.matcher_bot import _clean_profile_for_matching
    from bots.prep_bot import PrepBot
    from models import JobApplication, JobPosting, Profile
    from services.candidate_verification import reconcile_cover_letter_dates

    verified_vp = {
        "full_name": "Nadia Al-Kuwari",
        "headline_role": "Sous Chef",
        "email": test_user.email,
        "phone": "+971 50 777 8899",
        "location": "Abu Dhabi, UAE",
        "summary": "Luxury hospitality culinary specialist.",
        "skills": ["HACCP", "Grill Operations"],
        "experience": [
            {
                "id": "exp-ep",
                "job_title": "Chef de Partie",
                "employer": "Emirates Palace",
                "location": "Abu Dhabi, UAE",
                "start_date": "Sep 2025",
                "end_date": "Mar 2026",
                "additional_date_ranges": [],
                "bullets": ["Managed 180-seat beachfront grill service with 98% guest satisfaction."],
                "needs_review": False,
                "review_note": None,
            }
        ],
        "education": ["Culinary Diploma"],
        "languages": ["English"],
        "photo_mode": "none",
        "photo_url": None,
    }
    profile = Profile(
        user_id=test_user.id,
        first_name="Nadia",
        last_name="Al-Kuwari",
        current_location="Abu Dhabi, UAE",
        target_job_title="Sous Chef",
        skills=["HACCP", "Grill Operations"],
        experience=[{"details": "Stale raw text 2019 - 2020"}],
        work_history=[],
        raw_intake_answers={"photo_mode": "none", "verified_profile": verified_vp},
        completion_percentage=100,
    )
    db_session.add(profile)
    job = JobPosting(
        user_id=test_user.id,
        source="paste",
        job_title="Sous Chef",
        company_name="Jumeirah",
        description_text="Seeking Sous Chef with HACCP and Grill Operations experience in Abu Dhabi.",
        extracted_keywords=["HACCP", "Grill Operations"],
    )
    db_session.add(job)
    db_session.flush()
    app_row = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        fit_score=90,
        matched_skills=["HACCP"],
        missing_skills=[],
    )
    db_session.add(app_row)
    db_session.commit()

    # MatcherBot must consume the verified CandidateProfile employer & normalized dates
    matched_view = _clean_profile_for_matching(profile)
    assert matched_view["work_history"][0]["company"] == "Emirates Palace"
    assert matched_view["work_history"][0]["start_date"] == "Sep 2025"
    assert matched_view["work_history"][0]["end_date"] == "Mar 2026"

    # Standalone reconciliation repairs both range and single-date mismatches
    cp = CandidateProfile.model_validate(verified_vp)
    reconciled, detected, remaining = reconcile_cover_letter_dates(
        "At Emirates Palace I worked from Jan 2024 to Dec 2024 leading grill operations.",
        cp,
    )
    assert detected
    assert remaining == []
    assert "Sep 2025 to Mar 2026" in reconciled
    assert "Jan 2024" not in reconciled

    # PrepBot.generate_package reconciles Cover Letter mismatches automatically & stores warning metadata
    bot = PrepBot(db_session)
    monkeypatch.setattr(
        bot,
        "_generate_cover_letter",
        lambda *args, **kwargs: (
            "December 20, 2026\n\nDear Hiring Manager,\n\n"
            "At Emirates Palace I led grill service from Jan 2024 to Dec 2024.\n\n"
            "Sincerely,\nNadia Al-Kuwari"
        ),
    )
    monkeypatch.setattr(bot, "_generate_brief", lambda *args, **kwargs: "Brief summary.")
    bot.generate_package(test_user, profile, app_row)

    cl_asset = next(a for a in app_row.assets if a.asset_type == "cover_letter" and a.is_current)
    cv_asset = next(a for a in app_row.assets if a.asset_type == "cv" and a.is_current)
    assert cv_asset.content_json["work_history"][0]["company"] == "Emirates Palace"
    assert cv_asset.content_json["work_history"][0]["start_date"] == "Sep 2025"
    assert "Sep 2025 to Mar 2026" in cl_asset.content_text
    assert "Jan 2024" not in cl_asset.content_text
    assert bot.last_verification_warnings
    assert app_row.line_manager_info["verification_warnings"]


def test_cover_letter_photo_mode_none_enforced_in_pdf_and_docx():
    import io
    import zipfile
    from services.docx_service import generate_cover_letter_docx
    from services.pdf_service import generate_asset_pdf, generate_cover_letter_pdf

    tiny_png_b64 = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    cl_text = "Dear Hiring Manager,\n\nI am excited to apply for Sous Chef at Jumeirah.\n\nSincerely,\nNadia"

    # photo_mode="none" must omit embedded images even when photo_data is supplied
    pdf_none = generate_cover_letter_pdf(
        cl_text,
        candidate_name="Nadia",
        target_role="Sous Chef",
        target_company="Jumeirah",
        photo_data=tiny_png_b64,
        photo_mode="none",
    )
    pdf_asset_none = generate_asset_pdf(
        "cover_letter",
        cl_text,
        target_role="Sous Chef",
        target_company="Jumeirah",
        candidate_name="Nadia",
        photo_data=tiny_png_b64,
        photo_mode="none",
    )
    pdf_with_photo = generate_cover_letter_pdf(
        cl_text,
        candidate_name="Nadia",
        target_role="Sous Chef",
        target_company="Jumeirah",
        photo_data=tiny_png_b64,
        photo_mode="uploaded",
    )
    assert b"/Subtype /Image" not in pdf_none
    assert b"/Subtype /Image" not in pdf_asset_none
    assert b"/Subtype /Image" in pdf_with_photo

    # Stock URL must also be blocked even if photo_mode="uploaded"
    pdf_stock = generate_cover_letter_pdf(
        cl_text,
        candidate_name="Nadia",
        photo_data="https://images.unsplash.com/photo-123.jpg",
        photo_mode="uploaded",
    )
    assert b"/Subtype /Image" not in pdf_stock

    docx_none = generate_cover_letter_docx(
        cl_text,
        candidate_name="Nadia",
        target_role="Sous Chef",
        target_company="Jumeirah",
        photo_data=tiny_png_b64,
        photo_mode="none",
    )
    docx_with_photo = generate_cover_letter_docx(
        cl_text,
        candidate_name="Nadia",
        target_role="Sous Chef",
        target_company="Jumeirah",
        photo_data=tiny_png_b64,
        photo_mode="uploaded",
    )
    with zipfile.ZipFile(io.BytesIO(docx_none)) as z_none:
        assert not any(name.startswith("word/media/") for name in z_none.namelist())
    with zipfile.ZipFile(io.BytesIO(docx_with_photo)) as z_photo:
        assert any(name.startswith("word/media/") for name in z_photo.namelist())
