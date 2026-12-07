"""
tests/test_multi_industry_support.py
------------------------------------
Verifies that FLEXIR.AI supports candidates across all industries (Tech, Finance,
Healthcare, Civil/MEP Engineering, Sales, Supply Chain, HR, and Hospitality)
without locking fallback results, CV parsing, or hierarchy lookup to hospitality.
"""

from unittest.mock import MagicMock, patch

from bots.hunter_bot import clear_jsearch_cache, search_jobs
from bots.questionnaire_bot import QuestionnaireBot
from services.hierarchy_service import get_target_manager_titles


def _mock_jsearch_unavailable():
    mock_resp = MagicMock()
    mock_resp.status_code = 403
    mock_resp.text = "mock fallback"
    return mock_resp


def test_hunter_bot_adapts_to_every_industry():
    clear_jsearch_cache()
    with patch("httpx.Client.get", return_value=_mock_jsearch_unavailable()):
        tech_jobs = search_jobs("Software Engineer", "ae")
        nurse_jobs = search_jobs("Registered Nurse", "ae")
        finance_jobs = search_jobs("Senior Accountant", "ae")
        civil_jobs = search_jobs("Civil Project Engineer", "ae")
        empty_jobs = search_jobs("", "ae")

    assert any(j["company_name"] in {"Careem", "Noon", "G42", "Talabat", "Tabby"} for j in tech_jobs)
    assert any(j["company_name"] in {"Cleveland Clinic Abu Dhabi", "Mediclinic Middle East", "Burjeel Holdings", "Aster DM Healthcare", "American Hospital Dubai"} for j in nurse_jobs)
    assert any(j["company_name"] in {"Emirates NBD", "PwC Middle East", "First Abu Dhabi Bank (FAB)", "Deloitte Middle East", "Mubadala"} for j in finance_jobs)
    assert any(j["company_name"] in {"ADNOC", "Aldar Properties", "Emaar Properties", "AtkinsRealis Middle East", "Dar Al-Handasah"} for j in civil_jobs)
    # Empty query must never force hospitality only
    assert len({j["company_name"] for j in empty_jobs}) >= 3
    assert any(j["company_name"] in {"Careem", "Emirates NBD", "ADNOC", "DP World", "Majid Al Futtaim"} for j in empty_jobs)


def test_matched_jobs_endpoint_is_multi_industry_and_searchable(client, auth_headers):
    clear_jsearch_cache()
    base_resp = client.get("/api/v1/applications/matched-jobs", headers=auth_headers)
    assert base_resp.status_code == 200
    base_data = base_resp.json()
    companies = {v["company_name"] for v in base_data["vacancies"]}
    assert "Careem" in companies
    assert "Emirates NBD" in companies
    assert "Cleveland Clinic Abu Dhabi" in companies
    assert "Emaar Properties" in companies

    with patch("httpx.Client.get", return_value=_mock_jsearch_unavailable()):
        nurse_resp = client.get("/api/v1/applications/matched-jobs?query=Registered%20Nurse", headers=auth_headers)
        assert nurse_resp.status_code == 200
        nurse_titles = " ".join(v["job_title"].lower() for v in nurse_resp.json()["vacancies"])
        assert "nurse" in nurse_titles

        custom_resp = client.get("/api/v1/applications/matched-jobs?query=Pharmacist", headers=auth_headers)
        assert custom_resp.status_code == 200
        assert custom_resp.json()["total_matched"] >= 1
        assert "pharmacist" in custom_resp.json()["vacancies"][0]["job_title"].lower()


def test_public_instant_match_non_hospitality_resume_and_quiz(client, db_session):
    clear_jsearch_cache()
    with patch("httpx.Client.get", return_value=_mock_jsearch_unavailable()):
        quiz_resp = client.post(
            "/api/v1/public/instant-match",
            json={
                "target_role": "Senior Financial Accountant",
                "country": "ae",
                "skills": ["IFRS", "VAT Compliance", "Financial Modeling"],
            },
        )
        assert quiz_resp.status_code == 200
        q_data = quiz_resp.json()
        assert q_data["total_matches"] >= 1
        assert "Chef" not in q_data["matches"][0]["decision_maker_title"]

        resume_bytes = (
            b"Sarah Al-Hashimi\n"
            b"Dubai, UAE | sarah.nurse@example.com | +971501112233\n"
            b"Target Role: Registered Nurse\n"
            b"Skills: Patient Care, EMR, JCI, BLS, Clinical Assessment\n"
            b"Experience: ICU Registered Nurse at Mediclinic Dubai (2021 - 2026)\n"
        )
        res_resp = client.post(
            "/api/v1/public/instant-match/from-resume",
            files={"file": ("sarah_nurse_cv.txt", resume_bytes, "text/plain")},
            data={"country": "ae", "work_mode": "either"},
        )
        assert res_resp.status_code == 200
        r_data = res_resp.json()
        assert "Nurse" in r_data["inferred_role"]
        assert "Patient Care" in r_data["inferred_skills"]
        assert r_data["total_matches"] >= 1
        assert "Chef" not in r_data["matches"][0]["decision_maker_title"]


def test_heuristic_cv_parser_no_hospitality_override(db_session):
    bot = QuestionnaireBot(db_session)
    sample = (
        "Alex Rivera\n"
        "chef.alex@example.com | Dubai, UAE\n"
        "Target Role: DevOps Engineer\n"
        "Skills: Python, Docker, Kubernetes, AWS, Terraform\n"
        "Experience: Site Reliability & DevOps Engineer (2020 - 2026)\n"
    )
    parsed = bot._heuristic_parse_cv(sample, "alex_cv.txt")
    assert parsed["first_name"] == "Alex"
    assert parsed["target_job_title"] == "DevOps Engineer"
    assert "Kubernetes" in parsed["skills"]
    assert "Chef" not in parsed["first_name"]


def test_hierarchy_service_supports_all_fields():
    eng_mgrs = get_target_manager_titles("Software Engineer")
    assert "Engineering Manager" in eng_mgrs
    assert "Outlet Manager" not in eng_mgrs
    assert "Executive Chef" not in eng_mgrs

    nurse_mgrs = get_target_manager_titles("Registered Nurse")
    assert "Charge Nurse" in nurse_mgrs or "Nursing Director" in nurse_mgrs
    assert "Outlet Manager" not in nurse_mgrs

    acct_mgrs = get_target_manager_titles("Senior Accountant")
    assert "Outlet Manager" not in acct_mgrs
    assert any("Finance" in t for t in acct_mgrs)
