"""
tests/test_public_match_and_outreach.py
---------------------------------------
Tests for zero-signup 60-second instant match funnel (/api/v1/public/*)
and humanized anti-AI-slop direct outreach + Day-3 follow-up generation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from bots.hunter_bot import clear_jsearch_cache
from bots.network_bot import NetworkBot


def _mock_guest_match_resp():
    resp = MagicMock()
    resp.status_code = 200
    resp.text = (
        '<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4091666111">'
        '<a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/specialist-4091666111">Link</a>'
        '<h3 class="base-search-card__title">Senior Specialist</h3>'
        '<h4 class="base-search-card__subtitle">Careem</h4>'
        '<span class="job-search-card__location">Dubai, UAE</span>'
        '</div></li></ul>'
    )
    return resp


def test_public_instant_match_linkedin_and_rejects_me_shortcut(client):
    clear_jsearch_cache()
    # /in/me shortcut must be rejected with clear guidance
    bad_resp = client.post(
        "/api/v1/public/instant-match",
        json={
            "linkedin_url": "https://www.linkedin.com/in/me/",
            "target_role": "Backend Engineer",
            "country": "ae",
        },
    )
    assert bad_resp.status_code == 400
    assert "signed in" in bad_resp.json()["detail"].lower()

    # Valid LinkedIn profile URL returns matches without signup & masks full DM email/phone
    mock_fail = MagicMock()
    mock_fail.status_code = 403
    mock_fail.text = "mock"
    with patch("httpx.Client.get", return_value=mock_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=_mock_guest_match_resp())):
        good_resp = client.post(
            "/api/v1/public/instant-match",
            json={
                "linkedin_url": "linkedin.com/in/joanne-alquizar",
                "target_role": "Demi Chef de Partie",
                "country": "ae",
                "skills": ["HACCP", "Grill Station", "Pastry"],
            },
        )
    assert good_resp.status_code == 200
    data = good_resp.json()
    assert data["source"] == "linkedin"
    assert data["linkedin_url"] == "https://www.linkedin.com/in/joanne-alquizar"
    assert data["total_matches"] >= 1
    first = data["matches"][0]
    assert "decision_maker_title" in first
    assert "outreach_preview" in first
    assert "outreach_subject" in first
    assert "@" not in first["decision_maker_preview"]


def test_public_instant_match_quiz_and_resume_drop(client):
    clear_jsearch_cache()
    mock_fail = MagicMock()
    mock_fail.status_code = 403
    mock_fail.text = "mock"
    with patch("httpx.Client.get", return_value=mock_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=_mock_guest_match_resp())):
        quiz_resp = client.post(
            "/api/v1/public/instant-match",
            json={
                "target_role": "Operations Specialist",
                "experience_level": "mid",
                "work_mode": "remote",
                "country": "sa",
                "skills": ["Supply Chain", "Vendor Management"],
            },
        )
        assert quiz_resp.status_code == 200
        qdata = quiz_resp.json()
        assert qdata["source"] == "quiz"
        assert qdata["total_matches"] >= 1

        # Resume drop (.txt supported for clean unit test extraction)
        resume_bytes = (
            b"Arjun Mehta\n"
            b"Dubai, UAE | arjun@example.com | linkedin.com/in/arjun-mehta\n"
            b"Target Role: Backend Python Engineer\n"
            b"Skills: Python, FastAPI, PostgreSQL, Redis, Docker\n"
            b"Experience: Built high-throughput payment webhooks and reduced email bounce rates by 40%.\n"
        )
        resume_resp = client.post(
            "/api/v1/public/instant-match/from-resume",
            files={"file": ("Arjun_Resume.txt", resume_bytes, "text/plain")},
            data={"country": "ae", "work_mode": "either"},
        )
        assert resume_resp.status_code == 200
        rdata = resume_resp.json()
        assert rdata["source"] == "resume"
        assert rdata["total_matches"] >= 1

    # Unsupported extension rejected cleanly
    invalid_resp = client.post(
        "/api/v1/public/instant-match/from-resume",
        files={"file": ("photo.png", b"not-a-resume", "image/png")},
    )
    assert invalid_resp.status_code == 400


def test_humanized_outreach_and_day3_followup_no_ai_slop(db_session):
    bot = NetworkBot(db_session)
    intro = bot.draft_manager_intro(
        manager_name="Tariq Al-Mansoor",
        manager_title="VP Engineering",
        company="Careem",
        job_title="Backend Engineer",
        candidate_name="Arjun Mehta",
        candidate_skills=["Python", "FastAPI", "PostgreSQL"],
    )
    low = intro.lower()
    for banned in (
        "i hope this finds you well",
        "i am writing to express my interest",
        "closely aligns with the outcomes",
        "specialized expertise",
    ):
        assert banned not in low
    assert len(intro.split()) <= 85

    followup = bot.draft_followup_email(
        manager_name="Tariq Al-Mansoor",
        company="Careem",
        job_title="Backend Engineer",
        candidate_name="Arjun Mehta",
    )
    assert "bump" in followup.lower()
    assert "careem" in followup.lower()
