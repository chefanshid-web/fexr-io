"""Tests for the default CV view, its download gate, and the new pricing tier."""

from datetime import datetime, timezone
from decimal import Decimal

from enums import PaymentProvider, PaymentStatus, PlanType
from models import PaymentTransaction
from services.payment_service import PRICING_TIERS, PaymentGateway


def test_default_cv_is_free_and_composed_from_profile(client, auth_headers, test_profile):
    res = client.get("/api/v1/profile/me/cv", headers=auth_headers)
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["full_name"] == "Ahmed Al-Mansoor"
    assert data["email"] == "candidate@flexir.ai"
    assert data["location"] == "Dubai, UAE"
    assert "Python" in data["skills"]
    assert data["has_content"] is True
    assert data["cv_download_unlocked"] is False
    assert data["download_price_aed"] == 10.0
    assert data["experience"][0]["job_title"] == "Backend Engineer"


def test_cv_pdf_is_gated_until_entitlement(client, auth_headers, test_profile):
    res = client.get("/api/v1/profile/me/cv.pdf", headers=auth_headers)
    assert res.status_code == 402
    detail = res.json()["detail"]
    assert detail["payment_required"] is True
    assert detail["tier"] == "tier_cv_download_10"
    assert detail["amount"] == 10.0


def test_cv_pdf_downloads_once_unlocked(client, db_session, auth_headers, test_profile):
    test_profile.cv_download_unlocked = True
    db_session.commit()

    res = client.get("/api/v1/profile/me/cv.pdf", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert res.content.startswith(b"%PDF")
    assert "attachment" in res.headers["content-disposition"]


def test_cv_download_tier_is_a_one_time_ten_aed_purchase():
    tier = PRICING_TIERS["tier_cv_download_10"]
    assert tier["amount"] == Decimal("10.00")
    assert tier["currency"] == "AED"
    assert tier["vacancy_credits"] == 0
    assert tier["contact_credits"] == 0


def test_cv_tier_fulfilment_sets_profile_entitlement(db_session, test_user, test_profile, monkeypatch):
    from config import settings
    monkeypatch.setattr(settings, "DODO_PRODUCT_SINGLE", "cv_product")
    tx = PaymentTransaction(
        user_id=test_user.id,
        provider=PaymentProvider.DODO,
        provider_transaction_id="pay_cv_test_1",
        amount=Decimal("10.00"),
        currency="AED",
        credits_granted=0,
        purchase_tier="tier_cv_download_10",
        vacancy_credits_granted=0,
        contact_credits_granted=0,
        plan_type=PlanType.STARTER,
        status=PaymentStatus.PENDING,
        idempotency_key="cv-test-key-1",
        raw_payload={},
    )
    db_session.add(tx)
    db_session.commit()

    gateway = PaymentGateway(db_session)
    assert gateway._fulfill_payment(
        provider_tx_id="pay_cv_test_1",
        user_id_str=str(test_user.id),
        provider=tx.provider, fallback_tx_id=str(tx.id),
        payload={"status": "succeeded", "total_amount": 1000, "currency": "AED",
                 "checkout_session_id": tx.provider_transaction_id, "payment_id": "pay_123",
                 "product_cart": [{"product_id": "cv_product", "quantity": 1}],
                 "metadata": {"tier": tx.purchase_tier, "user_id": str(tx.user_id), "transaction_id": str(tx.id)}},
    )

    db_session.refresh(test_profile)
    assert test_profile.cv_download_unlocked is True
    assert isinstance(test_profile.cv_unlocked_at, datetime)

    # No wallet credits should leak out of a document purchase.
    db_session.refresh(test_user)
    assert (test_user.vacancy_credits or 0) == 5
    assert (test_user.contact_credits or 0) == 2
