"""
tests/test_search_isolation_and_ats_jump.py
-------------------------------------------
Unit & integration tests for:
  1. Strict target_job_title search isolation (minor technical skills like 'Python'
     on a Sales CV never hijack search queries away from 'Sales Executive').
  2. Subtle secondary-skill cover-letter highlight in PrepBot / MatcherBot.
  3. Honest Before vs. After ATS Score Breakdown (baseline_ats_score, tailored_ats_score,
     ats_keyword_coverage, job_fit_score, score_status, matched_keywords) returned by
     /applications/generate and /admin/proxy/generate-bundle.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bots.hunter_bot import clear_jsearch_cache, search_jobs_for_user
from bots.matcher_bot import extract_secondary_bonus_skills
from bots.prep_bot import PrepBot
from bots.questionnaire_bot import QuestionnaireBot
from models import JobApplication, JobPosting, Profile, User
from services.auth_service import create_access_token


def test_sales_cv_with_python_parses_and_searches_strictly_sales_executive(client, db_session):
    clear_jsearch_cache()
    sales_cv = (
        b"Tariq Al-Mansoor\n"
        b"Dubai, UAE | tariq.sales@gmail.com | +971 50 444 7788\n"
        b"Sales Executive\n"
        b"Skills: Python, B2B Sales, CRM, Contract Negotiation, Pipeline Management\n"
        b"Experience: Sales Executive at TechVentures GCC (2022 - 2026). Exceeded annual revenue quotas.\n"
    )
    qb = QuestionnaireBot(db_session)
    with patch.object(qb, "client", None):
        parsed = qb.parse_uploaded_cv(sales_cv, "tariq_sales_cv.txt")

    assert parsed["target_job_title"] == "Sales Executive"
    assert "Python" in parsed["skills"]

    # 1. Direct search_jobs_for_user ignores secondary skills
    mock_runner = MagicMock(return_value=[])
    search_jobs_for_user(
        target_job_title="Sales Executive",
        location="Dubai, UAE",
        skills=["Python", "SQL", "CRM"],
        search_fn=mock_runner,
    )
    assert mock_runner.called
    called_query = mock_runner.call_args.kwargs["query"]
    assert called_query == "Sales Executive"
    assert "python" not in called_query.lower()

    # 2. Authenticated GET /api/v1/applications/search uses Profile.target_job_title only
    user = User(email="tariq.sales@gmail.com", role="user", is_active=True, credits=1)
    db_session.add(user)
    db_session.commit()
    profile = Profile(
        user_id=user.id,
        first_name="Tariq",
        last_name="Al-Mansoor",
        current_location="Dubai, UAE",
        target_job_title="Sales Executive",
        skills=["Python", "B2B Sales", "CRM", "Contract Negotiation"],
        experience=[{"title": "Sales Executive", "details": "B2B revenue growth"}],
        education=[{"degree": "B.Sc. Business", "institution": "UAE University"}],
        completion_percentage=90,
    )
    db_session.add(profile)
    db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    mock_fail = MagicMock()
    mock_fail.status_code = 403
    mock_fail.text = "fallback"
    mock_guest_sales = MagicMock()
    mock_guest_sales.status_code = 200
    mock_guest_sales.text = (
        '<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4091888999">'
        '<a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/sales-executive-4091888999">Link</a>'
        '<h3 class="base-search-card__title">Sales Executive - Enterprise</h3>'
        '<h4 class="base-search-card__subtitle">Property Finder</h4>'
        '<span class="job-search-card__location">Dubai, UAE</span>'
        '</div></li></ul>'
    )
    with patch("httpx.Client.get", return_value=mock_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_guest_sales)):
        res = client.get("/api/v1/applications/search?country=ae", headers=headers)
    assert res.status_code == 200, res.text
    jobs = res.json()
    assert len(jobs) > 0
    assert all("sales executive" in j["job_title"].lower() for j in jobs)
    assert all("python" not in j["job_title"].lower() for j in jobs)

    # 3. Admin proxy search ignores passed skills and uses target_job_title
    admin = User(email="chefanshid@gmail.com", role="admin", is_superuser=True, is_active=True, credits=9999)
    db_session.add(admin)
    db_session.commit()
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=str(admin.id))}"}

    with patch("api.v1.admin.search_jobs", return_value=[]) as mock_admin_search:
        proxy_res = client.post(
            "/api/v1/admin/proxy/search-jobs",
            headers=admin_headers,
            json={
                "target_job_title": "Sales Executive",
                "location": "Dubai, UAE",
                "skills": ["Python", "Kubernetes"],
                "worldwide": False,
                "limit": 10,
            },
        )
    assert proxy_res.status_code == 200
    assert mock_admin_search.call_args.kwargs["query"] == "Sales Executive"


def test_secondary_skill_stays_subtle_in_cover_letter(db_session):
    profile = SimpleNamespace(
        first_name="Tariq",
        last_name="Al-Mansoor",
        current_location="Dubai, UAE",
        phone="+971 50 444 7788",
        linkedin_url="",
        target_job_title="Sales Executive",
        skills=["B2B Sales", "CRM", "Python"],
        transferable_skills=["Client Negotiation"],
        experience=[{"title": "Sales Executive", "details": "Closed enterprise accounts across UAE."}],
        education=[{"degree": "B.A. Commerce", "institution": "Dubai University"}],
        user=SimpleNamespace(email="tariq.sales@gmail.com"),
    )
    jd = "Hiring a Sales Executive in Dubai focused on B2B Sales, CRM pipeline growth, and closing enterprise contracts."
    secondary = extract_secondary_bonus_skills(profile, "Sales Executive", jd)
    assert secondary == ["Python"]

    prep = PrepBot(db_session)
    with patch.object(prep, "_call_llm", return_value=""):
        letter = prep._generate_cover_letter(
            profile=profile,
            role="Sales Executive",
            company="Majid Al Futtaim",
            jd=jd,
            secondary_skills=secondary,
        )
    assert "Sales Executive" in letter
    assert "bonus" in letter.lower()
    assert "Python" in letter


def test_generate_and_proxy_generate_return_before_after_ats_breakdown(client, db_session):
    # 1. Regular user /applications/generate
    user = User(
        email="sales.candidate@gmail.com",
        role="user",
        free_unlocks_used=0,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    profile = Profile(
        user_id=user.id,
        first_name="Nadia",
        last_name="Karim",
        current_location="Dubai, UAE",
        target_job_title="Sales Executive",
        skills=["B2B Sales", "Python"],
        experience=[{"title": "Sales Coordinator", "details": "Managed client accounts."}],
        education=[{"degree": "BBA", "institution": "AUD"}],
        completion_percentage=85,
    )
    db_session.add(profile)
    db_session.commit()
    user_headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    res_user = client.post(
        "/api/v1/applications/generate",
        headers=user_headers,
        json={
            "job_title": "Sales Executive",
            "company_name": "Majid Al Futtaim",
            "job_description": "Enterprise B2B Sales Executive driving CRM pipeline conversion, revenue quotas, and strategic account negotiation in Dubai.",
            "publisher": "LinkedIn",
        },
    )
    assert res_user.status_code == 200, res_user.text
    d_user = res_user.json()
    assert d_user["score_status"] == "scored"
    assert isinstance(d_user["baseline_ats_score"], int) and 0 <= d_user["baseline_ats_score"] <= 100
    assert isinstance(d_user["tailored_ats_score"], int) and 0 <= d_user["tailored_ats_score"] <= 100
    assert d_user["tailored_ats_score"] >= d_user["baseline_ats_score"]
    assert d_user["ats_keyword_coverage"] == d_user["tailored_ats_score"]
    assert isinstance(d_user["job_fit_score"], int) and 0 <= d_user["job_fit_score"] <= 100
    assert d_user["fit_score"] == d_user["job_fit_score"]
    assert d_user["job_fit_score"] != d_user["ats_keyword_coverage"]
    assert isinstance(d_user["matched_keywords"], list) and len(d_user["matched_keywords"]) >= 1

    # 2. Admin /admin/proxy/generate-bundle
    admin = User(
        email="chefanshid@gmail.com",
        role="admin",
        is_superuser=True,
        is_active=True,
        credits=9999,
        vacancy_credits=9999,
        contact_credits=9999,
    )
    db_session.add(admin)
    db_session.commit()
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=str(admin.id))}"}

    with patch("services.email_service.send_proxy_application_bundle", return_value=True):
        res_proxy = client.post(
            "/api/v1/admin/proxy/generate-bundle",
            headers=admin_headers,
            json={
                "job_title": "Sales Executive",
                "company_name": "Property Finder",
                "location": "Dubai, UAE",
                "job_description": "Enterprise B2B Sales Executive owning Salesforce CRM pipeline, quota attainment, and client retention.",
                "include_manager_addon": False,
                "delivery_email": "nadia.proxy@gmail.com",
                "candidate_override": {
                    "full_name": "Nadia Karim",
                    "email": "nadia.proxy@gmail.com",
                    "location": "Dubai, UAE",
                    "target_job_title": "Sales Executive",
                    "raw_cv_text": "Nadia Karim\nSales Coordinator\nSkills: Communication, Python",
                    "skills": ["Communication", "Python"],
                    "experience_summary": "Managed client follow-ups.",
                },
            },
        )
    assert res_proxy.status_code == 200, res_proxy.text
    d_proxy = res_proxy.json()
    assert d_proxy["score_status"] == "scored"
    assert isinstance(d_proxy["baseline_ats_score"], int) and 0 <= d_proxy["baseline_ats_score"] <= 100
    assert isinstance(d_proxy["tailored_ats_score"], int) and 0 <= d_proxy["tailored_ats_score"] <= 100
    assert d_proxy["tailored_ats_score"] >= d_proxy["baseline_ats_score"]
    assert d_proxy["ats_keyword_coverage"] == d_proxy["tailored_ats_score"]
    assert isinstance(d_proxy["job_fit_score"], int) and 0 <= d_proxy["job_fit_score"] <= 100
    assert d_proxy["fit_score"] == d_proxy["job_fit_score"]
    assert d_proxy["job_fit_score"] != d_proxy["ats_keyword_coverage"]
    assert len(d_proxy["matched_keywords"]) >= 1
