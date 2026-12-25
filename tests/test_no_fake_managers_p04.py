"""
tests/test_no_fake_managers_p04.py
----------------------------------
Regression tests for P0 #4:
- Eliminates fabricated hiring-manager names, emails, and /in/... profile URLs
- Separates verification tiers (source_verified, inferred_unverified, domain_mx_only, unavailable)
- Automatically and idempotently restores contact credits when no verified contact is found
"""

from unittest.mock import patch

from bots import network_bot
from bots.network_bot import NetworkBot
from enums import PlanType
from models import CreditLedger, JobApplication, JobPosting, Profile, UnlockTransaction, User
from services.auth_service import create_access_token
from services.credit_service import refund_contact_credit_idempotent


def test_network_bot_never_fabricates_contacts_or_profile_urls(db_session):
    network_bot._DOMAIN_PATTERN_CACHE.clear()
    network_bot._MX_CACHE.clear()
    bot = NetworkBot(db_session)

    # 1. No upstream source hits -> explicit unavailable state + domain_mx_only when MX active
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch.object(bot, "_search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.talabat.com"], "reason": "mx_active"}):
        res = bot.find_line_manager("Talabat", "Product Manager")

    assert res is not None
    assert res["contact_status"] == "no_verified_contact_found"
    assert res["verification_tier"] == "domain_mx_only"
    assert res["name"] is None
    assert res["manager_name"] is None
    assert res["email"] is None
    assert res["manager_email"] is None
    assert res["linkedin_url"] is None
    assert res["linkedin_profile_url"] is None
    assert res["official_careers_url"] == "https://talabat.com"
    assert res["linkedin_search_url"].startswith("https://www.linkedin.com/search/results/people/?keywords=")
    assert "not that a specific mailbox or person exists" in res["mx_status_label"].lower()
    assert res["is_synthesized"] is False

    # 2. No MX records -> verification_tier == "unavailable"
    network_bot._MX_CACHE.clear()
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch.object(bot, "_search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": False, "mx_records": [], "reason": "no_mx_records"}):
        res_unavail = bot.find_line_manager("Stealth Boutique Labs", "Product Manager")

    assert res_unavail["contact_status"] == "no_verified_contact_found"
    assert res_unavail["verification_tier"] == "unavailable"
    assert res_unavail["name"] is None
    assert res_unavail["email"] is None
    assert res_unavail["linkedin_profile_url"] is None

    # 3. Upstream person without a linkedin_url NEVER gets a synthesized linkedin.com/in/... URL
    person_no_li = {
        "name": "Lina Qureshi",
        "first_name": "Lina",
        "last_name": "Qureshi",
        "title": "Head of Product",
        "linkedin_url": "",
        "email": "",
        "organization": {"primary_domain": "talabat.com"},
    }
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=person_no_li), \
         patch("bots.network_bot.detect_email_pattern_sync", return_value={"domain": "talabat.com", "pattern": "first.last"}), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.talabat.com"]}):
        res_inferred = bot.find_line_manager("Talabat", "Product Manager")

    assert res_inferred["name"] is None
    assert res_inferred["email"] is None
    assert res_unavail["official_careers_url"] is None
    assert res_inferred["linkedin_url"] is None
    assert res_inferred["linkedin_profile_url"] is None
    assert res_inferred["verification_tier"] == "domain_mx_only"
    assert res_inferred["contact_status"] == "no_verified_contact_found"


def test_unlock_manager_auto_refunds_and_is_idempotent_on_retry(client, db_session):
    network_bot._DOMAIN_PATTERN_CACHE.clear()
    network_bot._MX_CACHE.clear()

    user = User(
        email="credit.protect@gmail.com",
        credits=0,
        vacancy_credits=0,
        contact_credits=1,
        is_active=True,
        subscription_tier=PlanType.FREE,
    )
    db_session.add(user)
    db_session.commit()

    posting = JobPosting(
        user_id=user.id,
        source="paste",
        job_title="Staff Platform Engineer",
        company_name="Careem",
        description_text="Distributed platform services in Dubai.",
        extracted_keywords=["Platform"],
    )
    db_session.add(posting)
    db_session.commit()

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        fit_score=80,
        matched_skills=["Python"],
        missing_skills=[],
        predicted_assessments=[],
    )
    db_session.add(application)
    db_session.commit()

    token = create_access_token(subject=str(user.id))
    headers = {"Authorization": f"Bearer {token}"}

    # First attempt: no real person found anywhere, MX active
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch("bots.network_bot.NetworkBot._search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"], "reason": "mx_active"}):
        res1 = client.post(f"/api/v1/applications/{application.id}/unlock-manager", headers=headers)

    assert res1.status_code == 200, res1.text
    d1 = res1.json()
    assert d1["contact_status"] == "no_verified_contact_found"
    assert d1["verification_tier"] == "domain_mx_only"
    assert d1["name"] is None
    assert d1["manager_name"] is None
    assert d1["email"] is None
    assert d1["manager_email"] is None
    assert d1["linkedin_url"] is None
    assert d1["linkedin_profile_url"] is None
    assert d1["official_careers_url"] == "https://careem.com"
    assert d1["linkedin_search_url"].startswith("https://www.linkedin.com/search/results/people/?keywords=")
    assert d1["credit_refunded"] is True
    assert "automatically restored" in d1["message"].lower()

    db_session.refresh(user)
    db_session.refresh(application)
    assert user.contact_credits == 1
    assert application.has_unlocked_manager is False

    refund_entries = (
        db_session.query(CreditLedger)
        .filter(
            CreditLedger.user_id == user.id,
            CreditLedger.reason == "manager_contact_unavailable_refund",
        )
        .all()
    )
    assert len(refund_entries) == 1
    assert refund_entries[0].amount == 1
    assert refund_entries[0].balance_after == 1

    # Direct idempotency helper check on same tx reference: must NOT double-refund
    assert d1["transaction_id"]
    second_call = refund_contact_credit_idempotent(
        db=db_session,
        user=user,
        amount=1,
        reason="manager_contact_unavailable_refund",
        reference_id=d1["transaction_id"],
        application_reference_id=str(application.id),
    )
    assert second_call is False
    db_session.refresh(user)
    assert user.contact_credits == 1

    # Retry HTTP endpoint: still unavailable -> neither double-charges nor double-refunds
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch("bots.network_bot.NetworkBot._search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"], "reason": "mx_active"}):
        res2 = client.post(f"/api/v1/applications/{application.id}/unlock-manager", headers=headers)

    assert res2.status_code == 200
    d2 = res2.json()
    assert d2["contact_status"] == "no_verified_contact_found"
    assert d2["credit_refunded"] is False
    db_session.refresh(user)
    assert user.contact_credits == 1
    assert (
        db_session.query(CreditLedger)
        .filter(CreditLedger.user_id == user.id, CreditLedger.reason == "manager_contact_unavailable_refund")
        .count()
        == 1
    )
    assert (
        db_session.query(UnlockTransaction)
        .filter(UnlockTransaction.application_id == application.id, UnlockTransaction.status == "refunded")
        .count()
        == 1
    )


def test_bundle_skips_unavailable_manager_before_spending_credit(client, db_session, test_user, auth_headers):
    test_user.contact_credits = 1
    test_user.free_unlocks_used = 0
    posting = JobPosting(user_id=test_user.id, source="paste", job_title="Engineer",
                         company_name="Careem", description_text="Platform services in Dubai.")
    db_session.add(posting)
    db_session.flush()
    app = JobApplication(user_id=test_user.id, job_posting_id=posting.id, fit_score=80)
    db_session.add(app)
    db_session.commit()
    with patch.object(NetworkBot, "find_line_manager", return_value=None), patch(
        "api.v1.applications.HeadBot.process_application_ready"
    ):
        result = client.post(f"/api/v1/applications/{app.id}/unlock", headers=auth_headers,
                             json={"add_manager": True})
    assert result.status_code == 200, result.text
    assert result.json()["has_manager_addon"] is False
    db_session.refresh(test_user)
    assert test_user.contact_credits == 1
    db_session.refresh(app)
    assert app.line_manager_info["contact_status"] == "no_verified_contact_found"


def test_find_manager_and_generate_addon_refund_when_unavailable(client, db_session):
    network_bot._DOMAIN_PATTERN_CACHE.clear()
    network_bot._MX_CACHE.clear()

    user = User(
        email="addon.refund@gmail.com",
        credits=0,
        vacancy_credits=0,
        contact_credits=2,
        free_unlocks_used=0,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    profile = Profile(
        user_id=user.id,
        first_name="Omar",
        last_name="Khalid",
        current_location="Dubai, UAE",
        target_job_title="Backend Engineer",
        skills=["Python", "FastAPI"],
        experience=[{"title": "Backend Engineer", "company": "TechCo", "details": "Built FastAPI services"}],
        education=[{"degree": "BSc CS", "institution": "KU"}],
        completion_percentage=100,
    )
    db_session.add(profile)
    db_session.commit()

    token = create_access_token(subject=str(user.id))
    headers = {"Authorization": f"Bearer {token}"}

    # Discovery generate with add_manager=True when no verified contact exists must restore contact credit
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch("bots.network_bot.NetworkBot._search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}), \
         patch("bots.prep_bot.PrepBot._call_llm", return_value=""):
        gen_resp = client.post(
            "/api/v1/applications/generate",
            headers=headers,
            json={
                "job_title": "Backend Engineer",
                "company_name": "Careem",
                "job_description": "Python and FastAPI distributed systems in Dubai.",
                "add_manager": True,
                "language": "en",
            },
        )

    assert gen_resp.status_code == 200, gen_resp.text
    gdata = gen_resp.json()
    assert gdata["has_manager_addon"] is False
    assert gdata["line_manager"]["contact_status"] == "no_verified_contact_found"
    assert gdata["line_manager"]["credit_refunded"] is True

    db_session.refresh(user)
    assert user.contact_credits == 2

    # /find-manager does NOT charge a free user when no verified contact exists
    with patch("bots.network_bot.search_linkedin_decision_makers", return_value=None), \
         patch("bots.network_bot.NetworkBot._search_apollo_people", return_value=None), \
         patch("bots.network_bot.search_public_linkedin_xray", return_value=None), \
         patch("bots.network_bot.verify_domain_mx", return_value={"mx_valid": True, "mx_records": ["mx1.careem.com"]}):
        find_resp = client.post(f"/api/v1/applications/{gdata['application_id']}/find-manager", headers=headers)

    assert find_resp.status_code == 200
    fdata = find_resp.json()
    assert fdata["contact_status"] == "no_verified_contact_found"
    assert fdata["verification_tier"] == "domain_mx_only"
    assert fdata["requires_payment"] is False
    assert fdata["price"] == 0.0
    assert fdata["name"] is None
    assert fdata["email"] is None
    assert fdata["official_careers_url"] == "https://careem.com"
    assert fdata["linkedin_search_url"].startswith("https://www.linkedin.com/search/results/people/?keywords=")
