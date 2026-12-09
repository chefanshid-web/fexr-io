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


def test_checkout_redirects_use_cloudflare_pages_and_tap_post_url(client, db_session, test_user, auth_headers):
    """Stripe and Tap checkouts default to https://flexir-ai.pages.dev (never legacy vercel.app) and Tap includes post webhook URL."""
    from config import Settings, settings

    assert Settings.model_fields["FRONTEND_URL"].default == "https://flexir-ai.pages.dev"

    captured_stripe_args = {}
    captured_tap_payload = {}

    def fake_stripe_create(**kwargs):
        captured_stripe_args.update(kwargs)
        sess = type("Sess", (), {"id": "cs_cf_123", "url": "https://checkout.stripe.com/pay/cs_cf_123"})()
        return sess

    class FakeResp:
        status_code = 200

        @staticmethod
        def json():
            return {"id": "chg_cf_123", "transaction": {"url": "https://tap.company/pay/chg_cf_123"}}

    def fake_requests_post(url, json=None, headers=None, timeout=10):
        captured_tap_payload.update(json or {})
        return FakeResp()

    with patch.object(settings, "FRONTEND_URL", "https://frontend-opal-tau-20.vercel.app"), \
         patch("stripe.checkout.Session.create", side_effect=fake_stripe_create):
        r1 = client.post(
            "/api/v1/payments/checkout",
            headers=auth_headers,
            json={
                "plan_type": "starter",
                "provider": "stripe",
                "amount": 10,
                "currency": "AED",
                "credits": 10,
                "purchase_tier": "tier_single_unlock_10",
            },
        )
    assert r1.status_code == 200
    assert captured_stripe_args["success_url"].startswith("https://flexir-ai.pages.dev/dashboard?payment=success")
    assert captured_stripe_args["cancel_url"] == "https://flexir-ai.pages.dev/dashboard?payment=cancelled"

    with patch.object(settings, "FRONTEND_URL", "https://flexir-ai.pages.dev"), \
         patch("services.payment_service.requests.post", side_effect=fake_requests_post):
        r2 = client.post(
            "/api/v1/payments/checkout",
            headers=auth_headers,
            json={
                "plan_type": "starter",
                "provider": "tap",
                "amount": 25,
                "currency": "AED",
                "credits": 25,
                "purchase_tier": "topup_25",
            },
        )
    assert r2.status_code == 200
    assert captured_tap_payload["redirect"]["url"].startswith("https://flexir-ai.pages.dev/dashboard?payment=success")
    assert captured_tap_payload["post"]["url"].endswith("/api/v1/payments/webhook/tap")
    assert float(captured_tap_payload["amount"]) == 26.5


def test_tap_webhook_signature_and_auto_unlock_with_headbot_dispatch(client, db_session, test_user, auth_headers):
    """
    Verifies:
      1. Tap webhook validates HMAC-SHA256 hashstring when TAP_WEBHOOK_SECRET is live.
      2. Captured Tap webhook for a bundled unlock transaction unlocks application + manager add-on,
         dispatches the 5-file bundle via HeadBot once, and ignores replay idempotently.
    """
    import hashlib
    import hmac
    import json as py_json
    from config import settings
    from enums import ApplicationStatus
    from models import JobApplication, JobPosting

    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Senior Product Manager",
        company_name="Careem",
        description_text="Own core platform roadmap in Dubai.",
        source_url="https://boards.greenhouse.io/careem/jobs/123456",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        is_unlocked=False,
        has_manager_addon=False,
    )
    db_session.add(app)
    db_session.commit()

    # Trigger /unlock -> creates pending tx bound to app.id with add_manager=True (20 AED + 1.50 AED fee)
    res_unlock = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        headers=auth_headers,
        json={"add_manager": True, "provider": "tap"},
    )
    assert res_unlock.status_code == 200
    assert res_unlock.json()["payment_required"] is True

    tx = db_session.query(PaymentTransaction).filter(PaymentTransaction.user_id == test_user.id).first()
    assert tx is not None
    assert tx.amount == Decimal("21.50")

    tap_payload = {
        "id": tx.provider_transaction_id,
        "status": "CAPTURED",
        "amount": 21.5,
        "currency": "AED",
        "reference": {"transaction": str(tx.id), "gateway": "gw_1", "payment": "pm_1"},
        "transaction": {"created": "1700000000"},
    }
    raw_bytes = py_json.dumps(tap_payload).encode("utf-8")

    live_secret = "tap_whsec_live_123456"
    canonical = (
        f"x_id{tap_payload['id']}x_amount21.50x_currencyAED"
        f"x_gateway_referencegw_1x_payment_referencepm_1x_statusCAPTURED"
        f"x_created1700000000"
    ).encode("utf-8")
    valid_hash = hmac.new(live_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

    with patch.object(settings, "TAP_WEBHOOK_SECRET", live_secret), \
         patch("bots.head_bot.HeadBot.process_application_ready", return_value=True) as mock_headbot:
        # Bad signature -> 400
        bad_resp = client.post(
            "/api/v1/payments/webhook/tap",
            content=raw_bytes,
            headers={"hashstring": "bad_sig"},
        )
        assert bad_resp.status_code == 400

        # Valid signature -> 200, unlocks app + manager add-on + calls HeadBot once
        ok_resp = client.post(
            "/api/v1/payments/webhook/tap",
            content=raw_bytes,
            headers={"hashstring": valid_hash},
        )
        assert ok_resp.status_code == 200
        assert mock_headbot.call_count == 1

        db_session.refresh(app)
        db_session.refresh(tx)
        assert app.is_unlocked is True
        assert app.has_manager_addon is True
        assert tx.status == PaymentStatus.COMPLETED

        # Replay -> 200 idempotent, HeadBot NOT called again
        replay_resp = client.post(
            "/api/v1/payments/webhook/tap",
            content=raw_bytes,
            headers={"hashstring": valid_hash},
        )
        assert replay_resp.status_code == 200
        assert mock_headbot.call_count == 1


