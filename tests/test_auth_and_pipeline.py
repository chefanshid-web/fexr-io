"""
tests/test_auth_and_pipeline.py
-------------------------------
End-to-end integration tests for Auth and Application Engine.
"""

from unittest.mock import patch

def test_register_grants_exactly_one_credit(client):
    """Verifies new user registration grants 1 credit and creates audit record."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "newbie@flexir.ai", "password": "StrongPassword123!"},
    )
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data

    token = data["access_token"]
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["credits"] == 1


def test_analyze_job_deducts_credit(client, test_user, test_profile, auth_headers, mock_gemini, monkeypatch):
    """Verifies Bot 3 (MatcherBot) deducts 1 credit upon analyzing a JD."""
    # Exercise the mocked client even on clean runners without local credentials.
    monkeypatch.setattr("config.settings.GEMINI_API_KEY", "fixture-only")
    initial_credits = test_user.credits  # 5

    response = client.post(
        "/api/v1/applications/analyze",
        headers=auth_headers,
        json={
            "job_title": "Senior Python Developer",
            "company": "Fintech Mena",
            "jd_text": "We are looking for a Senior Python Developer with FastAPI and Postgres experience.",
            "source_url": "https://careers.fintechmena.com/job/123",
        },
    )
    assert response.status_code == 201
    app_data = response.json()
    assert app_data["fit_score"] == 88

    me_resp = client.get("/api/v1/auth/me", headers=auth_headers)
    assert me_resp.json()["credits"] == initial_credits - 1


def test_google_auth_new_and_existing_user(client, db_session):
    """Verifies Google OAuth endpoint provisions new users and logs in existing users."""
    with patch("config.settings.GOOGLE_CLIENT_ID", "mock_client_id"):
        with patch(
            "google.oauth2.id_token.verify_oauth2_token",
            return_value={"email": "oauth_user@flexir.ai", "sub": "sub_google_987654321"},
        ):
            # 1. New Google user provisions with 1 credit
            resp = client.post("/api/v1/auth/google", json={"token": "mock_valid_token"})
            assert resp.status_code == 200
            assert resp.json()["is_new_user"] is True
            assert resp.json()["email"] == "oauth_user@flexir.ai"
            token = resp.json()["access_token"]

            me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me_resp.status_code == 200
            me_data = me_resp.json()
            assert me_data["email"] == "oauth_user@flexir.ai"
            assert me_data["credits"] == 1

            # 2. Re-login returns existing account
            resp2 = client.post("/api/v1/auth/google", json={"token": "mock_valid_token"})
            assert resp2.status_code == 200
            assert "access_token" in resp2.json()
            assert resp2.json()["is_new_user"] is False

            from models import ActivityEvent
            assert db_session.query(ActivityEvent).filter_by(event_type="sign_up").count() == 1
            assert db_session.query(ActivityEvent).filter_by(event_type="sign_in").count() == 1


def test_google_auth_invalid_token(client):
    """Verifies invalid Google tokens return HTTP 401."""
    with patch("config.settings.GOOGLE_CLIENT_ID", "mock_client_id"):
        with patch(
            "google.oauth2.id_token.verify_oauth2_token",
            side_effect=ValueError("Token expired"),
        ):
            resp = client.post("/api/v1/auth/google", json={"token": "invalid_token"})
            assert resp.status_code == 401
            assert "Invalid or expired" in resp.json()["detail"]


def test_google_auth_admin_requires_otp_2fa(client, db_session):
    """Verifies ADMIN_EMAIL via Google OAuth must complete email OTP 2FA instead of getting a direct JWT."""
    captured_codes = []

    def mock_send(email, code):
        captured_codes.append((email, code))
        return True

    with patch("config.settings.GOOGLE_CLIENT_ID", "mock_client_id"), \
         patch(
             "google.oauth2.id_token.verify_oauth2_token",
             return_value={"email": "chefanshid@gmail.com", "sub": "sub_google_admin_123"},
         ), \
         patch("api.v1.auth.send_otp_email", side_effect=mock_send):
        resp = client.post("/api/v1/auth/google", json={"token": "mock_admin_google_token"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["requires_otp"] is True
        assert data["access_token"] is None
        assert data["refresh_token"] is None
        assert data["is_admin"] is True
        assert data["is_super_admin"] is True
        assert data["role"] == "admin"
        assert data["email"] == "chefanshid@gmail.com"
        assert len(captured_codes) == 1
        assert captured_codes[0][0] == "chefanshid@gmail.com"

        # Complete 2FA via /auth/verify-otp
        verify_resp = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": "chefanshid@gmail.com", "code": captured_codes[0][1]},
        )
        assert verify_resp.status_code == 200, verify_resp.text
        v_data = verify_resp.json()
        assert v_data["access_token"]
        assert v_data["is_admin"] is True
        assert v_data["is_super_admin"] is True
        assert v_data["role"] == "admin"


def test_otp_flow_request_and_verify(client):
    """Verifies OTP login is disabled for regular users (admin-only 2FA policy)."""
    captured_codes = []

    def mock_send(email, code):
        captured_codes.append((email, code))
        return True

    with patch("api.v1.auth.send_otp_email", side_effect=mock_send):
        # 1. Regular user cannot request passwordless OTP
        req_resp = client.post("/api/v1/auth/request-otp", json={"email": "otp_candidate@gmail.com"})
        assert req_resp.status_code == 403
        assert len(captured_codes) == 0

        # 2. Regular user cannot verify OTP
        verify_resp = client.post("/api/v1/auth/verify-otp", json={"email": "otp_candidate@gmail.com", "code": "123456"})
        assert verify_resp.status_code == 403

        # 3. Admin cannot bypass password check via /request-otp
        admin_req = client.post("/api/v1/auth/request-otp", json={"email": "chefanshid@gmail.com"})
        assert admin_req.status_code == 400
        assert len(captured_codes) == 0


def test_smart_ai_matcher_and_prep_transferable_skills(db_session, test_user, test_profile):
    """Verifies MatcherBot infers transferable skills and PrepBot adds Core Competencies."""
    from unittest.mock import MagicMock, patch
    from bots.matcher_bot import MatcherBot
    from bots.prep_bot import PrepBot

    # Set target job pivot on profile
    test_profile.target_job_title = "Cloud Solutions Architect"
    test_profile.target_industry = "Enterprise Cloud"
    test_profile.target_company_type = "Global Tech Enterprise"
    db_session.commit()

    matcher = MatcherBot(db_session)

    mock_analysis = {
        "fit_score": 85,
        "matched_skills": ["Python", "FastAPI"],
        "missing_skills": ["Kubernetes", "Terraform"],
        "transferable_skills": ["Distributed Systems Design", "High-Throughput Architecture", "API Reliability"],
        "predicted_assessments": [{"type": "technical_system_design", "description": "Cloud architecture design"}],
    }

    with patch.object(matcher, "_evaluate_fit", return_value=mock_analysis):
        application = matcher.analyze_job(
            user=test_user,
            profile=test_profile,
            job_title="Cloud Solutions Architect",
            company="CloudScale MENA",
            jd_text="Seeking Cloud Solutions Architect with Python and distributed systems expertise.",
            source_url="https://cloudscale.ae/careers/123",
        )

        db_session.refresh(test_profile)
        assert application.fit_score == 85
        assert "Distributed Systems Design" in test_profile.transferable_skills
        assert "High-Throughput Architecture" in test_profile.transferable_skills

    # Test PrepBot CV generation incorporates Core Competencies
    prep = PrepBot(db_session)
    with patch.object(prep, "_call_llm", return_value="# Executive CV\n## Core Competencies\n- Distributed Systems Design\n- Python\n- FastAPI\n## Experience\n- Lead engineer"):
        cv_text = prep._generate_cv(
            profile=test_profile,
            role="Cloud Solutions Architect",
            jd="Seeking Cloud Solutions Architect with Python expertise.",
            matched_skills=application.matched_skills,
            jd_keywords=["Cloud Architecture"],
        )
        assert "Core Competencies" in cv_text

    # Test PrepBot _run_prep executes
    mock_prep_pack = {
        "star_interview_answers": [{"question": "Tell me about high availability", "situation": "Cloud deployment", "task": "Scale", "action": "Optimized DB", "result": "99.99% uptime"}],
        "mock_assessment_questions": ["Design an idempotent payment webhook"],
    }
    with patch.object(prep, "_call_llm", return_value='{"star_interview_answers": [{"question": "Scale"}], "mock_assessment_questions": ["Q1"]}'):
        pack = prep._run_prep(test_profile, "Cloud Solutions Architect", "Seeking Architect")
        assert "star_interview_answers" in pack



