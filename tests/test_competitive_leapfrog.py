"""
tests/test_competitive_leapfrog.py
----------------------------------
Verification tests for FLEXIR.AI competitive leapfrog advancements:
  1. UAE Labour Law Gratuity Calculator (Federal Decree-Law No. 33 of 2021) + GCC Salary Benchmark
  2. Public endpoint POST /api/v1/public/gratuity-estimate
  3. PrepBot + generate_prep_pack_pdf PART 4 (UAE Salary Benchmark & Counter-Offer Negotiation Script)
     and strict zero-watermark white-label compliance
  4. POST /api/v1/applications/generate with UAE CV header metadata toggles & 1-click confirmed_skills
"""

import io
import json
from unittest.mock import MagicMock, patch

from pypdf import PdfReader

from bots.prep_bot import (
    PrepBot,
    calculate_uae_gratuity,
    estimate_gcc_salary_and_script,
)
from models import JobApplication, Profile, User
from services.auth_service import create_access_token
from services.pdf_service import generate_prep_pack_pdf


def test_calculate_uae_gratuity_statutory_rules():
    # Under 1 year -> 0 AED
    under_1y = calculate_uae_gratuity(basic_salary_aed=12000, years_of_service=0.8)
    assert under_1y["total_gratuity_aed"] == 0.0
    assert under_1y["capped_at_two_years"] is False

    # Exactly 3 years at 15,000 AED basic -> 3 * 21 * (15000 / 30) = 31,500 AED
    three_yr = calculate_uae_gratuity(basic_salary_aed=15000, years_of_service=3.0)
    assert three_yr["daily_basic_wage_aed"] == 500.0
    assert three_yr["first_five_years_aed"] == 31500.0
    assert three_yr["post_five_years_aed"] == 0.0
    assert three_yr["total_gratuity_aed"] == 31500.0

    # 8 years at 9,000 AED basic -> 300/day; first 5y = 5*21*300 = 31,500; post 5y = 3*30*300 = 27,000; total = 58,500
    eight_yr = calculate_uae_gratuity(basic_salary_aed=9000, years_of_service=8.0)
    assert eight_yr["first_five_years_aed"] == 31500.0
    assert eight_yr["post_five_years_aed"] == 27000.0
    assert eight_yr["total_gratuity_aed"] == 58500.0
    assert eight_yr["capped_at_two_years"] is False

    # 30 years capped at 24 months basic salary (24 * 10,000 = 240,000 AED)
    thirty_yr = calculate_uae_gratuity(basic_salary_aed=10000, years_of_service=30.0)
    assert thirty_yr["capped_at_two_years"] is True
    assert thirty_yr["total_gratuity_aed"] == 240000.0


def test_estimate_gcc_salary_and_script_and_public_endpoint(client):
    bench = estimate_gcc_salary_and_script(
        role="Senior Backend Engineer",
        target_country="AE",
        experience_level="senior",
        visa_status="inside_uae_visit",
    )
    assert bench["monthly_total_low_aed"] < bench["monthly_total_high_aed"]
    assert bench["basic_salary_aed"] > 0
    assert "65% Basic" in bench["recommended_split"]
    assert "Senior Backend Engineer" in bench["counter_offer_script"]

    resp = client.post(
        "/api/v1/public/gratuity-estimate",
        json={
            "basic_salary_aed": 15000,
            "years_of_service": 3.0,
            "contract_type": "limited",
            "target_role": "Senior Backend Engineer",
            "target_country": "AE",
            "experience_level": "senior",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_gratuity_aed"] == 31500.0
    assert data["salary_benchmark"]["target_country"] == "AE"
    assert "counter_offer_script" in data["salary_benchmark"]


def test_prep_pack_pdf_includes_salary_benchmark_and_white_label(db_session):
    user = User(email="candidate@example.com", is_active=True, role="user")
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Tariq",
        last_name="Mansoor",
        current_location="Dubai, UAE",
        target_job_title="Operations Manager",
        skills=["Operations", "KPI Reporting"],
        experience=[{"title": "Operations Lead", "details": "Led regional logistics team"}],
        completion_percentage=90,
    )
    db_session.add(profile)
    db_session.commit()

    bot = PrepBot(db_session)
    with patch.object(bot, "_call_llm", return_value=""):
        prep_dict = bot._generate_prep_pack(
            profile=profile,
            role="Operations Manager",
            jd="Seeking Operations Manager in Dubai with KPI reporting and budgeting.",
            visa_status="UAE Residence Visa",
            notice_period_days=30,
            target_country="AE",
        )

    assert "salary_negotiation" in prep_dict
    assert prep_dict["salary_negotiation"]["benchmark_range_aed"]
    assert "counter_offer_script" in prep_dict["salary_negotiation"]

    pdf_bytes = generate_prep_pack_pdf(
        prep_content=json.dumps(prep_dict),
        target_role="Operations Manager",
        target_company="Emirates Logistics",
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "UAE SALARY BENCHMARK" in extracted
    assert "COUNTER-OFFER NEGOTIATION SCRIPT" in extracted
    assert "flexir" not in extracted.lower()
    assert "fexr" not in extracted.lower()


def test_generate_application_with_cv_header_meta_and_confirmed_skills(client, db_session):
    user = User(
        email="expat.pro@example.com",
        is_active=True,
        role="user",
        free_unlocks_used=0,
        vacancy_credits=0,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Layla",
        last_name="Hassan",
        current_location="Dubai, UAE",
        target_job_title="Project Manager",
        target_industry="Technology",
        skills=["Project Delivery", "Stakeholder Management"],
        experience=[{"title": "Project Coordinator", "details": "Delivered enterprise rollouts"}],
        education=[{"degree": "BSc Computer Science", "institution": "UAE University"}],
        completion_percentage=100,
    )
    db_session.add(profile)
    db_session.commit()

    token = create_access_token(subject=str(user.id))
    headers = {"Authorization": f"Bearer {token}"}

    with patch("api.v1.applications.HeadBot.process_application_ready", new=MagicMock(return_value=True)), \
         patch("bots.prep_bot.PrepBot._call_llm", return_value=""):
        resp = client.post(
            "/api/v1/applications/generate",
            headers=headers,
            json={
                "job_title": "Project Manager",
                "company_name": "Careem",
                "job_description": "Need Project Manager with Agile / Scrum, KPI Reporting, and Power BI.",
                "source_url": "https://boards.greenhouse.io/careem/jobs/409199911",
                "publisher": "Greenhouse",
                "location": "Dubai, UAE",
                "language": "en",
                "cv_visa_label": "UAE Residence Visa",
                "cv_availability": "Immediate Joiner",
                "cv_languages": "English, Arabic",
                "confirmed_skills": ["Agile / Scrum", "KPI Reporting"],
            },
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["is_unlocked"] is True
    assert data["score_status"] == "scored"
    assert isinstance(data["fit_score"], int) and 0 <= data["fit_score"] <= 100
    assert data["job_fit_score"] == data["fit_score"]
    assert isinstance(data["ats_keyword_coverage"], int) and 0 <= data["ats_keyword_coverage"] <= 100
    assert data["tailored_ats_score"] >= data["baseline_ats_score"]
    assert data["fit_score"] != data["ats_keyword_coverage"]
    assert "Agile / Scrum" in data["matched_skills"]
    assert "KPI Reporting" in data["matched_skills"]

    cv_assets = [a for a in data["assets"] if a["asset_type"] == "cv"]
    assert len(cv_assets) == 1
    cv_md = cv_assets[0]["content_text"] or ""
    assert "UAE Residence Visa" in cv_md
    assert "Immediate Joiner" in cv_md
    assert "English, Arabic" in cv_md
    assert "flexir" not in cv_md.lower()
