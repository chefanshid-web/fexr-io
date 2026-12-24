"""
tests/test_community_and_support.py
-----------------------------------
Tests for Community Job Board, UnlockTransaction logging & auto-refunds,
and Feedback & Dispute Support Ticket System.
"""

import uuid
from decimal import Decimal
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from enums import PlanType
from models import CommunityPost, JobApplication, JobPosting, Profile, SupportTicket, UnlockTransaction, User
from services.auth_service import create_access_token


def test_community_post_creation_and_listing(client: TestClient, db_session: Session):
    """Verifies creating and listing community job board posts."""
    user = User(
        email="community_user@example.com",
        credits=5,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(subject=str(user.id))

    # 1. Create a community post
    post_payload = {
        "title": "Senior Product Manager",
        "company": "Careem",
        "description": "Leading mobility and fintech products across GCC with cross-functional engineering teams.",
        "location": "Dubai, UAE",
    }
    res_create = client.post(
        "/api/v1/community/posts",
        json=post_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_create.status_code == 201
    post_data = res_create.json()
    assert post_data["title"] == "Senior Product Manager"
    assert post_data["company"] == "Careem"
    assert post_data["location"] == "Dubai, UAE"

    # 2. List community posts
    res_list = client.get("/api/v1/community/posts")
    assert res_list.status_code == 200
    posts = res_list.json()
    assert len(posts) >= 1
    found = any(p["id"] == post_data["id"] for p in posts)
    assert found


def test_community_post_instant_analysis(client: TestClient, db_session: Session, mock_gemini):
    """
    Verifies that POST /api/v1/community/posts/{id}/analyze feeds the post
    directly into MatcherBot (Bot 3), deducting 1 credit and returning JobApplicationResponse.
    """
    user = User(
        email="analyst_user@example.com",
        credits=2,
        vacancy_credits=2,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Sara",
        last_name="Al-Ali",
        skills=["Product Management", "Agile", "SQL", "Fintech"],
        experience=[{"title": "Product Lead", "company": "FinCorp", "duration": "4 years"}],
        education=[],
        completion_percentage=100,
    )
    db_session.add(profile)

    post = CommunityPost(
        user_id=user.id,
        title="Fintech Product Manager",
        company="Tabby",
        description="We are hiring a Fintech Product Manager with strong background in Agile, SQL, and consumer payments.",
        location="Riyadh, KSA",
    )
    db_session.add(post)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    # Instant Analyze Community Post
    res_analyze = client.post(
        f"/api/v1/community/posts/{post.id}/analyze",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_analyze.status_code == 201
    app_data = res_analyze.json()
    assert app_data["fit_score"] > 0
    assert "job_posting" in app_data
    assert app_data["job_posting"]["company_name"] == "Tabby"

    # Verify 1 credit deducted
    db_session.refresh(user)
    assert user.credits == 1


def test_unlock_manager_transaction_logging(client: TestClient, db_session: Session):
    """
    Verifies that successful unlock creates an UnlockTransaction record
    with status='success' and raw telemetry data.
    """
    user = User(
        email="unlock_tx_user@example.com",
        credits=3,
        vacancy_credits=3,
        contact_credits=1,
        is_active=True,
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
        fit_score=90,
        matched_skills=["Sales"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    verified_person = {
        "name": "Rami Al-Farsi",
        "first_name": "Rami",
        "last_name": "Al-Farsi",
        "title": "Area Sales Manager",
        "linkedin_url": "https://www.linkedin.com/in/rami-alfarsi-careem",
        "email": "rami.alfarsi@careem.com",
        "organization": {"primary_domain": "careem.com"},
        "provider": "apollo.io",
    }
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=verified_person), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}):
        res_unlock = client.post(
            f"/api/v1/applications/{application.id}/unlock-manager",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert res_unlock.status_code == 200
    data = res_unlock.json()
    assert data["transaction_id"]
    assert data["contact_status"] == "source_verified"
    assert data["verification_tier"] == "source_verified"
    assert data["credit_refunded"] is False

    # Verify UnlockTransaction record in DB
    tx = db_session.query(UnlockTransaction).filter(UnlockTransaction.id == uuid.UUID(data["transaction_id"])).first()
    assert tx is not None
    assert tx.user_id == user.id
    assert tx.application_id == application.id
    assert tx.status == "success"
    assert tx.amount == Decimal("1.00")
    assert tx.apollo_data is not None


def test_unlock_manager_auto_refund_on_failure(client: TestClient, db_session: Session):
    """
    Verifies that if no verified decision-maker contact is found,
    an UnlockTransaction with status='refunded' is created, the contact credit
    is automatically restored (net 0 charge), and contact_status == 'no_verified_contact_found'
    is returned with credit_refunded=True.
    """
    user = User(
        email="unfindable_role_user@example.com",
        credits=2,
        vacancy_credits=2,
        contact_credits=2,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    # Company name configured to trigger unavailable contact state in NetworkBot
    posting = JobPosting(
        user_id=user.id,
        source="paste",
        job_title="Underwater Welder",
        company_name="no_manager_found",
        description_text="Highly niche underwater role with no decision-makers on LinkedIn",
        extracted_keywords=["Welding"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        fit_score=70,
        matched_skills=["Welding"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))

    res_fail = client.post(
        f"/api/v1/applications/{application.id}/unlock-manager",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_fail.status_code == 200, res_fail.text
    body = res_fail.json()
    assert body["contact_status"] == "no_verified_contact_found"
    assert body["credit_refunded"] is True
    assert body["name"] is None
    assert body["email"] is None
    assert body["linkedin_url"] is None
    assert body["linkedin_search_url"]
    assert "automatically restored" in body["message"].lower()

    # Verify credit was automatically restored (2 -> 1 -> 2)
    db_session.refresh(user)
    assert user.contact_credits == 2
    assert user.credits == 2

    # Verify UnlockTransaction with refunded status exists
    refunded_tx = (
        db_session.query(UnlockTransaction)
        .filter(UnlockTransaction.application_id == application.id)
        .first()
    )
    assert refunded_tx is not None
    assert refunded_tx.status == "refunded"


def test_support_ticket_flow_and_admin_refund(client: TestClient, db_session: Session):
    """
    Verifies candidate support ticket creation, admin listing,
    and admin resolution with automatic credit refund.
    """
    # 1. Candidate user
    user = User(
        email="dispute_candidate@example.com",
        credits=0,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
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
        has_unlocked_manager=True,
    )
    db_session.add(application)
    db_session.commit()

    tx = UnlockTransaction(
        user_id=user.id,
        application_id=application.id,
        amount=Decimal("1.00"),
        currency="USD",
        status="success",
        apollo_data={"test": True},
    )
    db_session.add(tx)
    db_session.commit()

    candidate_token = create_access_token(subject=str(user.id))

    # Candidate submits ticket
    ticket_payload = {
        "subject": "Incorrect Manager Email",
        "message": "The email provided bounced when sending outreach.",
        "application_id": str(application.id),
        "transaction_id": str(tx.id),
    }
    res_ticket = client.post(
        "/api/v1/support/ticket",
        json=ticket_payload,
        headers={"Authorization": f"Bearer {candidate_token}"},
    )
    assert res_ticket.status_code == 201
    ticket_data = res_ticket.json()
    ticket_id = ticket_data["id"]
    assert ticket_data["status"] == "open"
    assert ticket_data["unlock_transaction_id"] == str(tx.id)

    # Candidate can list their own tickets
    res_my_tickets = client.get(
        "/api/v1/support/tickets",
        headers={"Authorization": f"Bearer {candidate_token}"},
    )
    assert res_my_tickets.status_code == 200
    assert len(res_my_tickets.json()) >= 1

    # 2. Non-admin cannot access admin endpoint
    res_admin_forbidden = client.get(
        "/api/v1/admin/support/tickets",
        headers={"Authorization": f"Bearer {candidate_token}"},
    )
    assert res_admin_forbidden.status_code == 403

    # 3. Admin user
    admin = User(
        email="admin@flexir.ai",
        credits=10,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(admin)
    db_session.commit()
    admin_token = create_access_token(subject=str(admin.id))

    # Admin views tickets
    res_admin_list = client.get(
        "/api/v1/admin/support/tickets",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_admin_list.status_code == 200
    assert any(t["id"] == ticket_id for t in res_admin_list.json())

    # Admin resolves with refund
    resolve_payload = {
        "admin_notes": "Verified bounce. 1 credit refunded to user.",
        "refund": True,
    }
    res_resolve = client.post(
        f"/api/v1/admin/support/tickets/{ticket_id}/resolve",
        json=resolve_payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_resolve.status_code == 200
    resolved_data = res_resolve.json()
    assert resolved_data["status"] == "resolved"
    assert resolved_data["admin_notes"] == "Verified bounce. 1 credit refunded to user."

    # Verify contact credit refunded to candidate (0 -> 1)
    db_session.refresh(user)
    assert user.contact_credits == 1

    # Verify transaction marked refunded
    db_session.refresh(tx)
    assert tx.status == "refunded"

    # Verify application has_unlocked_manager reset
    db_session.refresh(application)
    assert application.has_unlocked_manager is False
