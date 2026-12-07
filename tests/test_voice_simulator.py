"""
tests/test_voice_simulator.py
-----------------------------
Integration & unit tests for the Voice-Interactive AI Mock Interview Simulator:
  - Session creation from an unlocked JobApplication (5 GCC questions, Q1 immediate)
  - Standalone target role session creation
  - 5-question progression, Gemini JSON & deterministic STAR rubric grading + rewrites
  - Final scorecard computation, persistence (GET /simulator/{session_id}), and security isolation
"""

import json
from unittest.mock import patch

from enums import ApplicationStatus, PlanType
from models import JobApplication, JobPosting, PreparedAsset, Profile, User
from services.auth_service import create_access_token


def test_voice_simulator_unlocked_job_5_question_progression_and_scorecard(client, db_session):
    user = User(
        email="voice.candidate@gmail.com",
        role="user",
        credits=2,
        subscription_tier=PlanType.FREE,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Tariq",
        last_name="Mansoor",
        current_location="Dubai, UAE",
        target_job_title="Sales Executive",
        skills=["B2B Enterprise Sales", "CRM", "Contract Negotiation"],
        experience=[{"title": "Sales Executive", "details": "Delivered 120% quota in UAE."}],
        education=[{"degree": "BBA", "institution": "AUD"}],
        completion_percentage=90,
    )
    db_session.add(profile)

    job = JobPosting(
        user_id=user.id,
        job_title="Sales Executive",
        company_name="Majid Al Futtaim",
        description_text="Own enterprise B2B accounts, CRM pipeline conversion, and regional revenue growth in Dubai.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        is_unlocked=True,
        fit_score=93,
        matched_skills=["B2B Enterprise Sales", "CRM"],
    )
    db_session.add(app)
    db_session.commit()

    cv_asset = PreparedAsset(
        application_id=app.id,
        asset_type="cv",
        content_text="# Tariq Mansoor\nSales Executive\nB2B Enterprise Sales, CRM",
        ats_score=94,
        is_current=True,
    )
    db_session.add(cv_asset)
    db_session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    # 1. Start 5-question session from unlocked application
    start_res = client.post(
        "/api/v1/simulator/start",
        headers=headers,
        json={"application_id": str(app.id), "difficulty": "executive"},
    )
    assert start_res.status_code == 200, start_res.text
    start_data = start_res.json()
    session_id = start_data["session_id"]
    assert start_data["application_id"] == str(app.id)
    assert start_data["target_role"] == "Sales Executive"
    assert start_data["company_name"] == "Majid Al Futtaim"
    assert start_data["total_questions"] == 5
    assert start_data["current_question_number"] == 1
    assert len(start_data["questions"]) == 5
    assert start_data["current_question"]["index"] == 1
    assert "Sales Executive" in start_data["current_question"]["question"]

    # 2. Answer Questions 1-4 (deterministic STAR fallback) and Question 5 (mocked Gemini JSON)
    sample_answers = [
        "When my key retail client in Dubai paused renewal last quarter, I led a value workshop, renegotiated SLAs, and closed a 450,000 AED annual contract at 18% margin.",
        "During a tough procurement pushback in Riyadh, I aligned finance and operations stakeholders within 48 hours and delivered phased onboarding that protected 100% of our KPI target.",
        "I run daily CRM pipeline hygiene in Salesforce, tracking conversion ratios across every deal stage to keep forecast accuracy above 92%.",
        "Across multicultural GCC teams, I set clear weekly governance checkpoints and bilingual executive summaries so delivery stays predictable under tight deadlines.",
    ]

    for idx, ans in enumerate(sample_answers, start=1):
        ans_res = client.post(
            f"/api/v1/simulator/{session_id}/answer",
            headers=headers,
            json={"answer_text": ans, "audio_duration_seconds": 19.5},
        )
        assert ans_res.status_code == 200, ans_res.text
        d = ans_res.json()
        assert d["question_index"] == idx
        assert d["is_completed"] is False
        assert d["current_question_number"] == idx + 1
        assert d["next_question"]["index"] == idx + 1
        assert 0 <= d["evaluation"]["score"] <= 100
        assert len(d["evaluation"]["strengths"]) >= 1
        assert d["evaluation"]["improvement_tip"]
        assert d["evaluation"]["star_rewrite"]

    gemini_eval_json = json.dumps({
        "score": 91,
        "strengths": ["Strong 90-day GCC revenue plan", "Clear executive KPI ownership"],
        "improvement_tip": "Mention exact enterprise pipeline targets for Q1.",
        "star_rewrite": "In my first 90 days as Sales Executive at Majid Al Futtaim, I would audit top 20 dormant accounts, align CRM cadence with regional leads, and close 2 flagship renewals worth 600k AED.",
    })
    with patch("bots.prep_bot.PrepBot._call_llm", return_value=gemini_eval_json):
        final_res = client.post(
            f"/api/v1/simulator/{session_id}/answer",
            headers=headers,
            json={"answer_text": "In my first 90 days I will map top GCC enterprise accounts and deliver 20% pipeline expansion.", "audio_duration_seconds": 15.0},
        )
    assert final_res.status_code == 200, final_res.text
    final_data = final_res.json()
    assert final_data["is_completed"] is True
    assert final_data["next_question"] is None
    assert final_data["evaluation"]["score"] == 91
    assert isinstance(final_data["overall_score"], int)
    assert final_data["summary"]["overall_score"] == final_data["overall_score"]
    assert final_data["summary"]["readiness_label"] in ("Executive Ready", "Strong Contender", "Needs Refinement")
    assert len(final_data["summary"]["evaluations"]) == 5

    # 3. Persisted GET scorecard matches final summary
    get_res = client.get(f"/api/v1/simulator/{session_id}", headers=headers)
    assert get_res.status_code == 200
    sess_data = get_res.json()
    assert sess_data["status"] == "completed"
    assert sess_data["overall_score"] == final_data["overall_score"]
    assert len(sess_data["evaluations"]) == 5

    # 4. Submitting extra answer after completion is rejected with 400
    extra_res = client.post(
        f"/api/v1/simulator/{session_id}/answer",
        headers=headers,
        json={"answer_text": "Extra answer"},
    )
    assert extra_res.status_code == 400

    # 5. Free feature: zero credits deducted
    db_session.refresh(user)
    assert user.credits == 2


def test_voice_simulator_standalone_isolation_and_validation(client, db_session):
    owner = User(email="owner.voice@gmail.com", role="user", credits=0, is_active=True)
    other = User(email="other.voice@gmail.com", role="user", credits=0, is_active=True)
    db_session.add_all([owner, other])
    db_session.commit()

    owner_headers = {"Authorization": f"Bearer {create_access_token(subject=str(owner.id))}"}
    other_headers = {"Authorization": f"Bearer {create_access_token(subject=str(other.id))}"}

    start_res = client.post(
        "/api/v1/simulator/start",
        headers=owner_headers,
        json={"target_role": "Senior Accountant", "company_name": "Emirates NBD"},
    )
    assert start_res.status_code == 200, start_res.text
    session_id = start_res.json()["session_id"]
    assert start_res.json()["application_id"] is None
    assert start_res.json()["target_role"] == "Senior Accountant"

    # Empty answer rejected with 422
    empty_res = client.post(
        f"/api/v1/simulator/{session_id}/answer",
        headers=owner_headers,
        json={"answer_text": ""},
    )
    assert empty_res.status_code == 422

    # Another user cannot read or submit to owner's session (404)
    assert client.get(f"/api/v1/simulator/{session_id}", headers=other_headers).status_code == 404
    assert client.post(
        f"/api/v1/simulator/{session_id}/answer",
        headers=other_headers,
        json={"answer_text": "Unauthorized attempt"},
    ).status_code == 404
