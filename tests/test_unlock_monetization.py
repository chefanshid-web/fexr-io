import uuid
import pytest
from enums import ApplicationStatus
from models import JobApplication, JobPosting, User

def test_first_application_unlock_is_free(client, test_user, auth_headers, db_session):
    test_user.free_unlocks_used = 0
    test_user.vacancy_credits = 0
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Executive Sous Chef",
        company_name="Mandarin Oriental",
        description_text="Luxury culinary operations and kitchen leadership.",
        source_url="https://careers.mandarinoriental.com/job/123",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
    )
    db_session.add(app)
    db_session.commit()

    res = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        json={"add_manager": False},
        headers=auth_headers
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["is_unlocked"] is True
    assert data["is_free"] is True
    assert data["apply_url"] == "https://careers.mandarinoriental.com/job/123"
    
    db_session.refresh(test_user)
    assert test_user.free_unlocks_used == 1

def test_second_application_insufficient_credits_triggers_checkout(client, test_user, auth_headers, db_session):
    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Chef De Partie",
        company_name="Burj Al Arab",
        description_text="Fine dining brigade leadership.",
        source_url="https://careers.jumeirah.com/job/456",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
    )
    db_session.add(app)
    db_session.commit()

    res = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        json={"add_manager": False},
        headers=auth_headers
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["payment_required"] is True
    assert "checkout_url" in data and data["checkout_url"]

def test_subsequent_application_with_credits_deducts_smoothly(client, test_user, auth_headers, db_session):
    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 25
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Pastry Chef",
        company_name="Atlantis The Royal",
        description_text="Luxury pastry and bakery production.",
        source_url="https://careers.atlantis.com/job/789",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
    )
    db_session.add(app)
    db_session.commit()

    res = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        json={"add_manager": False},
        headers=auth_headers
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["is_unlocked"] is True
    assert data["apply_url"] == "https://careers.atlantis.com/job/789"
    
    db_session.refresh(test_user)
    assert test_user.vacancy_credits == 15

def test_wallet_topup_endpoint(client, test_user, auth_headers):
    res = client.post(
        "/api/v1/payments/topup",
        json={"tier": "topup_25"},
        headers=auth_headers
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert "checkout_url" in data and data["checkout_url"]
