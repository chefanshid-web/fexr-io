"""
tests/test_recruiter_portal.py
------------------------------
Covers the recruiter/employer portal: company onboarding, job posting, the
candidate pipeline, stage moves, and per-contact (credit-metered) unlocking.
"""

import pytest
from sqlalchemy.orm import Session

from models import User
from services.auth_service import create_access_token, get_password_hash


def _auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}


def _make_user(db: Session, email: str, **kwargs) -> User:
    user = User(
        email=email,
        hashed_password=get_password_hash("TestPassword123!"),
        is_active=True,
        **kwargs,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def recruiter(db_session: Session) -> User:
    return _make_user(db_session, "recruiter@acme.ae")


@pytest.fixture
def recruiter_headers(recruiter: User) -> dict[str, str]:
    return _auth_headers(recruiter)


def _onboard(client, headers, company="Acme Talent"):
    return client.post(
        "/api/v1/recruiter/onboard",
        headers=headers,
        json={"company_name": company, "location": "Dubai, UAE", "industry": "Technology"},
    )


def test_onboard_creates_profile_and_sets_role(client, db_session, recruiter, recruiter_headers):
    res = _onboard(client, recruiter_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["company_name"] == "Acme Talent"

    db_session.refresh(recruiter)
    assert recruiter.role == "recruiter"
    assert recruiter.recruiter_profile is not None


def test_me_returns_profile_and_stats(client, recruiter_headers):
    _onboard(client, recruiter_headers)
    res = client.get("/api/v1/recruiter/me", headers=recruiter_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["has_profile"] is True
    assert body["profile"]["company_name"] == "Acme Talent"
    assert body["stats"]["total_jobs"] == 0


def test_job_creation_allows_multiple_open_jobs(client, recruiter_headers):
    _onboard(client, recruiter_headers)

    first = client.post(
        "/api/v1/recruiter/jobs",
        headers=recruiter_headers,
        json={
            "title": "Senior Backend Engineer",
            "description": "Build scalable GCC payment systems.",
            "requirements": ["Python", "FastAPI"],
            "status": "open",
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "open"

    second = client.post(
        "/api/v1/recruiter/jobs",
        headers=recruiter_headers,
        json={
            "title": "Data Analyst",
            "description": "Own the analytics pipeline for the GCC market.",
            "status": "open",
        },
    )
    assert second.status_code == 201, second.text

    listed = client.get("/api/v1/recruiter/jobs", headers=recruiter_headers).json()
    assert len(listed) == 2


def test_invite_candidate_masks_contact(
    client, db_session, recruiter, recruiter_headers, test_user, test_profile
):
    _onboard(client, recruiter_headers)
    job = client.post(
        "/api/v1/recruiter/jobs",
        headers=recruiter_headers,
        json={
            "title": "Backend Engineer",
            "description": "Python heavy role for the Dubai office.",
            "requirements": ["Python", "FastAPI"],
            "status": "open",
        },
    ).json()

    invite = client.post(
        f"/api/v1/recruiter/jobs/{job['id']}/candidates",
        headers=recruiter_headers,
        json={"email": test_user.email},
    )
    assert invite.status_code == 201, invite.text
    body = invite.json()
    assert body["contact_locked"] is True
    assert body["contact"] is None
    assert body["match_score"] == 100  # both requirements matched

    detail = client.get(f"/api/v1/recruiter/jobs/{job['id']}", headers=recruiter_headers)
    assert detail.status_code == 200
    assert len(detail.json()["candidates"]) == 1


def test_unlock_contact_meters_contact_credits(
    client, db_session, recruiter, recruiter_headers, test_user, test_profile
):
    _onboard(client, recruiter_headers)
    job = client.post(
        "/api/v1/recruiter/jobs",
        headers=recruiter_headers,
        json={
            "title": "Backend Engineer",
            "description": "Python heavy role for the Dubai office.",
            "status": "open",
        },
    ).json()
    invite = client.post(
        f"/api/v1/recruiter/jobs/{job['id']}/candidates",
        headers=recruiter_headers,
        json={"email": test_user.email},
    ).json()

    # No credits yet -> 402 so the UI can route to a top-up.
    blocked = client.post(
        f"/api/v1/recruiter/candidates/{invite['id']}/unlock",
        headers=recruiter_headers,
    )
    assert blocked.status_code == 402

    # Top up one contact credit and retry.
    recruiter.contact_credits = 1
    db_session.commit()

    unlocked = client.post(
        f"/api/v1/recruiter/candidates/{invite['id']}/unlock",
        headers=recruiter_headers,
    )
    assert unlocked.status_code == 200, unlocked.text
    body = unlocked.json()
    assert body["contact_locked"] is False
    assert body["contact"]["email"] == test_user.email

    db_session.refresh(recruiter)
    assert recruiter.contact_credits == 0


def test_stage_update_and_candidate_self_apply(client, db_session, recruiter, recruiter_headers, test_user, auth_headers):
    _onboard(client, recruiter_headers)
    job = client.post(
        "/api/v1/recruiter/jobs",
        headers=recruiter_headers,
        json={
            "title": "Operations Lead",
            "description": "Lead operations across the GCC region.",
            "status": "open",
        },
    ).json()

    applied = client.post(f"/api/v1/recruiter/jobs/{job['id']}/apply", headers=auth_headers)
    assert applied.status_code == 201, applied.text
    assert applied.json()["source"] == "applied"
    link_id = applied.json()["id"]

    moved = client.patch(
        f"/api/v1/recruiter/candidates/{link_id}",
        headers=recruiter_headers,
        json={"stage": "shortlisted", "note": "Great GCC exposure."},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["stage"] == "shortlisted"
    assert moved.json()["note"] == "Great GCC exposure."

    me = client.get("/api/v1/recruiter/me", headers=recruiter_headers).json()
    assert me["stats"]["total_candidates"] == 1
    assert me["stats"]["shortlisted"] == 1


def test_non_recruiter_blocked_from_jobs(client, auth_headers):
    res = client.get("/api/v1/recruiter/jobs", headers=auth_headers)
    assert res.status_code == 403
