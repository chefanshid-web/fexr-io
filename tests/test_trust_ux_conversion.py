from decimal import Decimal
import uuid

from bots.hunter_bot import enrich_expat_job_listing
from bots.network_bot import NetworkBot, format_mx_status_label
from enums import ApplicationStatus, PaymentProvider, PaymentStatus, PlanType
from models import ActivityEvent, JobApplication, JobPosting, PaymentTransaction, User
from services.auth_service import create_access_token
from services.payment_service import PRICING_TIERS, PaymentGateway


def _admin_headers(db_session):
    admin = User(
        email=f"funnel.admin.{uuid.uuid4().hex[:6]}@example.com",
        role="admin",
        is_superuser=True,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    token = create_access_token(subject=str(admin.id))
    return admin, {"Authorization": f"Bearer {token}"}


def test_visa_sprint_3_pack_grants_30_credits_and_leaves_zero_stranded_balance(
    client, test_user, auth_headers, db_session
):
    tier = PRICING_TIERS["tier_visa_sprint_3_25"]
    assert tier["amount"] == Decimal("25.00")
    assert tier["vacancy_credits"] == 30
    assert tier["contact_credits"] == 0

    test_user.free_unlocks_used = 1
    test_user.vacancy_credits = 0
    db_session.commit()

    # Checkout / top-up creation logs checkout_started
    topup_res = client.post(
        "/api/v1/payments/topup",
        json={"tier": "visa_sprint_3_25", "provider": "stripe"},
        headers=auth_headers,
    )
    assert topup_res.status_code == 200, topup_res.text
    tx_id = topup_res.json()["transaction_id"]

    checkout_events = (
        db_session.query(ActivityEvent)
        .filter(ActivityEvent.event_type == "checkout_started")
        .all()
    )
    assert len(checkout_events) >= 1

    tx = db_session.query(PaymentTransaction).filter(PaymentTransaction.id == uuid.UUID(tx_id)).one()
    assert tx.purchase_tier == "tier_visa_sprint_3_25"
    assert tx.status == PaymentStatus.PENDING

    gateway = PaymentGateway(db_session)
    assert gateway._resolve_paddle_price_id("tier_visa_sprint_3_25") == gateway._resolve_paddle_price_id("topup_25")
    assert gateway._resolve_dodo_product_id("tier_visa_sprint_3_25") == gateway._resolve_dodo_product_id("topup_25")

    ok = gateway._fulfill_payment(
        provider_tx_id=tx.provider_transaction_id,
        user_id_str=str(test_user.id),
        payload={"id": tx.provider_transaction_id, "payment_status": "paid",
         "amount_total": int(tx.amount * 100), "currency": "aed",
         "metadata": {"tier": tx.purchase_tier, "transaction_id": str(tx.id), "user_id": str(tx.user_id)}},
        provider=tx.provider,
        fallback_tx_id=str(tx.id),
    )
    assert ok is True

    db_session.refresh(test_user)
    assert test_user.vacancy_credits == 30

    paid_event = (
        db_session.query(ActivityEvent)
        .filter(ActivityEvent.event_type == "payment_succeeded")
        .one()
    )
    assert paid_event.user_id == test_user.id

    # Unlock 3 applications sequentially (10 credits each -> 0 stranded balance)
    for idx in range(3):
        job = JobPosting(
            user_id=test_user.id,
            job_title=f"Operations Lead {idx + 1}",
            company_name=f"Gulf Logistics {idx + 1}",
            description_text="UAE operations and vendor management.",
            source_url=f"https://careers.gulflogistics{idx + 1}.ae/jobs/{idx + 1}",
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

        unlock_res = client.post(
            f"/api/v1/applications/{app.id}/unlock",
            json={"add_manager": False},
            headers=auth_headers,
        )
        assert unlock_res.status_code == 200, unlock_res.text
        assert unlock_res.json()["is_unlocked"] is True

    db_session.refresh(test_user)
    assert test_user.vacancy_credits == 0


def test_honest_3_tier_eligibility_labels():
    likely = enrich_expat_job_listing(
        {
            "job_title": "Backend Engineer",
            "company_name": "Careem",
            "location": "Dubai, UAE",
            "publisher": "LinkedIn",
            "job_description": "Visa sponsorship and relocation provided for qualified candidates.",
        },
        visa_status="outside_uae",
        nationality="Indian",
    )
    assert likely["eligibility_tier"] == "likely_eligible"
    assert likely["expat_eligibility_badge"] == "Likely eligible"

    verify = enrich_expat_job_listing(
        {
            "job_title": "Operations Coordinator",
            "company_name": "Noon",
            "location": "Dubai, UAE",
            "publisher": "Direct ATS",
            "job_description": "UAE experience preferred; must hold valid UAE driving license.",
        },
        visa_status="inside_uae_visit",
        nationality="Indian",
    )
    assert verify["eligibility_tier"] == "uncertain"
    assert verify["expat_eligibility_badge"] == "Needs verification"

    restricted = enrich_expat_job_listing(
        {
            "job_title": "Emiratisation Finance Officer",
            "company_name": "ADNOC Group",
            "location": "Abu Dhabi, UAE",
            "publisher": "Direct ATS",
            "job_description": "Open to UAE Nationals only under Nafis program.",
        },
        visa_status="inside_uae_visit",
        nationality="Indian",
    )
    assert restricted["eligibility_tier"] == "restricted"
    assert restricted["expat_eligibility_badge"] == "Restricted"


def test_mx_status_label_is_honest_and_never_overclaims(db_session, monkeypatch):
    from bots import network_bot

    network_bot._DOMAIN_PATTERN_CACHE.clear()
    network_bot._MX_CACHE.clear()

    mx_label_true = format_mx_status_label(True).lower()
    assert "domain mail routing only" in mx_label_true
    assert "not that a specific mailbox or person exists" in mx_label_true
    assert "no verified contact" in format_mx_status_label(False).lower()

    monkeypatch.setattr(
        network_bot,
        "verify_domain_mx",
        lambda domain, **kwargs: {"mx_valid": True, "mx_records": ["aspmx.l.google.com"], "reason": "mx_active"},
    )
    monkeypatch.setattr(
        network_bot,
        "detect_email_pattern_sync",
        lambda domain, **kwargs: {"domain": domain, "pattern": "f.last", "emails_found": [], "pages_scanned": 1},
    )
    monkeypatch.setattr(network_bot, "search_public_linkedin_xray", lambda company, titles: None)

    bot = NetworkBot(db_session)
    # Without a source-verified person, return domain_mx_only unavailable state (never fake a name/email)
    result_unavail = bot.find_line_manager("Careem", "Senior Engineer")
    assert result_unavail["mx_valid"] is True
    assert result_unavail["contact_status"] == "no_verified_contact_found"
    assert result_unavail["verification_tier"] == "domain_mx_only"
    assert result_unavail["name"] is None
    assert result_unavail["email"] is None

    # With a real person returned by public X-Ray, email pattern is marked strictly inferred_unverified
    monkeypatch.setattr(
        network_bot,
        "search_public_linkedin_xray",
        lambda company, titles: {
            "name": "Maya Mansoori",
            "first_name": "Maya",
            "last_name": "Mansoori",
            "title": "Engineering Manager",
            "linkedin_url": "https://www.linkedin.com/in/maya-mansoori",
            "email": "",
            "organization": {"primary_domain": "careem.com"},
        },
    )
    result = bot.find_line_manager("Careem", "Senior Engineer")
    assert result["mx_valid"] is True
    assert result["verification_tier"] == "inferred_unverified"
    assert result["verification_status"] == "inferred_unverified"
    assert "unverified" in result["mx_status_label"].lower()


def test_funnel_analytics_validation_and_admin_summary(
    client, db_session, test_user, auth_headers
):
    # Reject invalid event_type and PII/query paths
    bad_event = client.post(
        "/api/v1/analytics/event",
        json={"event_type": "arbitrary_custom_event", "page_path": "/match"},
    )
    assert bad_event.status_code == 422

    bad_path = client.post(
        "/api/v1/analytics/event",
        json={"event_type": "match_completed", "page_path": "/match?cv=secret"},
    )
    assert bad_path.status_code == 422

    # Record clean funnel milestones
    for etype, path in [
        ("match_completed", "/match"),
        ("match_completed", "/match"),
        ("signup_completed", "/login"),
        ("first_pack_generated", "/dashboard"),
        ("checkout_started", "/dashboard"),
        ("payment_succeeded", "/dashboard"),
        ("pack_downloaded", "/applications/demo"),
    ]:
        resp = client.post(
            "/api/v1/analytics/event",
            json={"event_type": etype, "page_path": path, "country": "ae"},
        )
        assert resp.status_code == 202, resp.text

    # Non-admin blocked
    forbidden = client.get("/api/v1/admin/funnel-summary", headers=auth_headers)
    assert forbidden.status_code == 403

    _, admin_headers = _admin_headers(db_session)
    summary_res = client.get("/api/v1/admin/funnel-summary?window_days=30", headers=admin_headers)
    assert summary_res.status_code == 200, summary_res.text
    summary = summary_res.json()
    assert summary["window_days"] == 30
    assert summary["match_completed"] == 2
    assert summary["signup_completed"] == 1
    assert summary["first_pack_generated"] == 1
    assert summary["checkout_started"] == 1
    assert summary["payment_succeeded"] == 1
    assert summary["pack_downloaded"] == 1
    assert summary["match_to_signup_pct"] == 50.0
    assert summary["signup_to_first_pack_pct"] == 100.0
    assert summary["checkout_to_payment_pct"] == 100.0
