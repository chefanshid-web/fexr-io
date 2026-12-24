"""
tests/test_zero_api_manager_enrichment.py
-----------------------------------------
Tests zero-API-cost Line Manager email pattern inference, MX validation,
LinkedIn People search URL generation, SMTP_USER reputation protection, and
end-to-end /unlock-manager response fields for UAE employers.
"""

from unittest.mock import patch

from bots import network_bot
from bots.network_bot import (
    _DOMAIN_PATTERN_CACHE,
    _MX_CACHE,
    build_linkedin_people_search_url,
    derive_domain_from_company,
    format_email_by_pattern,
)
from models import JobApplication, JobPosting, Profile, User
from services.auth_service import create_access_token
from services.email_service import EmailService


def test_zero_api_unlock_manager_returns_mx_pattern_linkedin_and_followup(client, db_session):
    _DOMAIN_PATTERN_CACHE.clear()
    _MX_CACHE.clear()

    user = User(
        email="uae.candidate@gmail.com",
        credits=5,
        contact_credits=3,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Amira",
        last_name="Al-Mansoori",
        skills=["Python", "FastAPI", "PostgreSQL"],
        target_job_title="Backend Engineer",
    )
    db_session.add(profile)

    posting = JobPosting(
        user_id=user.id,
        source="hunter",
        job_title="Backend Engineer",
        company_name="Careem",
        description_text="Python / FastAPI distributed systems in Dubai.",
        extracted_keywords=["Python", "FastAPI"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        fit_score=91,
        matched_skills=["Python", "FastAPI"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    xray_person = {
        "name": "Tariq Al-Mansoor",
        "first_name": "Tariq",
        "last_name": "Al-Mansoor",
        "title": "Engineering Manager",
        "linkedin_url": "https://www.linkedin.com/in/tariq-al-mansoor-careem",
        "email": "",
        "organization": {"primary_domain": "careem.com"},
        "provider": "public_linkedin_xray",
    }
    with patch.object(
        network_bot,
        "search_public_linkedin_xray",
        return_value=xray_person,
    ), patch.object(
        network_bot,
        "detect_email_pattern_sync",
        return_value={"domain": "careem.com", "pattern": "f.last", "emails_found": ["s.khan@careem.com"], "pages_scanned": 2},
    ), patch.object(
        network_bot,
        "verify_domain_mx",
        return_value={"mx_valid": True, "mx_records": ["aspmx.l.google.com"], "reason": "mx_active"},
    ):
        resp = client.post(
            f"/api/v1/applications/{application.id}/unlock-manager",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["mx_valid"] is True
    assert data["email_pattern"] == "f.last"
    assert data["verification_tier"] == "inferred_unverified"
    assert data["verification_status"] == "inferred_unverified"
    assert data["email"] == "t.almansoor@careem.com"
    assert data["linkedin_search_url"].startswith("https://www.linkedin.com/search/results/people/?keywords=")
    assert "Careem" in data["linkedin_search_url"]
    assert data["official_careers_url"] == "https://www.careem.com/careers"
    assert data["drafted_message"]
    assert data["followup_message"]
    assert "quick bump" in data["followup_message"].lower()
    assert data["credit_refunded"] is False


def test_domain_derivation_formatting_and_smtp_reputation_protection():
    assert derive_domain_from_company("Emirates NBD") == "emiratesnbd.com"
    assert derive_domain_from_company("Cleveland Clinic Abu Dhabi") == "clevelandclinicabudhabi.ae"
    assert format_email_by_pattern("Tariq", "Al-Mansoor", "careem.com", pattern="f.last") == "t.almansoor@careem.com"
    assert "Engineering+Manager" in build_linkedin_people_search_url("Careem", "Engineering Manager")

    # App SMTP_USER must never be called for cold outreach when paid relays are unconfigured
    with patch("services.email_service.is_resend_configured", return_value=False), \
         patch("services.email_service.is_smtp_configured", return_value=True), \
         patch("services.email_service.send_smtp_email") as smtp_mock:
        res = EmailService.send_outreach_email(
            to_email="t.almansoor@careem.com",
            subject="quick note re: Backend Engineer at Careem",
            body_text="Hey Tariq, saw Careem is hiring.",
        )

    smtp_mock.assert_not_called()
    assert res["sent"] is False
    assert res["provider"] == "user_gmail_handoff"


def test_public_linkedin_xray_and_port25_blocked_graceful_fallback():
    from bots.network_bot import NetworkBot, verify_email_with_mx_and_smtp_fallback

    _DOMAIN_PATTERN_CACHE.clear()
    _MX_CACHE.clear()

    with patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"], "reason": "mx_active"}), \
         patch("smtplib.SMTP", side_effect=OSError("Port 25 blocked on cloud host")):
        mx_res = verify_email_with_mx_and_smtp_fallback("maya.mansoori@careem.com")
    assert mx_res["mx_valid"] is True
    assert mx_res["valid"] is True
    assert mx_res["smtp_checked"] is False
    assert mx_res["reason"] == "mx_active_smtp_port25_blocked_fallback"

    xray_person = {
        "name": "Maya Mansoori",
        "first_name": "Maya",
        "last_name": "Mansoori",
        "title": "Engineering Manager",
        "linkedin_url": "https://www.linkedin.com/in/maya-mansoori",
        "email": "",
        "organization": {"primary_domain": "careem.com"},
        "provider": "public_linkedin_xray",
    }
    bot = NetworkBot()
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch.object(bot, "_search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=xray_person), \
         patch("bots.network_bot.detect_email_pattern_sync", return_value={"domain": "careem.com", "pattern": "f.last"}), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}):
        mgr = bot.find_line_manager("Careem", "Backend Engineer")

    assert mgr["name"] == "Maya Mansoori"
    assert mgr["linkedin_url"] == "https://www.linkedin.com/in/maya-mansoori"
    assert mgr["email"] == "m.mansoori@careem.com"
    assert mgr["mx_valid"] is True
    assert mgr["email_pattern"] == "f.last"
