"""
tests/test_security_and_hardening.py
------------------------------------
Regression tests for Part 1 Full-App Audit fixes:
  1. /ats-check owned-session authorization (anonymous caller cannot read/export user session).
  2. /auth/logout returns 200 cleanly (fixes NameError 500 regression).
  3. /auth/verify-otp rate-limit brute-force protection.
  4. /applications/{id}/unlock honors active PRO_MONTHLY subscription without 10 AED paywall.
  5. Streaming upload limit aborts >10MB payloads with HTTP 413.
  6. CORS restricts wildcard subdomains strictly to flexir-ai.pages.dev.
  7. Support ticket creation prevents linking to another user's application_id.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import patch

import pytest
from starlette.datastructures import UploadFile

from enums import ApplicationStatus, PlanType
from models import CVSession, JobApplication, JobPosting, Profile, User
from services.rate_limiter import rate_limiter, read_upload_with_limit


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.clear()
    yield
    rate_limiter.clear()


def test_ats_check_owned_session_blocks_anonymous_and_other_users(
    client, db_session, test_user, auth_headers
):
    owned_session = CVSession(
        user_id=test_user.id,
        status="READY",
        target_role="Operations Specialist",
        target_market="UAE/GCC",
        page_mode="1-page",
        original_filename="private_cv.pdf",
        locked_facts={
            "full_name": "Secret Candidate",
            "phone": "+971 50 111 2222",
            "email": "secret@example.com",
            "location": "Dubai, UAE",
            "company_names": ["Secret Corp"],
            "school_names": ["UAE University"],
        },
        raw_cv={},
        final_cv={},
        score_breakdown={"before_total": 40, "after_total": 85, "dimensions": [], "deductions": []},
    )
    db_session.add(owned_session)
    db_session.commit()
    db_session.refresh(owned_session)

    # Unauthenticated caller must receive 401 (never leak PII)
    anon_get = client.get(f"/api/v1/ats-check/sessions/{owned_session.id}")
    assert anon_get.status_code == 401

    anon_pdf = client.get(f"/api/v1/ats-check/sessions/{owned_session.id}/export.pdf")
    assert anon_pdf.status_code == 401

    # Different authenticated user must receive 403
    other = User(email="other_user@example.com", is_active=True)
    db_session.add(other)
    db_session.commit()
    db_session.refresh(other)
    from services.auth_service import create_access_token

    other_headers = {"Authorization": f"Bearer {create_access_token(subject=str(other.id))}"}
    other_get = client.get(f"/api/v1/ats-check/sessions/{owned_session.id}", headers=other_headers)
    assert other_get.status_code == 403

    # Owner succeeds
    owner_get = client.get(f"/api/v1/ats-check/sessions/{owned_session.id}", headers=auth_headers)
    assert owner_get.status_code == 200
    assert owner_get.json()["locked_facts"]["full_name"] == "Secret Candidate"


def test_auth_logout_does_not_500_and_revokes_refresh_token(client, db_session, test_user):
    from services.auth_service import create_refresh_token

    rt = create_refresh_token(db_session, test_user.id)
    res = client.post("/api/v1/auth/logout", json={"refresh_token": rt})
    assert res.status_code == 200
    assert res.json()["message"] == "Logged out successfully."

    # Empty body logout also returns 200 cleanly
    res_empty = client.post("/api/v1/auth/logout")
    assert res_empty.status_code == 200


def test_verify_otp_rate_limits_brute_force(client):
    from config import settings

    admin_email = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
    for i in range(10):
        resp = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": admin_email, "code": f"{100000 + i}"},
        )
        assert resp.status_code == 400

    blocked = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": admin_email, "code": "999999"},
    )
    assert blocked.status_code == 429


def test_pro_monthly_subscriber_unlocks_application_without_paying_10_aed(
    client, db_session, test_user, auth_headers
):
    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    test_user.subscription_tier = PlanType.PRO_MONTHLY
    test_user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=15)
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Operations Lead",
        company_name="Careem",
        description_text="Manage operations across Dubai hubs.",
        source_url="https://careers.careem.com/ops",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
        is_unlocked=False,
    )
    db_session.add(app)
    db_session.commit()

    with patch("bots.head_bot.HeadBot.process_application_ready", return_value=True):
        res = client.post(
            f"/api/v1/applications/{app.id}/unlock",
            json={"add_manager": False},
            headers=auth_headers,
        )
    assert res.status_code == 200
    body = res.json()
    assert body["is_unlocked"] is True
    assert body["payment_required"] is False


def test_cors_blocks_arbitrary_pages_dev_subdomains_and_allows_flexir(client):
    evil_preflight = client.options(
        "/health",
        headers={
            "Origin": "https://evil-phishing.pages.dev",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert evil_preflight.headers.get("access-control-allow-origin") != "https://evil-phishing.pages.dev"

    valid_preflight = client.options(
        "/health",
        headers={
            "Origin": "https://flexir-ai.pages.dev",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert valid_preflight.headers.get("access-control-allow-origin") == "https://flexir-ai.pages.dev"


def test_support_ticket_rejects_foreign_application_id(
    client, db_session, test_user, auth_headers
):
    stranger = User(email="stranger2@example.com", is_active=True)
    db_session.add(stranger)
    db_session.commit()
    db_session.refresh(stranger)

    job = JobPosting(
        user_id=stranger.id,
        job_title="Private Role",
        company_name="Confidential",
        description_text="Private job description.",
    )
    db_session.add(job)
    db_session.commit()

    foreign_app = JobApplication(
        user_id=stranger.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
    )
    db_session.add(foreign_app)
    db_session.commit()

    res = client.post(
        "/api/v1/support/ticket",
        json={
            "subject": "Attempting foreign link",
            "message": "Should fail because I do not own this application.",
            "application_id": str(foreign_app.id),
        },
        headers=auth_headers,
    )
    assert res.status_code == 404


def test_streaming_upload_reader_rejects_oversized_payload():
    import asyncio
    from fastapi import HTTPException

    upload = UploadFile(filename="big.pdf", file=BytesIO(b"x" * 2048))
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(read_upload_with_limit(upload, max_bytes=1024, chunk_size=256))
    assert exc_info.value.status_code == 413
