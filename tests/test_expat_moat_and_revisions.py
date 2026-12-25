"""
tests/test_expat_moat_and_revisions.py
--------------------------------------
Integration and unit tests verifying:
  1. Country & Visa-Status Intake persistence + heuristic CV extraction
  2. Expat-Filtered Job List Moat (Emiratisation / Saudization filtering, Verified Live labels,
     expat eligibility badges, visa feasibility notes, driving/commission warnings, match rationale)
  3. CompanyBriefCache 14-day cache reuse & expiration + Fact-Lock Truth-Lock Diff + UAE Visa Q&A
  4. 30-Day Free Revision endpoint (1st revision within 30d free, 2nd/expired requires 10 credits or 402)
  5. Option A Paid-Only Referral Reward enforcement
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

from bots.hunter_bot import (
    enrich_expat_job_listing,
    is_gcc_national,
    is_nationalization_restricted,
    search_jobs_for_user,
)
from bots.matcher_bot import compute_truth_lock_diff
from bots.prep_bot import PrepBot
from bots.questionnaire_bot import QuestionnaireBot
from enums import ApplicationStatus, PaymentProvider, PlanType
from models import CompanyBriefCache, CreditLedger, JobApplication, JobPosting, PaymentTransaction, Profile, User
from services.auth_service import get_password_hash
from services.credit_service import reward_referrer_on_first_paid_tx, reward_referrer_on_first_unlock
from services.payment_service import PaymentGateway


def test_country_and_visa_status_intake_and_cv_extraction(client, db_session, test_user, auth_headers):
    bot = QuestionnaireBot(db_session)
    sample_cv = (
        "Tariq Al-Sayed\n"
        "Dubai, United Arab Emirates\n"
        "Nationality: Indian\n"
        "Visa Status: Visit Visa (Immediate Joiner)\n"
        "Email: tariq@example.com\n"
        "Skills: Python, FastAPI, SQL, Kubernetes\n"
        "Experience: Senior Backend Engineer at Careem (2021-2025).\n"
        "Education: B.Tech Computer Science\n"
    ).encode("utf-8")

    parse_resp = client.post(
        "/api/v1/intake/parse-cv",
        headers=auth_headers,
        files={"file": ("tariq_cv.txt", sample_cv, "text/plain")},
    )
    assert parse_resp.status_code == 200, parse_resp.text
    parsed = parse_resp.json()
    assert parsed["nationality"] == "Indian"
    assert parsed["visa_status"] == "inside_uae_visit"
    assert parsed["target_country"] == "AE"

    intake_resp = client.post(
        "/api/v1/intake/submit",
        headers=auth_headers,
        json={
            "first_name": "Tariq",
            "last_name": "Al-Sayed",
            "current_location": "Riyadh, Saudi Arabia",
            "target_countries": ["saudi_arabia", "uae"],
            "target_country": "SA",
            "nationality": "Indian",
            "visa_status": "outside_gcc_needs_sponsorship",
            "target_job_title": "Senior Backend Engineer",
            "skills_raw": "Python, FastAPI, PostgreSQL",
            "experience_raw": "5 years building distributed APIs",
            "education_raw": "BSc Computer Science",
        },
    )
    assert intake_resp.status_code == 200, intake_resp.text
    prof = client.get("/api/v1/intake/profile", headers=auth_headers).json()
    assert prof["target_country"] == "SA"
    assert prof["nationality"] == "Indian"
    assert prof["visa_status"] == "outside_gcc_needs_sponsorship"


def test_expat_filtering_and_enrichment_badges(client, db_session, test_user, test_profile, auth_headers):
    test_profile.nationality = "Indian"
    test_profile.visa_status = "inside_uae_visit"
    test_profile.target_country = "AE"
    db_session.commit()

    assert is_gcc_national("Indian") is False
    assert is_gcc_national("Emirati") is True
    assert is_nationalization_restricted("Emiratisation HR Coordinator - UAE Nationals Only", "Nafis program role") is True
    assert is_nationalization_restricted("Senior Python Engineer", "Build APIs in Dubai") is False

    sample_raw_jobs = [
        {
            "job_title": "Emiratisation Finance Officer (UAE Nationals Only)",
            "company_name": "ADNOC",
            "job_description": "Nafis program strictly for Emirati nationals.",
            "publisher": "LinkedIn",
            "location": "Abu Dhabi, UAE",
            "job_url": "https://www.linkedin.com/jobs/view/111",
        },
        {
            "job_title": "Senior Backend Engineer",
            "company_name": "Noon",
            "job_description": "Python, FastAPI, commission bonus optional, UAE driving license required for site visits.",
            "publisher": "LinkedIn",
            "location": "Dubai, UAE",
            "job_url": "https://www.linkedin.com/jobs/view/222",
            "verified_live_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        },
        {
            "job_title": "Enterprise Account Executive",
            "company_name": "Majid Al Futtaim",
            "job_description": "100% commission only B2B sales role across Dubai.",
            "publisher": "Bayt",
            "location": "Dubai, UAE",
            "job_url": "https://www.bayt.com/en/uae/jobs/333",
            "verified_live_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        },
    ]

    # Expats should NOT see Emiratisation-only postings or placeholder companies
    sample_raw_jobs_with_placeholders = sample_raw_jobs + [
        {
            "job_title": "Placeholder Resort Role",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_description": "Placeholder.",
            "publisher": "LinkedIn",
            "location": "Abu Dhabi, UAE",
            "job_url": "https://www.linkedin.com/jobs/view/999001",
            "apply_url": "https://www.linkedin.com/jobs/view/999001",
        },
        {
            "job_title": "Unknown Employer Role",
            "company_name": "Unknown Company",
            "job_description": "Missing company.",
            "publisher": "Indeed",
            "location": "Dubai, UAE",
            "job_url": "https://ae.indeed.com/viewjob?jk=abc12345",
            "apply_url": "https://ae.indeed.com/viewjob?jk=abc12345",
        },
    ]
    for item in sample_raw_jobs_with_placeholders:
        item.setdefault("apply_url", item.get("job_url"))

    expat_jobs = search_jobs_for_user(
        target_job_title="Engineer",
        country="ae",
        skills=["Python", "FastAPI"],
        nationality="Indian",
        visa_status="inside_uae_visit",
        mask_links=False,
        search_fn=lambda **kwargs: sample_raw_jobs_with_placeholders,
    )
    titles = [j["job_title"] for j in expat_jobs]
    companies = {j["company_name"] for j in expat_jobs}
    assert "Emiratisation Finance Officer (UAE Nationals Only)" not in titles
    assert "Emirates Palace Mandarin Oriental" not in companies
    assert "Unknown Company" not in companies
    assert "Senior Backend Engineer" in titles
    for j in expat_jobs:
        assert j["company_name"] and j["company_name"].strip()
        assert j["external_job_id"]
        assert j["source_board"]
        assert str(j.get("apply_url") or "").startswith("https://")

    backend_card = next(j for j in expat_jobs if j["company_name"] == "Noon")
    assert backend_card["external_job_id"] == "LI-222"
    assert backend_card["source_board"] == "LinkedIn"
    assert backend_card["vacancy_status"] == "Unverified"
    assert "UAE Driving License Required" in backend_card["warning_flags"]
    assert backend_card["expat_eligibility_badge"] in {
        "Likely eligible",
        "Needs verification",
    }
    assert backend_card["eligibility_tier"] in {"likely_eligible", "uncertain"}
    assert backend_card["visa_feasibility_note"]
    assert backend_card["match_rationale"]

    sales_card = next(j for j in expat_jobs if j["company_name"] == "Majid Al Futtaim")
    assert "Commission-Only Role" in sales_card["warning_flags"]

    # GCC Nationals still see Emiratisation roles
    emirati_jobs = search_jobs_for_user(
        target_job_title="Finance Officer",
        country="ae",
        nationality="Emirati",
        search_fn=lambda **kwargs: sample_raw_jobs,
    )
    assert any("Emiratisation" in j["job_title"] for j in emirati_jobs)


def test_company_brief_14_day_cache_and_truth_lock_diff(db_session, test_user, test_profile):
    prep = PrepBot(db_session)
    job = JobPosting(
        user_id=test_user.id,
        job_title="Senior Cloud Architect",
        company_name="Careem",
        location="Dubai, UAE",
        description_text="Requires AWS, Terraform, Kubernetes, and stakeholder communication.",
        source_url="https://www.linkedin.com/jobs/view/999",
    )
    db_session.add(job)
    db_session.flush()

    app1 = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
        fit_score=90,
        matched_skills=["AWS", "Kubernetes"],
        missing_skills=["Terraform"],
    )
    db_session.add(app1)
    db_session.commit()

    # First run populates 14-day CompanyBriefCache (cache miss -> cached False)
    prep.generate_package(test_user, test_profile, app1, language="en")
    assert prep.last_brief_cached is False
    cache_row = (
        db_session.query(CompanyBriefCache)
        .filter(CompanyBriefCache.normalized_company == "careem")
        .first()
    )
    assert cache_row is not None

    # Verify UAE Visa & Notice-Period prep question exists in Prep Pack
    prep_asset = next(a for a in app1.assets if a.asset_type == "prep_pack" and a.is_current)
    assert "visa" in (prep_asset.content_text or "").lower()
    assert "notice period" in (prep_asset.content_text or "").lower()

    # Second application for Careem hits cache without regenerating brief
    app2 = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.MATCHED,
        fit_score=91,
        matched_skills=["AWS"],
        missing_skills=["Terraform"],
    )
    db_session.add(app2)
    db_session.commit()

    prep.generate_package(test_user, test_profile, app2, language="en")
    assert prep.last_brief_cached is True

    # Truth-Lock Diff returns added_keywords and diff_highlights grounded in profile
    diff = compute_truth_lock_diff(
        profile=test_profile,
        job_title="Senior Cloud Architect",
        jd_text="Requires Python, FastAPI, Kubernetes, AWS, Terraform.",
        matched_skills=["Python", "FastAPI"],
        missing_skills=["Terraform"],
        tailored_cv_text="Python FastAPI cloud engineer delivering scalable APIs.",
    )
    assert isinstance(diff["added_keywords"], list)
    assert len(diff["diff_highlights"]) >= 1
    assert any("fact-locked" in item.lower() or "tailored" in item.lower() for item in diff["diff_highlights"])


def test_thirty_day_one_free_revision_policy(client, db_session, test_user, test_profile, auth_headers):
    # Ensure user starts with 0 vacancy credits (only 1st free unlock allowed)
    test_user.vacancy_credits = 0
    test_user.free_unlocks_used = 0
    db_session.commit()

    gen_resp = client.post(
        "/api/v1/applications/generate",
        headers=auth_headers,
        json={
            "job_title": "Lead Data Engineer",
            "company_name": "Talabat",
            "job_description": "Build real-time analytics pipelines in Dubai.",
            "language": "en",
        },
    )
    assert gen_resp.status_code == 200, gen_resp.text
    gen_data = gen_resp.json()
    app_id = gen_data["application_id"]
    assert gen_data["revisions_remaining"] == 1
    assert gen_data["revision_count"] == 0

    # Update user profile skills and invoke 1st free revision within 30 days
    test_profile.skills = list(test_profile.skills or []) + ["Apache Kafka"]
    db_session.commit()

    rev1 = client.post(
        f"/api/v1/applications/{app_id}/revise",
        headers=auth_headers,
        json={"language": "en"},
    )
    assert rev1.status_code == 200, rev1.text
    rev1_data = rev1.json()
    assert rev1_data["revision_count"] == 1
    assert rev1_data["revisions_remaining"] == 0
    assert rev1_data["is_free"] is True

    # 2nd revision with 0 wallet credits MUST return HTTP 402 Payment Required
    rev2_fail = client.post(
        f"/api/v1/applications/{app_id}/revise",
        headers=auth_headers,
        json={"language": "en"},
    )
    assert rev2_fail.status_code == 402

    # Expired (>30 days) unlocked application with 0 revisions used also returns HTTP 402 if 0 credits
    app_row = db_session.query(JobApplication).filter(JobApplication.id == uuid.UUID(app_id)).first()
    app_row.revision_count = 0
    app_row.unlocked_at = datetime.now(timezone.utc) - timedelta(days=35)
    db_session.commit()

    rev_expired = client.post(
        f"/api/v1/applications/{app_id}/revise",
        headers=auth_headers,
        json={"language": "en"},
    )
    assert rev_expired.status_code == 402

    # Topping up 10+ credits allows paid revision
    test_user.vacancy_credits = 10
    db_session.commit()
    rev_paid = client.post(
        f"/api/v1/applications/{app_id}/revise",
        headers=auth_headers,
        json={"language": "en"},
    )
    assert rev_paid.status_code == 200, rev_paid.text
    assert rev_paid.json()["wallet_balance"] == 0


def test_option_a_paid_only_referral_reward_unit(db_session):
    referrer = User(
        email="optiona.ref@gmail.com",
        hashed_password=get_password_hash("StrongPass123!"),
        vacancy_credits=10,
        referral_code="FXOPTA01",
    )
    db_session.add(referrer)
    db_session.flush()

    friend = User(
        email="optiona.friend@gmail.com",
        hashed_password=get_password_hash("StrongPass123!"),
        vacancy_credits=0,
        referred_by_user_id=referrer.id,
        referral_code="FXOPTA02",
    )
    db_session.add(friend)
    db_session.commit()

    # Legacy free-unlock hook MUST NOT credit referrer
    assert reward_referrer_on_first_unlock(db_session, friend) is False
    db_session.refresh(referrer)
    assert referrer.vacancy_credits == 10

    # Payment < 10 AED does not trigger Option A reward
    assert reward_referrer_on_first_paid_tx(db_session, friend, Decimal("5.00"), tx_id="tx-small") is False
    db_session.refresh(referrer)
    assert referrer.vacancy_credits == 10

    # Confirmed PaymentGateway transaction >= 10 AED credits +10 once
    gateway = PaymentGateway(db_session)
    checkout = gateway.create_checkout_session(
        user=friend,
        provider=PaymentProvider.STRIPE,
        plan_type=PlanType.STARTER,
        amount=Decimal("10.00"),
        credits=10,
        currency="AED",
        purchase_tier="tier_single_unlock_10",
    )
    tx = db_session.query(PaymentTransaction).filter(PaymentTransaction.id == uuid.UUID(checkout["transaction_id"])).first()
    assert tx is not None
    assert gateway._fulfill_payment(
        tx.provider_transaction_id,
        str(friend.id),
        {"id": tx.provider_transaction_id, "payment_status": "paid",
         "amount_total": int(tx.amount * 100), "currency": "aed",
         "metadata": {"tier": tx.purchase_tier, "transaction_id": str(tx.id), "user_id": str(tx.user_id)}},
        provider=tx.provider,
        fallback_tx_id=str(tx.id),
    ) is True
    db_session.refresh(referrer)
    assert referrer.vacancy_credits == 20
