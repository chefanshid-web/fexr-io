"""
tests/test_honest_scoring_p03.py
--------------------------------
Regression tests for P0 #3 Honest Scoring & Insufficient Data Transparency:
  a) Confirming partial/weak skills via confirmed_skills never forces a 92 floor.
  b) Missing/insufficient evidence returns score_status == "insufficient_data" and
     None scores across MatcherBot, matched-jobs, public instant-match, and email.
  c) Job Fit (job_fit_score / fit_score) and ATS Keyword Coverage
     (ats_keyword_coverage, baseline_ats_score, tailored_ats_score) are computed
     and returned distinctly without overwriting fit_score with tailored_ats_score.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from bots.matcher_bot import (
    MatcherBot,
    _extract_jd_keywords,
    compute_ats_breakdown,
    compute_job_fit_score,
)
from models import JobApplication, JobPosting, PreparedAsset, Profile, User
from services.auth_service import create_access_token
from services.email_service import _build_package_html, _extract_assets_and_score


def test_confirmed_partial_skills_never_forces_92_floor(client, db_session):
    """Confirming weak/partial skills updates fit proportionally and can remain < 92."""
    user = User(
        email="partial.skills@example.com",
        is_active=True,
        role="user",
        free_unlocks_used=0,
        vacancy_credits=0,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Omar",
        last_name="Nasser",
        current_location="Dubai, UAE",
        target_job_title="Office Coordinator",
        skills=["Scheduling"],
        experience=[{"title": "Office Assistant", "details": "Coordinated calendar scheduling."}],
        education=[{"degree": "BA Administration", "institution": "Dubai College"}],
        completion_percentage=85,
    )
    db_session.add(profile)
    db_session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}
    demanding_jd = (
        "Senior Cloud Security Architect responsible for Kubernetes cluster hardening, "
        "Terraform infrastructure-as-code, AWS IAM governance, SIEM threat hunting, "
        "ISO 27001 audits, Zero Trust networking, and SOC2 compliance."
    )

    with patch("api.v1.applications.HeadBot.process_application_ready", new=MagicMock(return_value=True)), \
         patch("bots.prep_bot.PrepBot._call_llm", return_value=""):
        resp = client.post(
            "/api/v1/applications/generate",
            headers=headers,
            json={
                "job_title": "Senior Cloud Security Architect",
                "company_name": "SecureCorp",
                "job_description": demanding_jd,
                "location": "Dubai, UAE",
                "confirmed_skills": ["Documentation"],
            },
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["score_status"] == "scored"
    assert isinstance(data["fit_score"], int)
    assert 0 <= data["fit_score"] < 92
    assert data["job_fit_score"] == data["fit_score"]
    assert "Documentation" in data["matched_skills"]


def test_recalculate_fit_score_partial_confirmation_stays_below_92(db_session):
    """MatcherBot.recalculate_fit_score raises score honestly without a 92 floor."""
    user = User(email="recalc@example.com", is_active=True, role="user")
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Sara",
        last_name="Ali",
        target_job_title="Data Engineer",
        skills=["Python", "SQL"],
        experience=[{"title": "Junior Analyst", "details": "Wrote SQL reports."}],
        completion_percentage=80,
    )
    db_session.add(profile)
    job = JobPosting(
        user_id=user.id,
        source="paste",
        source_url="https://example.com/job/1",
        job_title="Data Engineer",
        company_name="DataCo",
        description_text="Need Python, SQL, Spark, Airflow, Kafka, Snowflake, dbt, Terraform.",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=user.id,
        job_posting_id=job.id,
        fit_score=35,
        ats_keyword_coverage=25,
        score_status="scored",
        matched_skills=["Python", "SQL"],
        missing_skills=["Spark", "Airflow", "Kafka", "Snowflake", "dbt", "Terraform"],
    )
    db_session.add(app)
    db_session.commit()

    matcher = MatcherBot(db_session)
    new_fit, status = matcher.recalculate_fit_score(app, profile, job.description_text)
    assert status == "scored"
    assert isinstance(new_fit, int)
    assert 0 <= new_fit < 92


def test_compute_ats_breakdown_insufficient_data_returns_none():
    """Empty JD or empty CV evidence yields None ATS scores and insufficient_data."""
    assert _extract_jd_keywords("", "") == []

    profile_with_cv = SimpleNamespace(
        target_job_title="Backend Engineer",
        skills=["Python", "FastAPI"],
        work_history=[{"job_title": "Backend Engineer", "company": "Acme", "highlights": ["Built APIs"]}],
        education_items=[],
        raw_cv_text="Backend Engineer with Python and FastAPI.",
    )

    empty_jd = compute_ats_breakdown(
        profile=profile_with_cv,
        job_title="",
        jd_text="",
        tailored_cv_text="Backend Engineer with Python and FastAPI.",
        raw_cv_text="Backend Engineer with Python and FastAPI.",
    )
    assert empty_jd["baseline_ats_score"] is None
    assert empty_jd["tailored_ats_score"] is None
    assert empty_jd["ats_keyword_coverage"] is None
    assert empty_jd["score_status"] == "insufficient_data"
    assert empty_jd["matched_keywords"] == []

    empty_cv = compute_ats_breakdown(
        profile=None,
        job_title="Backend Engineer",
        jd_text="Seeking Backend Engineer with Python, FastAPI, PostgreSQL, and Docker.",
        tailored_cv_text="",
        raw_cv_text="",
    )
    assert empty_cv["baseline_ats_score"] is None
    assert empty_cv["tailored_ats_score"] is None
    assert empty_cv["ats_keyword_coverage"] is None
    assert empty_cv["score_status"] == "insufficient_data"
    assert empty_cv["matched_keywords"] == []


def test_compute_job_fit_and_evaluate_fit_insufficient_data(db_session):
    """Missing career evidence or JD terms returns None + insufficient_data everywhere."""
    empty_profile = SimpleNamespace(
        first_name="",
        last_name="",
        target_job_title="",
        skills=[],
        transferable_skills=[],
        work_history=[],
        experience=[],
        education_items=[],
        education=[],
        raw_cv_text="",
    )
    jd = "Looking for a Product Manager with roadmap planning, SQL analytics, and stakeholder leadership."

    fit_no_ev, status_no_ev = compute_job_fit_score(empty_profile, "Product Manager", jd)
    assert fit_no_ev is None
    assert status_no_ev == "insufficient_data"

    rich_profile = SimpleNamespace(
        skills=["Python", "FastAPI"],
        work_history=[{"job_title": "Engineer", "company": "Co", "highlights": ["Built APIs"]}],
        education_items=[],
        raw_cv_text="",
    )
    fit_no_jd, status_no_jd = compute_job_fit_score(rich_profile, "", "")
    assert fit_no_jd is None
    assert status_no_jd == "insufficient_data"

    bot = MatcherBot(db_session)
    eval_res = bot._evaluate_fit(empty_profile, "Product Manager", jd)
    assert eval_res["fit_score"] is None
    assert eval_res["score_status"] == "insufficient_data"
    assert eval_res["matched_skills"] == []

    user = User(email="noev@example.com", is_active=True, role="user")
    db_session.add(user)
    db_session.commit()
    db_empty_profile = Profile(
        user_id=user.id,
        first_name="Empty",
        last_name="Candidate",
        skills=[],
        experience=[],
        education=[],
        raw_intake_answers={"raw_cv_text": ""},
    )
    db_session.add(db_empty_profile)
    db_session.commit()

    app = bot.analyze_job(
        user=user,
        profile=db_empty_profile,
        job_title="Product Manager",
        company="Careem",
        jd_text=jd,
        source_url="https://example.com/pm",
    )
    assert app.fit_score is None
    assert app.ats_keyword_coverage is None
    assert app.score_status == "insufficient_data"


def test_matched_jobs_without_profile_returns_insufficient_data(client, db_session):
    """GET /api/v1/applications/matched-jobs returns None scores when user has no Profile."""
    user = User(email="noprofile@example.com", is_active=True, role="user")
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    resp = client.get("/api/v1/applications/matched-jobs", headers=headers)
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["total_matched"] > 0
    for v in payload["vacancies"]:
        assert v["ats_fit_score"] is None
        assert v["job_fit_score"] is None
        assert v["ats_keyword_coverage"] is None
        assert v["score_status"] == "insufficient_data"


def test_public_instant_match_role_only_returns_insufficient_data(client):
    """POST /api/v1/public/instant-match with role only and zero skills/hint returns None scores."""
    fake_jobs = [
        {
            "job_title": "Project Manager",
            "company_name": "Emaar",
            "location": "Dubai, UAE",
            "publisher": "LinkedIn",
            "job_description": "Lead Agile Scrum delivery, stakeholder governance, and KPI reporting.",
        }
    ]
    with patch("api.v1.public.search_jobs", return_value=fake_jobs):
        resp = client.post(
            "/api/v1/public/instant-match",
            json={"target_role": "Project Manager", "skills": [], "country": "ae"},
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data["matches"]) == 1
    m = data["matches"][0]
    assert m["ats_fit_estimate"] is None
    assert m["job_fit_score"] is None
    assert m["ats_keyword_coverage"] is None
    assert m["score_status"] == "insufficient_data"


def test_email_extract_assets_and_score_returns_none_and_preserves_zero():
    """_extract_assets_and_score returns None when ats_score is absent and keeps genuine 0."""
    assets_none = [SimpleNamespace(asset_type="cv", content_text="Tailored CV", ats_score=None)]
    _, score_none = _extract_assets_and_score(assets_none)
    assert score_none is None

    assets_zero = [SimpleNamespace(asset_type="cv", content_text="Tailored CV", ats_score=0)]
    _, score_zero = _extract_assets_and_score(assets_zero)
    assert score_zero == 0

    html = _build_package_html(
        job_title="Project Manager",
        company_name="Careem",
        source_url="https://example.com/job",
        candidate_name="Layla Hassan",
        ats_score=None,
        manager_info={},
        has_unlocked_manager=False,
        brief_excerpt="Brief",
        qa_list=[],
    )
    assert "Insufficient data" in html
    assert "alignment pending" in html
    assert "92%" not in html


def test_job_fit_and_ats_coverage_distinct_across_generate_revise_and_pdf(client, db_session):
    """Job Fit and ATS Keyword Coverage remain distinct metrics across generate, revise, and PDF export."""
    # 1. Unit verification where skill alignment != literal CV keyword coverage
    profile_obj = SimpleNamespace(
        target_job_title="Backend Engineer",
        skills=["Python", "FastAPI", "PostgreSQL"],
        work_history=[{"job_title": "Backend Engineer", "company": "Acme", "highlights": ["Built Python services"]}],
        education_items=[],
        raw_cv_text="Backend Engineer focused on Python.",
    )
    jd = "Backend Engineer needed for Python, FastAPI, PostgreSQL, Kubernetes, Terraform, Kafka, Redis, Docker."
    job_fit, fit_status = compute_job_fit_score(
        profile=profile_obj,
        job_title="Backend Engineer",
        jd_text=jd,
        matched_skills=["Python", "FastAPI", "PostgreSQL"],
        missing_skills=[],
    )
    ats_bd = compute_ats_breakdown(
        profile=profile_obj,
        job_title="Backend Engineer",
        jd_text=jd,
        matched_skills=["Python", "FastAPI", "PostgreSQL"],
        missing_skills=[],
        tailored_cv_text="Backend Engineer with Python experience.",
    )
    assert fit_status == "scored"
    assert ats_bd["score_status"] == "scored"
    assert job_fit is not None and ats_bd["ats_keyword_coverage"] is not None
    assert job_fit != ats_bd["ats_keyword_coverage"]

    # 2. Endpoint integration: /generate -> /revise -> /download-pdf/cv
    user = User(
        email="distinct.scores@example.com",
        is_active=True,
        role="user",
        free_unlocks_used=0,
        vacancy_credits=10,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Zaid",
        last_name="Mansoor",
        current_location="Dubai, UAE",
        target_job_title="Backend Engineer",
        skills=["Python", "FastAPI"],
        experience=[{"title": "Backend Engineer", "details": "Developed REST APIs in Python"}],
        education=[{"degree": "BSc Software Engineering", "institution": "Khalifa University"}],
        completion_percentage=95,
    )
    db_session.add(profile)
    db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    with patch("api.v1.applications.HeadBot.process_application_ready", new=MagicMock(return_value=True)), \
         patch("bots.prep_bot.PrepBot._call_llm", return_value=""):
        gen_resp = client.post(
            "/api/v1/applications/generate",
            headers=headers,
            json={
                "job_title": "Backend Engineer",
                "company_name": "Tabby",
                "job_description": (
                    "Seeking Backend Engineer with Python, FastAPI, Kubernetes, Terraform, "
                    "Kafka, GraphQL, Airflow, and observability expertise."
                ),
                "location": "Dubai, UAE",
            },
        )
    assert gen_resp.status_code == 200, gen_resp.text
    gen = gen_resp.json()
    assert gen["score_status"] == "scored"
    assert gen["job_fit_score"] == gen["fit_score"]
    assert gen["ats_keyword_coverage"] == gen["tailored_ats_score"]
    assert gen["fit_score"] != gen["tailored_ats_score"]

    app_row = db_session.query(JobApplication).filter(JobApplication.user_id == user.id).first()
    assert app_row is not None
    assert app_row.fit_score == gen["fit_score"]
    assert app_row.ats_keyword_coverage == gen["ats_keyword_coverage"]
    assert app_row.score_status == "scored"

    with patch("api.v1.applications.HeadBot.process_application_ready", new=MagicMock(return_value=True)), \
         patch("bots.prep_bot.PrepBot._call_llm", return_value=""):
        rev_resp = client.post(
            f"/api/v1/applications/{gen['application_id']}/revise",
            headers=headers,
            json={"language": "en"},
        )
    assert rev_resp.status_code == 200, rev_resp.text
    rev = rev_resp.json()
    assert rev["score_status"] == "scored"
    assert rev["job_fit_score"] == rev["fit_score"]
    assert rev["ats_keyword_coverage"] == rev["tailored_ats_score"]
    assert rev["fit_score"] != rev["tailored_ats_score"]

    # Verify download_asset_pdf_endpoint does not coerce ats_score=None to 92
    cv_asset = (
        db_session.query(PreparedAsset)
        .filter(
            PreparedAsset.application_id == app_row.id,
            PreparedAsset.asset_type == "cv",
            PreparedAsset.is_current.is_(True),
        )
        .first()
    )
    assert cv_asset is not None
    cv_asset.ats_score = None
    db_session.commit()

    with patch("api.v1.applications.generate_asset_pdf", return_value=b"%PDF-1.4\n%%EOF") as mock_pdf:
        pdf_resp = client.get(
            f"/api/v1/applications/{gen['application_id']}/download-pdf/cv",
            headers=headers,
        )
    assert pdf_resp.status_code == 200
    assert mock_pdf.called
    assert mock_pdf.call_args.kwargs.get("ats_score") is None
