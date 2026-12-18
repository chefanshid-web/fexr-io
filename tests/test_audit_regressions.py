"""
tests/test_audit_regressions.py
------------------------------
Regression tests covering security, persistence, PDF escaping,
profile-derived naming, and download/entitlement fixes from the full-stack audit.
"""

from decimal import Decimal
from unittest.mock import patch

from config import settings
from models import (
    ApplicationStatus,
    JobApplication,
    JobPosting,
    PaymentTransaction,
    PreparedAsset,
)


def test_checkout_rejects_missing_or_unknown_tier_and_ignores_client_amount(
    client, db_session, auth_headers, test_user
):
    missing_tier_res = client.post(
        "/api/v1/payments/checkout",
        json={
            "plan_type": "starter",
            "provider": "stripe",
            "amount": 1.0,
            "currency": "AED",
            "credits": 999,
        },
        headers=auth_headers,
    )
    assert missing_tier_res.status_code == 400

    unknown_tier_res = client.post(
        "/api/v1/payments/checkout",
        json={
            "plan_type": "starter",
            "provider": "stripe",
            "amount": 1.0,
            "currency": "AED",
            "credits": 999,
            "purchase_tier": "invalid_custom_tier",
        },
        headers=auth_headers,
    )
    assert unknown_tier_res.status_code == 400

    valid_res = client.post(
        "/api/v1/payments/checkout",
        json={
            "plan_type": "pro_monthly",
            "provider": "stripe",
            "amount": 1.0,
            "currency": "AED",
            "credits": 9999,
            "purchase_tier": "tier_single_unlock_10",
        },
        headers=auth_headers,
    )
    assert valid_res.status_code == 200
    tx = (
        db_session.query(PaymentTransaction)
        .filter(PaymentTransaction.user_id == test_user.id)
        .one()
    )
    # Server enforces PRICING_TIERS["tier_single_unlock_10"] (10.00 AED + 1.50 gateway fee = 11.50)
    assert tx.purchase_tier == "tier_single_unlock_10"
    assert tx.amount == Decimal("11.500") or tx.amount == Decimal("11.50")
    assert tx.vacancy_credits_granted == 10
    assert tx.credits_granted == 10


def test_tap_webhook_rejects_unsigned_when_secret_empty(client, monkeypatch):
    monkeypatch.setattr(settings, "TAP_WEBHOOK_SECRET", "")
    res = client.post(
        "/api/v1/payments/webhook/tap",
        json={"id": "chg_unverified", "status": "CAPTURED"},
    )
    assert res.status_code in (400, 401, 403)


def test_merge_cv_updates_persists_skills_work_and_education_across_reload(
    client, db_session, auth_headers, test_profile
):
    parsed_payload = {
        "skills": ["IFRS", "SAP FICO"],
        "experience_json": [
            {
                "title": "Finance Controller",
                "company": "Emirates Logistics",
                "location": "Dubai",
                "duration": "2022 - Present",
                "details": "Led monthly consolidation for 4 GCC entities.",
            }
        ],
        "education_json": [
            {
                "degree": "BSc Accounting & Finance",
                "institution": "Dubai Business School",
                "year": "2018",
            }
        ],
    }

    with patch(
        "bots.questionnaire_bot.QuestionnaireBot.parse_uploaded_cv",
        return_value=parsed_payload,
    ):
        res = client.post(
            "/api/v1/profile/merge-cv",
            files={"file": ("updated_cv.txt", b"Updated Finance Controller CV", "text/plain")},
            headers=auth_headers,
        )

    assert res.status_code == 200
    body = res.json()
    assert "IFRS" in body["updated_skills"]
    assert body["merged_skills"] >= 2
    assert body["merged_roles"] == 1
    assert body["merged_education"] == 1

    # Force a fresh DB load to confirm SQLAlchemy JSON mutation tracking persisted
    db_session.expire_all()
    me_res = client.get("/api/v1/profile/me", headers=auth_headers)
    assert me_res.status_code == 200
    profile_data = me_res.json()
    assert "IFRS" in profile_data["skills"]
    assert "SAP FICO" in profile_data["skills"]
    assert any(w.get("company") == "Emirates Logistics" for w in profile_data["work_history"])
    assert any(
        e.get("degree") == "BSc Accounting & Finance" and e.get("id")
        for e in profile_data["education_history"]
    )


def test_generate_prep_pack_pdf_escapes_xml_special_characters():
    from services.pdf_service import generate_prep_pack_pdf

    raw_prep = (
        "## Assessment & Screening Guide\n"
        "- How do you compare R&D > OpEx & capex < $500k?\n"
        "- Explain EBITDA & cashflow <Q4> tradeoffs.\n"
    )
    pdf_bytes = generate_prep_pack_pdf(
        prep_content=raw_prep,
        target_role="Strategy & Ops Lead <GCC>",
        target_company="Al Futtaim & Partners",
    )
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF")


def test_head_bot_and_matched_jobs_succeed_without_user_full_name(
    client, db_session, auth_headers, test_user, test_profile
):
    from bots.head_bot import HeadBot

    job = JobPosting(
        user_id=test_user.id,
        source="manual",
        job_title="Senior Product Manager",
        company_name="Careem",
        location="Dubai, UAE",
        description_text="Own marketplace growth metrics and UAE product roadmap.",
        extracted_keywords=["Product", "SQL"],
    )
    db_session.add(job)
    db_session.flush()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        fit_score=86,
        is_unlocked=True,
        has_unlocked_manager=False,
    )
    db_session.add(app)
    db_session.flush()

    asset = PreparedAsset(
        application_id=app.id,
        asset_type="cv",
        version=1,
        is_current=True,
        content_text="# Ahmed Al-Mansoor\nSenior Product Manager",
        ats_score=88,
    )
    db_session.add(asset)
    db_session.commit()

    with patch("services.email_service.send_package_email", return_value=True) as mock_send:
        HeadBot(db_session).process_application_ready(app)
    mock_send.assert_called_once()
    assert mock_send.call_args.kwargs["candidate_name"] == "Ahmed Al-Mansoor"

    matched_res = client.get("/api/v1/applications/matched-jobs", headers=auth_headers)
    assert matched_res.status_code == 200
    assert matched_res.json()["candidate_name"] == "Ahmed Al-Mansoor"


def test_download_pdf_returns_latest_v2_and_blocks_locked_app_even_with_cv_unlock(
    client, db_session, auth_headers, test_user, test_profile
):
    # Profile CV PDF unlock must NOT unlock job-specific application downloads
    test_profile.cv_download_unlocked = True

    job = JobPosting(
        user_id=test_user.id,
        source="manual",
        job_title="Solutions Architect",
        company_name="G42",
        location="Abu Dhabi, UAE",
        description_text="Cloud architecture and governance.",
        extracted_keywords=["AWS", "Architecture"],
    )
    db_session.add(job)
    db_session.flush()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        fit_score=80,
        is_unlocked=False,
    )
    db_session.add(app)
    db_session.flush()

    v1 = PreparedAsset(
        application_id=app.id,
        asset_type="cv",
        version=1,
        is_current=False,
        content_text="OLD_V1_MARKER",
        ats_score=75,
    )
    v2 = PreparedAsset(
        application_id=app.id,
        asset_type="cv",
        version=2,
        is_current=True,
        content_text="LATEST_V2_MARKER",
        ats_score=91,
    )
    db_session.add_all([v1, v2])
    db_session.commit()

    locked_res = client.get(f"/api/v1/applications/{app.id}/download-pdf/cv", headers=auth_headers)
    assert locked_res.status_code == 402

    app.is_unlocked = True
    db_session.commit()

    with patch("api.v1.applications.generate_asset_pdf", return_value=b"%PDF-1.4\n%%EOF") as mock_pdf:
        ok_res = client.get(f"/api/v1/applications/{app.id}/download-pdf/cv", headers=auth_headers)

    assert ok_res.status_code == 200
    assert mock_pdf.call_args.kwargs["content_text"] == "LATEST_V2_MARKER"
