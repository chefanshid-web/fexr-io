"""
tests/test_simulation.py
------------------------
Unit tests for Assessment Prep Pack Simulation Mode:
- Initial tough scenario question generation
- Voice transcript response processing & follow-up generation
- 100% Free feature verification (zero credit deduction even with 0 credits)
- User authorization & security isolation
"""

import uuid
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from enums import ApplicationStatus, PlanType
from models import JobApplication, JobPosting, Profile, User
from services.auth_service import create_access_token


def test_simulation_initial_question(client: TestClient, db_session: Session):
    """
    Verifies that calling POST /applications/{id}/simulate-reply with empty
    user_message or START_SIMULATION returns the opening tough scenario question.
    """
    user = User(
        email="sim_user_1@example.com",
        credits=3,
        subscription_tier=PlanType.FREE,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(subject=str(user.id))

    job = JobPosting(
        user_id=user.id,
        job_title="VP of Sales",
        company_name="Careem",
        description_text="Leading regional sales operations across UAE and KSA.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        fit_score=85,
    )
    db_session.add(app)
    db_session.commit()

    with patch("api.v1.applications._call_simulation_llm", return_value="Welcome. Tell me how you would restructure a 50-person sales organization experiencing 30% pipeline churn in Riyadh."):
        res = client.post(
            f"/api/v1/applications/{app.id}/simulate-reply",
            json={"user_message": "START_SIMULATION", "conversation_history": []},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert res.status_code == 200
    data = res.json()
    assert "restructure" in data["response"]
    assert data["application_id"] == str(app.id)

    # Verify FREE: 0 credits deducted
    db_session.refresh(user)
    assert user.credits == 3


def test_simulation_follow_up_exchange(client: TestClient, db_session: Session):
    """
    Verifies that providing conversation_history and candidate user_message
    prompts Gemini to challenge the answer and ask a tough follow-up.
    """
    user = User(
        email="sim_user_2@example.com",
        credits=5,
        subscription_tier=PlanType.FREE,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(subject=str(user.id))

    job = JobPosting(
        user_id=user.id,
        job_title="Lead Data Engineer",
        company_name="Tamara",
        description_text="High-throughput payment streaming pipelines.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        fit_score=90,
    )
    db_session.add(app)
    db_session.commit()

    history = [
        {
            "role": "interviewer",
            "content": "How would you handle backpressure during a Black Friday flash sale with 100k events/second?",
        }
    ]
    candidate_answer = "I would implement Kafka partition scaling and apply adaptive rate limiting on edge API gateways."

    with patch("api.v1.applications._call_simulation_llm", return_value="Rate limiting drops customer transactions during peak revenue. How do you prevent data loss without sacrificing order throughput?"):
        res = client.post(
            f"/api/v1/applications/{app.id}/simulate-reply",
            json={"user_message": candidate_answer, "conversation_history": history},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert res.status_code == 200
    data = res.json()
    assert "Rate limiting drops customer transactions" in data["response"]
    assert data["application_id"] == str(app.id)

    # Verify FREE: credits remained 5
    db_session.refresh(user)
    assert user.credits == 5


def test_simulation_free_for_zero_credits(client: TestClient, db_session: Session):
    """
    CRITICAL REQUIREMENT: Simulation Mode is completely FREE.
    Even with 0 credits and on the Free tier, candidate must NOT be blocked by HTTP 402.
    """
    user = User(
        email="zero_credit_candidate@example.com",
        credits=0,
        subscription_tier=PlanType.FREE,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(subject=str(user.id))

    job = JobPosting(
        user_id=user.id,
        job_title="Operations Supervisor",
        company_name="Noon",
        description_text="Fulfillment center warehouse operations.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        fit_score=70,
    )
    db_session.add(app)
    db_session.commit()

    with patch("api.v1.applications._call_simulation_llm", return_value="What immediate triage steps do you take when inventory reconciliation fails during night shift?"):
        res = client.post(
            f"/api/v1/applications/{app.id}/simulate-reply",
            json={"user_message": "", "conversation_history": []},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert res.status_code == 200
    assert "triage steps" in res.json()["response"]

    db_session.refresh(user)
    assert user.credits == 0


def test_simulation_unauthorized_application(client: TestClient, db_session: Session):
    """
    Verifies that a user cannot access simulation mode for another user's application.
    """
    owner = User(email="owner@example.com", credits=1)
    other_user = User(email="other@example.com", credits=1)
    db_session.add_all([owner, other_user])
    db_session.commit()

    job = JobPosting(
        user_id=owner.id,
        job_title="Accountant",
        company_name="Corp",
        description_text="Accounting and financial audit role.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(user_id=owner.id, job_posting_id=job.id)
    db_session.add(app)
    db_session.commit()

    other_token = create_access_token(subject=str(other_user.id))

    res = client.post(
        f"/api/v1/applications/{app.id}/simulate-reply",
        json={"user_message": "Hello"},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert res.status_code == 404
