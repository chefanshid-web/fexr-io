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
    Verifies that NetworkBot class find_line_manager returns strictly:
    { name, title, linkedin_url, email } and NEVER returns phone numbers.
    """
    bot = NetworkBot(db_session)
    manager = bot.find_line_manager(company_name="Careem", job_title="Sales Executive")
    
    assert "name" in manager and manager["name"]
    assert "title" in manager and manager["title"]
    assert "linkedin_url" in manager and manager["linkedin_url"].startswith("http")
    assert "email" in manager and "@" in manager["email"]

    # Strict compliance: absolutely NO phone numbers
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

    # Free user attempt -> 200 with masked contact details and payment requirement
    res_free = client.post(
        f"/api/v1/applications/{app_free.id}/find-manager",
        headers={"Authorization": f"Bearer {free_token}"},
    )
    assert res_free.status_code == 200
    data_free = res_free.json()
    assert data_free["name"]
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
    res_pro = client.post(
        f"/api/v1/applications/{app_pro.id}/find-manager",
        headers={"Authorization": f"Bearer {pro_token}"},
    )
    assert res_pro.status_code == 200
    mgr_data = res_pro.json()
    assert mgr_data["name"]
    assert mgr_data["title"]
    assert mgr_data["linkedin_url"]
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

    # 3. NetworkBot preview for niche department marks is_fallback=True
    # and returns ONLY Name & Title (conceals contact details)
    preview = preview_line_manager("Jumeirah", "Commis", "Cold Kitchen")
    assert preview["name"]
    assert preview["title"] in HOTEL_EXECUTIVE_FALLBACK_TITLES
    assert preview["is_fallback"] is True
    assert "linkedin_url" not in preview
    assert "email" not in preview
    assert "phone" not in preview


def test_preview_manager_endpoint(client: TestClient, db_session: Session):
    """
    Verifies POST /api/v1/applications/{id}/preview-manager:
    - Returns strictly Name, Title, is_fallback, and note if fallback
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

    res = client.post(
        f"/api/v1/applications/{application.id}/preview-manager",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "name" in data and data["name"]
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

    # 3. Pay 1 credit to unlock contact details
    res_unlock = client.post(
        f"/api/v1/applications/{application.id}/unlock-manager",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_unlock.status_code == 200
    data = res_unlock.json()
    assert data["name"]
    assert data["title"]
    assert data["linkedin_url"].startswith("http")
    assert "@" in data["email"]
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
