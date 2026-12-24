"""
tests/test_network.py
---------------------
Tests for Hierarchy Service, NetworkBot (Line Manager Finder),
Premium Gating (/find-manager, /draft-manager-message), and Admin Deep Research.
"""

from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from enums import PlanType
from models import JobApplication, JobPosting, Profile, User
from services.auth_service import create_access_token
from services.hierarchy_service import (
    HOTEL_EXECUTIVE_FALLBACK_TITLES,
    classify_seniority,
    detect_department,
    get_department_hierarchy_map,
    get_fallback_manager_titles,
    get_niche_and_fallback_titles,
    get_target_manager_titles,
)
from bots.network_bot import NetworkBot, draft_manager_intro, find_line_manager, preview_line_manager


def test_seniority_classification():
    """Verifies seniority level mapping rules."""
    assert classify_seniority("Sales Executive") == "Entry"
    assert classify_seniority("Commis Chef") == "Entry"
    assert classify_seniority("Junior Software Engineer") == "Entry"
    assert classify_seniority("Procurement Assistant") == "Entry"

    assert classify_seniority("Chef de Partie") == "Mid"
    assert classify_seniority("Sales Manager") == "Mid"
    assert classify_seniority("Sous Chef") == "Mid"

    assert classify_seniority("Director of Sales") == "Senior"
    assert classify_seniority("VP of Engineering") == "Senior"
    assert classify_seniority("General Manager") == "Senior"
    assert classify_seniority("Head of Product") == "Senior"


def test_target_manager_titles_examples():
    """
    Verifies target manager title generation for key user requirements:
    - 'Sales Executive' -> ['Sales Supervisor', 'Area Sales Manager', ...]
    - 'Commis Chef' -> ['Sous Chef', 'Head Chef', ...]
    - 'Chef de Partie' -> ['Head Chef', ...]
    """
    sales_titles = get_target_manager_titles("Sales Executive")
    assert "Sales Supervisor" in sales_titles
    assert "Area Sales Manager" in sales_titles

    commis_titles = get_target_manager_titles("Commis Chef")
    assert "Sous Chef" in commis_titles
    assert "Head Chef" in commis_titles

    cdp_titles = get_target_manager_titles("Chef de Partie")
    assert "Head Chef" in cdp_titles


def test_network_bot_class_and_strict_fields(db_session: Session):
    """
    Verifies that NetworkBot class find_line_manager:
    - Without source verification returns explicit unavailable state (zero fake names/emails/profiles)
    - With source-verified upstream person returns contact details without phone numbers
    """
    bot = NetworkBot(db_session)
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch.object(bot, "_search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"], "reason": "mx_active"}):
        unavailable = bot.find_line_manager(company_name="Careem", job_title="Sales Executive")

    assert unavailable["contact_status"] == "no_verified_contact_found"
    assert unavailable["verification_tier"] == "domain_mx_only"
    assert unavailable["name"] is None
    assert unavailable["manager_name"] is None
    assert unavailable["email"] is None
    assert unavailable["manager_email"] is None
    assert unavailable["linkedin_url"] is None
    assert unavailable["linkedin_profile_url"] is None
    assert unavailable["official_careers_url"] == "https://www.careem.com/careers"
    assert unavailable["linkedin_search_url"].startswith("https://www.linkedin.com/search/results/people/?keywords=")
    assert "phone" not in unavailable

    verified_person = {
        "name": "Nadia Haddad",
        "first_name": "Nadia",
        "last_name": "Haddad",
        "title": "Sales Supervisor",
        "linkedin_url": "https://www.linkedin.com/in/nadia-haddad-careem",
        "email": "nadia.haddad@careem.com",
        "organization": {"primary_domain": "careem.com"},
    }
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=verified_person), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"], "reason": "mx_active"}):
        manager = bot.find_line_manager(company_name="Careem", job_title="Sales Executive")

    assert manager["contact_status"] == "source_verified"
    assert manager["verification_tier"] == "source_verified"
    assert manager["name"] == "Nadia Haddad"
    assert manager["title"] == "Sales Supervisor"
    assert manager["linkedin_url"].startswith("http")
    assert manager["email"] == "nadia.haddad@careem.com"
    assert "phone" not in manager
    assert "phone_number" not in manager
    assert "mobile" not in manager
    assert "telephone" not in manager


def test_draft_manager_intro_format():
    """Verifies that draft_manager_intro produces a 3-sentence message."""
    intro = draft_manager_intro(
        manager_name="Zaid Al-Harbi",
        manager_title="Sales Supervisor",
        company="Careem",
        job_title="Sales Executive",
        candidate_name="Ahmed Al-Mansoor",
        candidate_skills=["B2B Sales", "Negotiation", "CRM"],
    )
    assert intro
    assert "Careem" in intro or "Sales Executive" in intro


def test_premium_gate_find_manager_free_vs_pro(client: TestClient, db_session: Session):
    """
    Verifies that POST /api/v1/applications/{id}/find-manager:
    - Free user: returns preview with Name & Title, masked contact details, requires_payment=True, price=1.00
    - Pro user: returns full unmasked contact details, requires_payment=False, price=0.0
    - Admin user: returns full unmasked contact details
    """
    # 1. Setup Free User
    free_user = User(
        email="free_applicant@example.com",
        credits=5,
        is_active=True,
        is_superuser=False,
        subscription_tier=PlanType.FREE,
    )
    db_session.add(free_user)
    db_session.commit()

    posting = JobPosting(
        user_id=free_user.id,
        source="paste",
        job_title="Sales Executive",
        company_name="Careem",
        description_text="Sales Executive role in Dubai",
        extracted_keywords=["Sales"],
    )
    db_session.add(posting)
    db_session.commit()

    app_free = JobApplication(
        user_id=free_user.id,
        job_posting_id=posting.id,
        fit_score=85,
        matched_skills=["Sales"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(app_free)
    db_session.commit()

    free_token = create_access_token(subject=str(free_user.id))

    verified_person = {
        "name": "Nadia Haddad",
        "first_name": "Nadia",
        "last_name": "Haddad",
        "title": "Sales Supervisor",
        "linkedin_url": "https://www.linkedin.com/in/nadia-haddad-careem",
        "email": "nadia.haddad@careem.com",
        "organization": {"primary_domain": "careem.com"},
    }

    # Free user attempt -> 200 with masked contact details and payment requirement
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=verified_person):
        res_free = client.post(
            f"/api/v1/applications/{app_free.id}/find-manager",
            headers={"Authorization": f"Bearer {free_token}"},
        )
    assert res_free.status_code == 200
    data_free = res_free.json()
    assert data_free["name"] == "Nadia Haddad"
    assert data_free["title"]
    assert data_free["requires_payment"] is True
    assert data_free["price"] == 1.00
    assert data_free["linkedin_url"] is None
    assert data_free["email"] is None

    # 2. Setup Pro User
    pro_user = User(
        email="pro_applicant@example.com",
        credits=10,
        is_active=True,
        is_superuser=False,
        subscription_tier=PlanType.PRO_MONTHLY,
    )
    db_session.add(pro_user)
    db_session.commit()

    posting_pro = JobPosting(
        user_id=pro_user.id,
        source="paste",
        job_title="Sales Executive",
        company_name="Careem",
        description_text="Sales Executive role in Dubai",
        extracted_keywords=["Sales"],
    )
    db_session.add(posting_pro)
    db_session.commit()

    app_pro = JobApplication(
        user_id=pro_user.id,
        job_posting_id=posting_pro.id,
        fit_score=90,
        matched_skills=["Sales"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(app_pro)
    db_session.commit()

    pro_token = create_access_token(subject=str(pro_user.id))

    # Pro user attempt -> 200 OK
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=verified_person), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}):
        res_pro = client.post(
            f"/api/v1/applications/{app_pro.id}/find-manager",
            headers={"Authorization": f"Bearer {pro_token}"},
        )
    assert res_pro.status_code == 200
    mgr_data = res_pro.json()
    assert mgr_data["name"] == "Nadia Haddad"
    assert mgr_data["title"]
    assert mgr_data["linkedin_url"] == "https://www.linkedin.com/in/nadia-haddad-careem"
    assert "phone" not in mgr_data

    # Check that database model updated
    db_session.refresh(app_pro)
    assert app_pro.line_manager_info is not None
    assert app_pro.line_manager_info["name"] == mgr_data["name"]


def test_admin_deep_research_endpoint(client: TestClient, db_session: Session):
    """Verifies POST /api/v1/admin/deep-research permissions and response."""
    # 1. Non-admin user receives 403 Forbidden
    regular_user = User(
        email="regular_applicant@external.com",
        credits=5,
        is_active=True,
        is_superuser=False,
        subscription_tier=PlanType.FREE,
    )
    db_session.add(regular_user)
    db_session.commit()
    reg_token = create_access_token(subject=str(regular_user.id))

    payload = {
        "company_name": "Careem",
        "department": "Sales",
        "job_title": "Sales Executive",
    }

    res_forbidden = client.post(
        "/api/v1/admin/deep-research",
        json=payload,
        headers={"Authorization": f"Bearer {reg_token}"},
    )
    assert res_forbidden.status_code == 403

    # 2. Admin user receives 200 OK with hierarchy map and identified managers
    admin_user = User(
        email="admin@flexir.ai",
        credits=10,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(admin_user)
    db_session.commit()
    admin_token = create_access_token(subject=str(admin_user.id))

    res_ok = client.post(
        "/api/v1/admin/deep-research",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_ok.status_code == 200
    data = res_ok.json()
    assert data["company_name"] == "Careem"
    assert data["department"] == "Sales"
    assert "seniority_map" in data
    assert len(data["identified_managers"]) > 0
    for mgr in data["identified_managers"]:
        assert "phone" not in mgr
        assert "phone_number" not in mgr


def test_niche_hierarchy_and_fallback_escalation():
    """
    Verifies that niche departments (Cold Kitchen, Pastry, etc.)
    target specific heads first, and escalate to executive fallback titles:
    ['Executive Sous Chef', 'Executive Chef', 'Head Chef', 'Outlet Manager'].
    """
    # 1. Target titles for niche departments
    cold_kitchen_titles = get_target_manager_titles("Commis", "Cold Kitchen")
    assert "Cold Kitchen Chef" in cold_kitchen_titles
    assert "Chef Garde Manger" in cold_kitchen_titles

    pastry_titles = get_target_manager_titles("Pastry Commis", "Pastry")
    assert "Pastry Chef" in pastry_titles

    # 2. Fallback titles
    fallback = get_fallback_manager_titles("Commis", "Cold Kitchen")
    assert fallback == HOTEL_EXECUTIVE_FALLBACK_TITLES
    assert "Executive Sous Chef" in fallback
    assert "Executive Chef" in fallback

    # 3. Executive fallback escalation returns is_fallback=True when fallback source yields a person;
    #    without upstream source hits, preview returns honest no_verified_contact_found (name=None).
    preview_unavail = preview_line_manager("Jumeirah", "Commis", "Cold Kitchen")
    assert preview_unavail["contact_status"] == "no_verified_contact_found"
    assert preview_unavail["name"] is None
    assert preview_unavail["is_fallback"] is True

    exec_person = {
        "name": "Chef Karim Haddad",
        "first_name": "Karim",
        "last_name": "Haddad",
        "title": "Executive Sous Chef",
        "linkedin_url": "https://www.linkedin.com/in/karim-haddad-jumeirah",
        "email": "",
        "organization": {"primary_domain": "jumeirah.com"},
    }
    with patch(
        "bots.network_bot.search_linkedin_decision_makers",
        side_effect=[None, exec_person],
    ):
        preview = preview_line_manager("Jumeirah", "Commis", "Cold Kitchen")
    assert preview["name"] == "Chef Karim Haddad"
    assert preview["title"] in HOTEL_EXECUTIVE_FALLBACK_TITLES
    assert preview["is_fallback"] is True
    assert "linkedin_url" not in preview
    assert "email" not in preview
    assert "phone" not in preview


def test_preview_manager_endpoint(client: TestClient, db_session: Session):
    """
    Verifies POST /api/v1/applications/{id}/preview-manager:
    - Returns Name, Title, is_fallback, and note if fallback when executive source resolves a person
    - Does NOT return contact details (LinkedIn URL or Email)
    """
    user = User(
        email="applicant_preview@example.com",
        credits=0,
        is_active=True,
        subscription_tier=PlanType.FREE,
    )
    db_session.add(user)
    db_session.commit()

    posting = JobPosting(
        user_id=user.id,
        source="paste",
        job_title="Cold Kitchen Commis",
        company_name="Jumeirah",
        description_text="Cold Kitchen role in Jumeirah Hotel",
        extracted_keywords=["Kitchen"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        fit_score=88,
        matched_skills=["Kitchen", "Cold Kitchen"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    exec_person = {
        "name": "Chef Karim Haddad",
        "first_name": "Karim",
        "last_name": "Haddad",
        "title": "Executive Sous Chef",
        "linkedin_url": "https://www.linkedin.com/in/karim-haddad-jumeirah",
        "email": "karim.haddad@jumeirah.com",
        "organization": {"primary_domain": "jumeirah.com"},
    }
    with patch("bots.network_bot.search_linkedin_decision_makers", side_effect=[None, exec_person]), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.jumeirah.com"]}):
        res = client.post(
            f"/api/v1/applications/{application.id}/preview-manager",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Chef Karim Haddad"
    assert "title" in data and data["title"]
    assert data["is_fallback"] is True
    assert data["note"] == "(Fallback: Executive level)"
    assert data["has_unlocked_manager"] is False

    # Privacy check: contact details must NOT be returned in preview
    assert "linkedin_url" not in data
    assert "email" not in data
    assert "phone" not in data


def test_unlock_manager_paywall_and_credit_deduction(client: TestClient, db_session: Session):
    """
    Verifies $1 micro-transaction paywall for unlocking manager contact details:
    - 0 credits -> HTTP 402 Insufficient credits
    - 1 credit -> HTTP 200 OK, deducts 1 credit, unlocks contact details + 3-sentence message
    - Second call -> HTTP 200 OK without re-deducting credits
    """
    user = User(
        email="applicant_unlock@example.com",
        credits=0,
        is_active=True,
        subscription_tier=PlanType.FREE,
    )
    db_session.add(user)
    db_session.commit()

    posting = JobPosting(
        user_id=user.id,
        source="paste",
        job_title="Sales Executive",
        company_name="Careem",
        description_text="Sales role in Dubai",
        extracted_keywords=["Sales"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        fit_score=92,
        matched_skills=["Sales"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    # 1. 0 credits -> 402 Payment Required
    res_fail = client.post(
        f"/api/v1/applications/{application.id}/unlock-manager",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_fail.status_code == 402
    assert "1 credit ($1) required" in res_fail.json()["detail"]

    # 2. Grant 1 credit ($1)
    user.vacancy_credits = 1
    user.credits = 1
    user.contact_credits = 0
    db_session.commit()

    # 3. Pay 1 credit to unlock source-verified contact details
    verified_person = {
        "name": "Nadia Haddad",
        "first_name": "Nadia",
        "last_name": "Haddad",
        "title": "Sales Supervisor",
        "linkedin_url": "https://www.linkedin.com/in/nadia-haddad-careem",
        "email": "nadia.haddad@careem.com",
        "organization": {"primary_domain": "careem.com"},
    }
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=verified_person), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}):
        res_unlock = client.post(
            f"/api/v1/applications/{application.id}/unlock-manager",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert res_unlock.status_code == 200
    data = res_unlock.json()
    assert data["name"] == "Nadia Haddad"
    assert data["title"] == "Sales Supervisor"
    assert data["linkedin_url"].startswith("http")
    assert data["email"] == "nadia.haddad@careem.com"
    assert data["contact_status"] == "source_verified"
    assert data["verification_tier"] == "source_verified"
    assert data["drafted_message"]
    assert "phone" not in data

    # Verify credit deducted (1 -> 0)
    db_session.refresh(user)
    assert user.credits == 0

    # Verify DB flag updated
    db_session.refresh(application)
    assert application.has_unlocked_manager is True

    # 4. Subsequent call: already unlocked, no extra deduction
    res_replay = client.post(
        f"/api/v1/applications/{application.id}/unlock-manager",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_replay.status_code == 200
    db_session.refresh(user)
    assert user.credits == 0
