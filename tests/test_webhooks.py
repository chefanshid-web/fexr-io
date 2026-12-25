"""
tests/test_webhooks.py
----------------------
Tests for Stripe and Tap webhook signature verification, health checks,
and payment idempotency (double-spend prevention).
"""

from decimal import Decimal
from unittest.mock import patch
import pytest
import time
from uuid import UUID
from config import settings

from enums import PaymentProvider, PaymentStatus, PlanType
from models import PaymentTransaction, User


@pytest.fixture
def owned_application(db_session, test_user):
    from models import JobApplication, JobPosting
    job = JobPosting(user_id=test_user.id, job_title="Engineer", company_name="Example",
                     description_text="Engineering")
    db_session.add(job)
    db_session.flush()
    app = JobApplication(user_id=test_user.id, job_posting_id=job.id)
    db_session.add(app)
    db_session.commit()
    return str(app.id)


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
        amount=Decimal("11.50"),
        currency="AED", purchase_tier="tier_single_unlock_10",
        vacancy_credits_granted=credits_to_grant,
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
                "payment_status": "paid", "amount_total": 1150, "currency": "aed",
                "metadata": {"tier": tx.purchase_tier, "user_id": str(tx.user_id), "transaction_id": str(tx.id)},
            }
        },
    }

    with patch.object(settings, "STRIPE_WEBHOOK_SECRET", "whsec_fixture"), patch("stripe.Webhook.construct_event", return_value=fake_stripe_event):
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
        "metadata": {"tier": tx.purchase_tier, "user_id": str(tx.user_id), "transaction_id": str(tx.id), "application_id": str(app.id)},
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


def test_paddle_checkout_live_and_sandbox_fallback(client, db_session, test_user, auth_headers, owned_application):
    """
    Verifies Paddle checkout & topup creation:
      1. Without live Paddle keys -> cleanly returns mock_paddle checkout URL pointing to flexir-ai.pages.dev.
      2. With PADDLE_API_KEY + price ID configured -> calls Paddle /transactions with custom_data and returns hosted URL.
    """
    from config import settings

    with patch.object(settings, "FRONTEND_URL", "https://flexir-ai.pages.dev"), \
         patch.object(settings, "PADDLE_API_KEY", ""), \
         patch.object(settings, "PADDLE_PRICE_TOPUP_25", ""):
        sandbox_resp = client.post(
            "/api/v1/payments/topup",
            headers=auth_headers,
            json={"tier": "topup_25", "provider": "paddle"},
        )
    assert sandbox_resp.status_code == 200
    assert "https://flexir-ai.pages.dev/dashboard?mock_paddle=" in sandbox_resp.json()["checkout_url"]

    captured = {}

    class FakePaddleResp:
        status_code = 201

        @staticmethod
        def json():
            return {
                "data": {
                    "id": "txn_01livepaddle123",
                    "checkout": {"url": "https://sandbox-checkout.paddle.com/txn_01livepaddle123"},
                }
            }

    def fake_paddle_post(url, json=None, headers=None, timeout=10):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakePaddleResp()

    with patch.object(settings, "FRONTEND_URL", "https://flexir-ai.pages.dev"), \
         patch.object(settings, "PADDLE_API_KEY", "pdl_live_secret_key"), \
         patch.object(settings, "PADDLE_ENVIRONMENT", "sandbox"), \
         patch.object(settings, "PADDLE_PRICE_BUNDLE", "pri_bundle_20"), \
         patch("services.payment_service.requests.post", side_effect=fake_paddle_post):
        live_resp = client.post(
            "/api/v1/payments/checkout",
            headers=auth_headers,
            json={
                "plan_type": "starter",
                "provider": "paddle",
                "amount": 20,
                "currency": "AED",
                "credits": 10,
                "purchase_tier": "tier_bundle_with_manager_20",
                "application_id": owned_application,
                "add_manager": True,
            },
        )
    assert live_resp.status_code == 200
    assert live_resp.json()["checkout_url"] == "https://sandbox-checkout.paddle.com/txn_01livepaddle123"
    assert captured["url"] == "https://sandbox-api.paddle.com/transactions"
    assert captured["json"]["items"] == [{"price_id": "pri_bundle_20", "quantity": 1}]
    assert captured["json"]["custom_data"]["tier"] == "tier_bundle_with_manager_20"
    assert captured["json"]["custom_data"]["application_id"] == owned_application
    assert captured["json"]["custom_data"]["include_manager"] is True


def test_paddle_webhook_signature_idempotency_and_fulfillment(client, db_session, test_user, auth_headers, monkeypatch):
    """
    Verifies POST /api/v1/payments/webhook/paddle:
      - Rejects missing/invalid Paddle-Signature with HTTP 400.
      - Verifies ts=...;h1=... HMAC-SHA256 signature on transaction.completed.
      - Credits topup_25 idempotently AND unlocks target application + Line Manager + HeadBot 5-file bundle once.
    """
    import hashlib
    import hmac
    import json as py_json
    from config import settings
    from enums import ApplicationStatus
    from models import JobApplication, JobPosting

    monkeypatch.setattr(settings, "PADDLE_PRICE_TOPUP_25", "topup_product")
    monkeypatch.setattr(settings, "PADDLE_PRICE_BUNDLE", "bundle_product")
    # Case A: Wallet top-up (25 credits) + idempotency
    initial_vac = test_user.vacancy_credits or 0
    with patch.object(settings, "PADDLE_API_KEY", ""):
        res_topup = client.post(
            "/api/v1/payments/topup",
            headers=auth_headers,
            json={"tier": "topup_25", "provider": "paddle"},
        )
    assert res_topup.status_code == 200
    topup_tx_id = res_topup.json()["transaction_id"]

    paddle_wh_secret = "pdl_ntfset_test_secret_abc123"
    ts = str(int(time.time()))
    topup_event = {
        "event_type": "transaction.completed",
        "data": {
            "id": db_session.get(PaymentTransaction, UUID(topup_tx_id)).provider_transaction_id,
            "currency_code": "AED",
            "details": {"totals": {"grand_total": "2650"}},
            "items": [{"price": {"id": "topup_product"}, "quantity": 1}],
            "status": "completed",
            "custom_data": {
                "transaction_id": topup_tx_id,
                "user_id": str(test_user.id),
                "tier": "topup_25",
            },
        },
    }
    raw_topup = py_json.dumps(topup_event).encode("utf-8")
    valid_h1 = hmac.new(paddle_wh_secret.encode("utf-8"), f"{ts}:".encode("utf-8") + raw_topup, hashlib.sha256).hexdigest()

    with patch.object(settings, "PADDLE_WEBHOOK_SECRET", paddle_wh_secret):
        # Missing signature -> 400
        assert client.post("/api/v1/payments/webhook/paddle", content=raw_topup).status_code == 400
        # Invalid signature -> 400
        assert (
            client.post(
                "/api/v1/payments/webhook/paddle",
                content=raw_topup,
                headers={"Paddle-Signature": f"ts={ts};h1=deadbeef"},
            ).status_code
            == 400
        )
        # Valid signature -> 200 + +25 credits
        ok = client.post(
            "/api/v1/payments/webhook/paddle",
            content=raw_topup,
            headers={"Paddle-Signature": f"ts={ts};h1={valid_h1}"},
        )
        assert ok.status_code == 200
        db_session.refresh(test_user)
        assert test_user.vacancy_credits == initial_vac + 25

        # Replay -> 200, no duplicate credits
        ok2 = client.post(
            "/api/v1/payments/webhook/paddle",
            content=raw_topup,
            headers={"Paddle-Signature": f"ts={ts};h1={valid_h1}"},
        )
        assert ok2.status_code == 200
        db_session.refresh(test_user)
        assert test_user.vacancy_credits == initial_vac + 25

    # Case B: Target application unlock + Line Manager add-on + HeadBot 5-file dispatch
    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Head of Growth",
        company_name="Talabat",
        description_text="Scale marketplace growth across GCC.",
        source_url="https://boards.greenhouse.io/talabat/jobs/999",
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

    res_unlock = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        headers=auth_headers,
        json={"add_manager": True, "provider": "paddle"},
    )
    assert res_unlock.status_code == 200
    assert res_unlock.json()["payment_required"] is True

    unlock_tx = (
        db_session.query(PaymentTransaction)
        .filter(PaymentTransaction.user_id == test_user.id, PaymentTransaction.provider == PaymentProvider.PADDLE, PaymentTransaction.status == PaymentStatus.PENDING)
        .first()
    )
    assert unlock_tx is not None

    unlock_event = {
        "event_type": "transaction.completed",
        "data": {
            "id": unlock_tx.provider_transaction_id,
            "currency_code": "AED",
            "details": {"totals": {"grand_total": "2150"}},
            "items": [{"price": {"id": "bundle_product"}, "quantity": 1}],
            "status": "completed",
            "custom_data": {
                "transaction_id": str(unlock_tx.id),
                "user_id": str(test_user.id),
                "tier": "tier_bundle_with_manager_20",
                "application_id": str(app.id),
                "include_manager": True,
            },
        },
    }
    raw_unlock = py_json.dumps(unlock_event).encode("utf-8")
    unlock_h1 = hmac.new(paddle_wh_secret.encode("utf-8"), f"{ts}:".encode("utf-8") + raw_unlock, hashlib.sha256).hexdigest()

    with patch.object(settings, "PADDLE_WEBHOOK_SECRET", paddle_wh_secret), \
         patch("bots.head_bot.HeadBot.process_application_ready", return_value=True) as mock_headbot:
        r_ok = client.post(
            "/api/v1/payments/webhook/paddle",
            content=raw_unlock,
            headers={"Paddle-Signature": f"ts={ts};h1={unlock_h1}"},
        )
        assert r_ok.status_code == 200
        assert mock_headbot.call_count == 1

        db_session.refresh(app)
        assert app.is_unlocked is True
        assert app.has_manager_addon is True

        # Replay -> idempotent
        r_dup = client.post(
            "/api/v1/payments/webhook/paddle",
            content=raw_unlock,
            headers={"Paddle-Signature": f"ts={ts};h1={unlock_h1}"},
        )
        assert r_dup.status_code == 200
        assert mock_headbot.call_count == 1


def test_dodo_checkout_live_and_sandbox_fallback(client, db_session, test_user, auth_headers, owned_application):
    """
    Verifies Dodo Payments checkout & topup creation:
      1. Without live Dodo keys -> cleanly returns mock_dodo checkout URL pointing to flexir-ai.pages.dev.
      2. With DODO_API_KEY + product ID configured -> calls Dodo /checkouts with product_cart, metadata, and return_url.
    """
    from config import settings

    with patch.object(settings, "FRONTEND_URL", "https://flexir-ai.pages.dev"), \
         patch.object(settings, "DODO_API_KEY", ""), \
         patch.object(settings, "DODO_PRODUCT_TOPUP_25", ""):
        sandbox_resp = client.post(
            "/api/v1/payments/topup",
            headers=auth_headers,
            json={"tier": "topup_25", "provider": "dodo"},
        )
    assert sandbox_resp.status_code == 200
    assert "https://flexir-ai.pages.dev/dashboard?mock_dodo=" in sandbox_resp.json()["checkout_url"]

    captured = {}

    class FakeDodoResp:
        status_code = 200

        @staticmethod
        def json():
            return {
                "session_id": "cks_dodo_live_123",
                "checkout_url": "https://checkout.dodopayments.com/session/cks_dodo_live_123",
            }

    def fake_dodo_post(url, json=None, headers=None, timeout=10):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakeDodoResp()

    with patch.object(settings, "FRONTEND_URL", "https://flexir-ai.pages.dev"), \
         patch.object(settings, "DODO_API_KEY", "dodo_live_secret_key"), \
         patch.object(settings, "DODO_ENVIRONMENT", "test_mode"), \
         patch.object(settings, "DODO_PRODUCT_BUNDLE", "pdt_bundle_20"), \
         patch("services.payment_service.requests.post", side_effect=fake_dodo_post):
        live_resp = client.post(
            "/api/v1/payments/checkout",
            headers=auth_headers,
            json={
                "plan_type": "starter",
                "provider": "dodo",
                "amount": 20,
                "currency": "AED",
                "credits": 10,
                "purchase_tier": "tier_bundle_with_manager_20",
                "application_id": owned_application,
                "add_manager": True,
            },
        )
    assert live_resp.status_code == 200
    assert live_resp.json()["checkout_url"] == "https://checkout.dodopayments.com/session/cks_dodo_live_123"
    assert captured["url"] == "https://test.dodopayments.com/checkouts"
    assert captured["json"]["product_cart"] == [{"product_id": "pdt_bundle_20", "quantity": 1}]
    assert captured["json"]["metadata"]["tier"] == "tier_bundle_with_manager_20"
    assert captured["json"]["metadata"]["application_id"] == owned_application
    assert captured["json"]["metadata"]["include_manager"] == "true"
    assert captured["json"]["return_url"].startswith("https://flexir-ai.pages.dev/dashboard?payment=success")


def test_dodo_webhook_standard_webhooks_signature_idempotency_and_fulfillment(client, db_session, test_user, auth_headers, monkeypatch):
    """
    Verifies POST /api/v1/payments/webhook/dodo:
      - Rejects missing/invalid Standard Webhooks headers (webhook-id, webhook-timestamp, webhook-signature) with HTTP 400.
      - Verifies whsec_ base64 HMAC-SHA256 signature on payment.succeeded and subscription.active.
      - Credits topup_25 idempotently AND unlocks target application + Line Manager + HeadBot 5-file bundle once.
    """
    import base64
    import hashlib
    import hmac
    import json as py_json
    from config import settings
    from enums import ApplicationStatus
    from models import JobApplication, JobPosting

    raw_key = b"super_secret_dodo_webhook_key_32b"
    dodo_wh_secret = "whsec_" + base64.b64encode(raw_key).decode("utf-8")

    def sign_dodo(wh_id: str, wh_ts: str, body_bytes: bytes) -> dict:
        signed = f"{wh_id}.{wh_ts}.".encode("utf-8") + body_bytes
        digest = base64.b64encode(hmac.new(raw_key, signed, hashlib.sha256).digest()).decode("utf-8")
        return {
            "webhook-id": wh_id,
            "webhook-timestamp": wh_ts,
            "webhook-signature": f"v1,{digest}",
        }

    monkeypatch.setattr(settings, "DODO_PRODUCT_TOPUP_25", "topup_product")
    monkeypatch.setattr(settings, "DODO_PRODUCT_BUNDLE", "bundle_product")
    # Case A: Wallet top-up (25 credits) + idempotency
    initial_vac = test_user.vacancy_credits or 0
    with patch.object(settings, "DODO_API_KEY", ""):
        res_topup = client.post(
            "/api/v1/payments/topup",
            headers=auth_headers,
            json={"tier": "topup_25", "provider": "dodo"},
        )
    assert res_topup.status_code == 200
    topup_tx_id = res_topup.json()["transaction_id"]

    topup_event = {
        "type": "payment.succeeded",
        "data": {
            "payment_id": "pay_dodo_001",
            "checkout_session_id": db_session.get(PaymentTransaction, UUID(topup_tx_id)).provider_transaction_id,
            "total_amount": 2650, "currency": "AED",
            "product_cart": [{"product_id": "topup_product", "quantity": 1}],
            "status": "succeeded",
            "metadata": {
                "transaction_id": topup_tx_id,
                "user_id": str(test_user.id),
                "tier": "topup_25",
            },
        },
    }
    raw_topup = py_json.dumps(topup_event).encode("utf-8")
    headers_topup = sign_dodo("msg_001", str(int(time.time())), raw_topup)

    with patch.object(settings, "DODO_WEBHOOK_SECRET", dodo_wh_secret):
        # Missing headers -> 400
        assert client.post("/api/v1/payments/webhook/dodo", content=raw_topup).status_code == 400
        # Invalid signature -> 400
        assert (
            client.post(
                "/api/v1/payments/webhook/dodo",
                content=raw_topup,
                headers={
                    "webhook-id": "msg_001",
                    "webhook-timestamp": str(int(time.time())),
                    "webhook-signature": "v1,invalidbase64sig==",
                },
            ).status_code
            == 400
        )
        # Valid signature -> 200 + +25 credits
        ok = client.post("/api/v1/payments/webhook/dodo", content=raw_topup, headers=headers_topup)
        assert ok.status_code == 200
        db_session.refresh(test_user)
        assert test_user.vacancy_credits == initial_vac + 25

        # Replay -> 200, no duplicate credits
        ok2 = client.post("/api/v1/payments/webhook/dodo", content=raw_topup, headers=headers_topup)
        assert ok2.status_code == 200
        db_session.refresh(test_user)
        assert test_user.vacancy_credits == initial_vac + 25

    # Case B: Target application unlock + Line Manager add-on + HeadBot 5-file dispatch via subscription.active/payment.succeeded
    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    db_session.commit()

    job = JobPosting(
        user_id=test_user.id,
        job_title="Director of Engineering",
        company_name="Noon",
        description_text="Lead core commerce architecture in Dubai.",
        source_url="https://boards.greenhouse.io/noon/jobs/777",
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

    res_unlock = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        headers=auth_headers,
        json={"add_manager": True, "provider": "dodo"},
    )
    assert res_unlock.status_code == 200
    assert res_unlock.json()["payment_required"] is True

    unlock_tx = (
        db_session.query(PaymentTransaction)
        .filter(
            PaymentTransaction.user_id == test_user.id,
            PaymentTransaction.provider == PaymentProvider.DODO,
            PaymentTransaction.status == PaymentStatus.PENDING,
        )
        .first()
    )
    assert unlock_tx is not None

    unlock_event = {
        "type": "payment.succeeded",
        "data": {
            "payment_id": "pay_dodo_002", "status": "succeeded",
            "total_amount": 2150, "currency": "AED",
            "product_cart": [{"product_id": "bundle_product", "quantity": 1}],
            "checkout_session_id": unlock_tx.provider_transaction_id,
            "metadata": {
                "transaction_id": str(unlock_tx.id),
                "user_id": str(test_user.id),
                "tier": "tier_bundle_with_manager_20",
                "application_id": str(app.id),
                "include_manager": "true",
            },
        },
    }
    raw_unlock = py_json.dumps(unlock_event).encode("utf-8")
    headers_unlock = sign_dodo("msg_002", str(int(time.time())), raw_unlock)

    with patch.object(settings, "DODO_WEBHOOK_SECRET", dodo_wh_secret), \
         patch("bots.head_bot.HeadBot.process_application_ready", return_value=True) as mock_headbot:
        r_ok = client.post("/api/v1/payments/webhook/dodo", content=raw_unlock, headers=headers_unlock)
        assert r_ok.status_code == 200
        assert mock_headbot.call_count == 1

        db_session.refresh(app)
        assert app.is_unlocked is True
        assert app.has_manager_addon is True

        # Replay -> idempotent
        r_dup = client.post("/api/v1/payments/webhook/dodo", content=raw_unlock, headers=headers_unlock)
        assert r_dup.status_code == 200
        assert mock_headbot.call_count == 1




