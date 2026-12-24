import time
from decimal import Decimal
from unittest.mock import MagicMock, patch
import pytest

from bots.hunter_bot import search_jobs, clear_jsearch_cache, _JSEARCH_CACHE
from enums import ApplicationStatus, PaymentProvider, PlanType
from models import JobApplication, JobPosting, Profile, User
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
      - Admin (chefanshid@gmail.com) with verified complete Profile generates & unlocks at 0 AED
      - suggested_skills stay separate and are NOT saved into profile.skills unless passed via confirmed_skills
      - Normal user's 1st unlock is 0 AED free with unlocked apply_url + all 4 assets
      - Normal user's 2nd unlock with < 10 credits triggers payment_required checkout (10 AED + 1.50 fee)
    """
    from services.auth_service import create_access_token

    # 1. Admin with verified complete Profile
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

    admin_initial_skills = ["Culinary Operations", "Fine Dining Prep"]
    admin_profile = Profile(
        user_id=admin_user.id,
        first_name="Anshid",
        last_name="Chef",
        current_location="Abu Dhabi, UAE",
        target_job_title="Demi Chef De Partie",
        skills=list(admin_initial_skills),
        experience=[
            {
                "title": "Chef De Partie",
                "company": "Mandarin Oriental",
                "duration": "2021 - Present",
                "highlights": ["Led hot grill station for fine dining service"],
            }
        ],
        education=[{"degree": "Diploma in Culinary Arts", "institution": "ICCA Dubai"}],
        completion_percentage=100,
    )
    db_session.add(admin_profile)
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
    assert len(d_admin["suggested_skills"]) > 0

    db_session.refresh(admin_profile)
    assert admin_profile.skills == admin_initial_skills
    assert set(d_admin["suggested_skills"]).isdisjoint(set(admin_profile.skills))

    # Passing confirmed_skills explicitly persists only those confirmed skills
    confirmed_pick = d_admin["suggested_skills"][0]
    res_admin_confirmed = client.post(
        "/api/v1/applications/generate",
        headers=admin_headers,
        json={
            "job_title": "Demi Chef De Partie",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_description": "Luxury grill and fine dining operations in Abu Dhabi.",
            "publisher": "LinkedIn",
            "confirmed_skills": [confirmed_pick],
        },
    )
    assert res_admin_confirmed.status_code == 200, res_admin_confirmed.text
    db_session.refresh(admin_profile)
    assert confirmed_pick in admin_profile.skills
    for unconfirmed in d_admin["suggested_skills"][1:]:
        assert unconfirmed not in admin_profile.skills

    # 2. Normal user with verified complete Profile: 1st unlock is FREE (0 AED), 2nd unlock triggers payment_required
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

    normal_initial_skills = ["Guest Relations", "Espresso Preparation"]
    normal_profile = Profile(
        user_id=normal_user.id,
        first_name="Joanne",
        last_name="Reyes",
        current_location="Dubai, UAE",
        target_job_title="Barista / Hostess",
        skills=list(normal_initial_skills),
        experience=[
            {
                "title": "Senior Barista",
                "company": "Jumeirah Group",
                "duration": "2022 - Present",
                "highlights": ["Delivered VIP lounge hospitality"],
            }
        ],
        education=[{"degree": "B.Sc. Hospitality Management", "institution": "EAHM"}],
        completion_percentage=100,
    )
    db_session.add(normal_profile)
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
    assert len(d_u1["suggested_skills"]) > 0

    db_session.refresh(normal_profile)
    assert normal_profile.skills == normal_initial_skills
    assert set(d_u1["suggested_skills"]).isdisjoint(set(normal_profile.skills))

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


def test_discovery_generate_requires_profile_when_missing(client, db_session):
    """P0 #2: Missing Profile returns HTTP 422 profile_required (/onboarding) with suggested_skills and zero auto-created row."""
    from services.auth_service import create_access_token

    user = User(
        email="noprofile.user@gmail.com",
        role="user",
        free_unlocks_used=0,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    res = client.post(
        "/api/v1/applications/generate",
        headers=headers,
        json={
            "job_title": "Software Engineer",
            "company_name": "Careem",
            "job_description": "Build backend APIs in Dubai.",
        },
    )
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert detail["code"] == "profile_required"
    assert detail["redirect_to"] == "/onboarding"
    assert isinstance(detail["suggested_skills"], list) and len(detail["suggested_skills"]) > 0
    assert db_session.query(Profile).filter(Profile.user_id == user.id).first() is None


def test_discovery_generate_rejects_incomplete_profile_without_mutation(client, db_session):
    """P0 #2: Incomplete Profile (<30% completion or missing verified evidence) returns 422 (/profile) with zero DB mutation."""
    from services.auth_service import create_access_token

    # Case 1: completion_percentage < 30
    user_low = User(
        email="lowcompletion.user@gmail.com",
        role="user",
        free_unlocks_used=0,
        is_active=True,
    )
    db_session.add(user_low)
    db_session.commit()

    profile_low = Profile(
        user_id=user_low.id,
        first_name="Tariq",
        last_name="Mansoor",
        skills=[],
        experience=[],
        education=[],
        completion_percentage=20,
    )
    db_session.add(profile_low)
    db_session.commit()
    headers_low = {"Authorization": f"Bearer {create_access_token(subject=str(user_low.id))}"}

    res_low = client.post(
        "/api/v1/applications/generate",
        headers=headers_low,
        json={
            "job_title": "Financial Analyst",
            "company_name": "ADNOC",
            "job_description": "IFRS financial modeling.",
        },
    )
    assert res_low.status_code == 422, res_low.text
    detail_low = res_low.json()["detail"]
    assert detail_low["code"] == "profile_required"
    assert detail_low["redirect_to"] == "/profile"

    db_session.refresh(profile_low)
    assert profile_low.completion_percentage == 20
    assert profile_low.skills == []
    assert profile_low.experience == []
    assert profile_low.education == []

    # Case 2: completion_percentage >= 30 but missing verified skills/experience/education
    user_empty = User(
        email="noevidence.user@gmail.com",
        role="user",
        free_unlocks_used=0,
        is_active=True,
    )
    db_session.add(user_empty)
    db_session.commit()

    profile_empty = Profile(
        user_id=user_empty.id,
        first_name="Rania",
        last_name="Nasser",
        skills=[],
        experience=[],
        education=[],
        completion_percentage=45,
    )
    db_session.add(profile_empty)
    db_session.commit()
    headers_empty = {"Authorization": f"Bearer {create_access_token(subject=str(user_empty.id))}"}

    res_empty = client.post(
        "/api/v1/applications/generate",
        headers=headers_empty,
        json={
            "job_title": "Operations Manager",
            "company_name": "Aramex",
            "job_description": "Logistics process optimization.",
        },
    )
    assert res_empty.status_code == 422, res_empty.text
    detail_empty = res_empty.json()["detail"]
    assert detail_empty["code"] == "profile_required"
    assert detail_empty["redirect_to"] == "/profile"

    db_session.refresh(profile_empty)
    assert profile_empty.completion_percentage == 45
    assert profile_empty.skills == []
    assert profile_empty.experience == []
    assert profile_empty.education == []


def test_super_admin_without_profile_rejected_unless_candidate_override(client, db_session):
    """P0 #2: Super-Admin without Profile & without candidate_override gets 422; with candidate_override succeeds at 0 AED."""
    from services.auth_service import create_access_token

    admin_user = User(
        email="chefanshid@gmail.com",
        role="admin",
        is_superuser=True,
        free_unlocks_used=99,
        vacancy_credits=0,
        contact_credits=0,
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=str(admin_user.id))}"}

    # Without Profile and without candidate_override -> 422 profile_required (no invented qualifications)
    res_no_override = client.post(
        "/api/v1/applications/generate",
        headers=admin_headers,
        json={
            "job_title": "Sous Chef",
            "company_name": "Atlantis The Royal",
            "job_description": "Manage fine dining kitchen brigade.",
        },
    )
    assert res_no_override.status_code == 422, res_no_override.text
    detail = res_no_override.json()["detail"]
    assert detail["code"] == "profile_required"
    assert detail["redirect_to"] == "/onboarding"
    assert db_session.query(Profile).filter(Profile.user_id == admin_user.id).first() is None

    # With candidate_override (Admin Proxy Mode) -> 200 OK at 0 AED, zero DB Profile created for admin
    res_with_override = client.post(
        "/api/v1/applications/generate",
        headers=admin_headers,
        json={
            "job_title": "Sous Chef",
            "company_name": "Atlantis The Royal",
            "job_description": "Manage fine dining kitchen brigade.",
            "candidate_override": {
                "full_name": "Karim Mansour",
                "email": "karim.mansour@example.com",
                "location": "Dubai, UAE",
                "target_job_title": "Sous Chef",
                "skills": ["Fine Dining", "Menu Planning", "HACCP"],
                "experience_summary": "8 years leading luxury hotel kitchens in Dubai.",
                "raw_cv_text": "Karim Mansour - Sous Chef at Jumeirah Group (2018-2025). Led brigade of 14 chefs.",
            },
        },
    )
    assert res_with_override.status_code == 200, res_with_override.text
    data = res_with_override.json()
    assert data["is_unlocked"] is True
    assert data["is_free"] is True
    assert data["payment_required"] is False
    assert len(data["assets"]) == 4
    assert db_session.query(Profile).filter(Profile.user_id == admin_user.id).first() is None
