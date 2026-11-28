import time
from decimal import Decimal
from unittest.mock import MagicMock, patch
import pytest

from bots.hunter_bot import search_jobs, clear_jsearch_cache, _JSEARCH_CACHE
from enums import ApplicationStatus, PaymentProvider, PlanType
from models import JobApplication, JobPosting, User
from services.payment_service import PaymentGateway, GATEWAY_FEE_AED


def test_admin_unlock_bypass_unlimited_and_free(client, db_session):
    """Admin users bypass all payment checks and credit limits with 0 AED charge."""
    admin_user = User(
        email="chefanshid@gmail.com",
        role="admin",
        free_unlocks_used=99,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()

    from services.auth_service import create_access_token
    token = create_access_token(subject=str(admin_user.id))
    headers = {"Authorization": f"Bearer {token}"}

    job = JobPosting(
        user_id=admin_user.id,
        job_title="Corporate Culinary Director",
        company_name="Jumeirah Group Worldwide",
        description_text="Global culinary brand oversight across UAE, UK, and Europe.",
        source_url="https://careers.jumeirah.com/jobs/corp-dir-1",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=admin_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
    )
    db_session.add(app)
    db_session.commit()

    # Admin requests unlock with manager add-on
    res = client.post(
        f"/api/v1/applications/{app.id}/unlock",
        json={"add_manager": True},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["is_unlocked"] is True
    assert data["is_free"] is True
    assert data["payment_required"] is False
    assert data["has_manager_addon"] is True
    assert data["apply_url"] == "https://careers.jumeirah.com/jobs/corp-dir-1"
    assert "Admin Bypass" in data["message"]

    db_session.refresh(app)
    assert app.is_unlocked is True
    assert app.has_manager_addon is True


def test_jsearch_24h_caching_avoids_duplicate_api_calls():
    """Verify duplicate search queries reuse cached results within 24 hours."""
    clear_jsearch_cache()

    mock_payload = {
        "status": "OK",
        "data": [
            {
                "job_title": "Executive Sous Chef",
                "employer_name": "One&Only Royal Mirage",
                "job_apply_link": "https://careers.oneandonly.com/job/101",
                "job_description": "Luxury beach resort culinary leadership.",
                "job_publisher": "LinkedIn",
                "job_posted_at_datetime_utc": "2026-11-28T04:00:00.000Z",
                "job_city": "Dubai",
                "job_country": "AE",
            }
        ],
    }

    with patch("httpx.Client.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_payload
        mock_get.return_value = mock_resp

        # 1st Call: Calls API and populates cache
        res1 = search_jobs("Sous Chef", "ae", mask_links=False)
        assert len(res1) == 1
        assert res1[0]["company_name"] == "One&Only Royal Mirage"
        assert mock_get.call_count == 1

        # 2nd Call: Should hit cache with identical normalized query and country
        res2 = search_jobs("  sous chef  ", "AE", mask_links=True)
        assert len(res2) == 1
        assert res2[0]["company_name"] == "One&Only Royal Mirage"
        # Since mask_links=True, apply_url should be None
        assert res2[0]["apply_url"] is None
        # API should NOT have been called a second time
        assert mock_get.call_count == 1


def test_gateway_fee_passthrough_on_paid_checkouts(db_session, test_user):
    """Paid checkouts add 1.50 AED gateway processing fee line item for regular users."""
    test_user.role = "user"
    test_user.free_unlocks_used = 1
    db_session.commit()

    gateway = PaymentGateway(db_session)

    captured_line_items = []

    def mock_stripe_create(**kwargs):
        captured_line_items.extend(kwargs.get("line_items", []))
        mock_session = MagicMock()
        mock_session.id = "cs_test_passthrough_123"
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_passthrough_123"
        return mock_session

    with patch("stripe.checkout.Session.create", side_effect=mock_stripe_create):
        # 10 AED single unlock checkout
        res = gateway.create_checkout_session(
            user=test_user,
            provider=PaymentProvider.STRIPE,
            plan_type=PlanType.STARTER,
            amount=Decimal("10.00"),
            credits=10,
            currency="AED",
            purchase_tier="tier_single_unlock_10",
        )
        assert "checkout_url" in res

        # Verify line items contain base price (10 AED) and gateway fee (1.50 AED)
        assert len(captured_line_items) == 2
        base_item = captured_line_items[0]
        fee_item = captured_line_items[1]

        assert base_item["price_data"]["unit_amount"] == 1000  # 10.00 AED
        assert fee_item["price_data"]["unit_amount"] == 150   # 1.50 AED
        assert "Processing Fee" in fee_item["price_data"]["product_data"]["name"]


def test_discovery_generate_for_admin_and_normal_user(client, db_session):
    """
    Verifies POST /api/v1/applications/generate:
      - Admin (chefanshid@gmail.com) generates & unlocks at 0 AED even without onboarding profile
      - Normal user's 1st unlock is 0 AED free with unlocked apply_url + all 4 assets
      - Normal user's 2nd unlock with < 10 credits triggers payment_required checkout (10 AED + 1.50 fee)
    """
    from services.auth_service import create_access_token

    # 1. Admin without prior onboarding profile
    admin_user = User(
        email="chefanshid@gmail.com",
        role="admin",
        free_unlocks_used=5,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=str(admin_user.id))}"}

    res_admin = client.post(
        "/api/v1/applications/generate",
        headers=admin_headers,
        json={
            "job_title": "Demi Chef De Partie",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_description": "Luxury grill and fine dining operations in Abu Dhabi.",
            "publisher": "LinkedIn",
        },
    )
    assert res_admin.status_code == 200, res_admin.text
    d_admin = res_admin.json()
    assert d_admin["is_unlocked"] is True
    assert d_admin["is_free"] is True
    assert d_admin["payment_required"] is False
    assert d_admin["apply_url"] and d_admin["apply_url"].startswith("http")
    assert d_admin["status"] == "package_ready"
    assert len(d_admin["assets"]) == 4

    # 2. Normal user: 1st unlock is FREE (0 AED), 2nd unlock triggers payment_required
    normal_user = User(
        email="joanne.test@gmail.com",
        role="user",
        free_unlocks_used=0,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(normal_user)
    db_session.commit()
    user_headers = {"Authorization": f"Bearer {create_access_token(subject=str(normal_user.id))}"}

    res_u1 = client.post(
        "/api/v1/applications/generate",
        headers=user_headers,
        json={
            "job_title": "Barista / Hostess",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_description": "Front of house luxury guest service.",
            "publisher": "LinkedIn",
        },
    )
    assert res_u1.status_code == 200, res_u1.text
    d_u1 = res_u1.json()
    assert d_u1["is_unlocked"] is True
    assert d_u1["is_free"] is True
    assert d_u1["free_unlocks_used"] == 1
    assert d_u1["apply_url"] and d_u1["apply_url"].startswith("http")
    assert len(d_u1["assets"]) == 4

    # 2nd attempt with 0 credits should require 10 AED checkout
    res_u2 = client.post(
        "/api/v1/applications/generate",
        headers=user_headers,
        json={
            "job_title": "Hostess",
            "company_name": "Burj Al Arab",
            "job_description": "VIP guest greeting.",
            "publisher": "Bayt",
        },
    )
    assert res_u2.status_code == 200, res_u2.text
    d_u2 = res_u2.json()
    assert d_u2["payment_required"] is True
    assert d_u2["is_unlocked"] is False
    assert d_u2["checkout_url"]
