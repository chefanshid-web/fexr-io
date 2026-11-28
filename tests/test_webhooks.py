"""
tests/test_webhooks.py
----------------------
Tests for Stripe and Tap webhook signature verification, health checks,
and payment idempotency (double-spend prevention).
"""

from decimal import Decimal
from unittest.mock import patch
import pytest

from enums import PaymentProvider, PaymentStatus, PlanType
from models import PaymentTransaction, User


def test_stripe_webhook_missing_signature(client):
    """Verifies Stripe webhook rejects requests missing the stripe-signature header."""
    response = client.post("/api/v1/payments/webhook/stripe", content=b"{}")
    assert response.status_code == 400


def test_stripe_webhook_invalid_signature(client):
    """Verifies Stripe webhook rejects forged or invalid signatures."""
    response = client.post(
        "/api/v1/payments/webhook/stripe",
        content=b'{"type":"checkout.session.completed"}',
        headers={"stripe-signature": "invalid_signature_hash"},
    )
    assert response.status_code == 400


def test_tap_webhook_missing_payload(client):
    """Verifies Tap webhook fails safe when given empty/malformed payload."""
    response = client.post("/api/v1/payments/webhook/tap", content=b"{}")
    assert response.status_code in (400, 500)


def test_health_endpoint(client):
    """Verifies system health check responds with 200 OK and FLEXIR.AI service label."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "FLEXIR.AI API"


def test_stripe_webhook_success_and_idempotency(client, db_session, test_user):
    """
    Verifies:
      1. Valid Stripe webhook grants purchased credits and marks transaction COMPLETED.
      2. Replayed/duplicate webhook deliveries do NOT grant duplicate credits (idempotent).
    """
    initial_credits = test_user.credits  # 5
    credits_to_grant = 10
    session_id = "cs_test_mock_session_123"

    # Pre-seed the pending transaction in DB
    tx = PaymentTransaction(
        user_id=test_user.id,
        provider=PaymentProvider.STRIPE,
        provider_transaction_id=session_id,
        amount=Decimal("29.000"),
        currency="USD",
        credits_granted=credits_to_grant,
        plan_type=PlanType.STARTER,
        status=PaymentStatus.PENDING,
        idempotency_key=f"stripe_{session_id}",
    )
    db_session.add(tx)
    db_session.commit()

    fake_stripe_event = {
        "id": "evt_test_123",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "client_reference_id": str(test_user.id),
                "payment_status": "paid",
            }
        },
    }

    with patch("stripe.Webhook.construct_event", return_value=fake_stripe_event):
        # 1st Delivery: Process & Grant
        resp1 = client.post(
            "/api/v1/payments/webhook/stripe",
            content=b'{"mock":"payload"}',
            headers={"stripe-signature": "valid_mock_signature"},
        )
        assert resp1.status_code == 200

        db_session.refresh(test_user)
        db_session.refresh(tx)
        assert test_user.credits == initial_credits + credits_to_grant
        assert tx.status == PaymentStatus.COMPLETED

        # 2nd Delivery: Webhook Replay
        resp2 = client.post(
            "/api/v1/payments/webhook/stripe",
            content=b'{"mock":"payload"}',
            headers={"stripe-signature": "valid_mock_signature"},
        )
        assert resp2.status_code == 200

        db_session.refresh(test_user)
        assert test_user.credits == initial_credits + credits_to_grant

