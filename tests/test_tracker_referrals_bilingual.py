"""
tests/test_tracker_referrals_bilingual.py
---------------------------------------
Comprehensive tests for the final 3 high-growth production features:
  1. Interactive Application Pipeline Status Tracker & Day-3 Follow-Up Reminder
  2. "Give 1, Get 1 Free" Viral Referral Wallet Loop (+10 vacancy credits on 1st free unlock)
  3. Bilingual Arabic + English White-Label CV & Cover Letter Generation + PDF/DOCX RTL Export
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
from uuid import UUID
import zipfile
from unittest.mock import patch

import docx

from enums import PaymentProvider, PlanType
from models import CreditLedger, JobApplication, OTPCode, PaymentTransaction, Profile, User
from services.auth_service import create_access_token, get_password_hash
from services.payment_service import PaymentGateway


def test_pipeline_status_tracker_and_day3_followup_due(client, db_session, test_user, test_profile, auth_headers):
    gen_resp = client.post(
        "/api/v1/applications/generate",
        headers=auth_headers,
        json={
            "job_title": "Senior Backend Engineer",
            "company_name": "Careem",
            "job_description": "Python FastAPI microservices in Dubai.",
            "source_url": "https://careem.com/jobs/1",
            "language": "en",
        },
    )
    assert gen_resp.status_code == 200, gen_resp.text
    app_id = gen_resp.json()["application_id"]
    assert gen_resp.json()["application_status"] == "unlocked"

    # Invalid status rejected
    bad_resp = client.patch(
        f"/api/v1/applications/{app_id}/status",
        headers=auth_headers,
        json={"application_status": "invalid_stage"},
    )
    assert bad_resp.status_code == 422

    # Mark as applied -> sets applied_at timestamp
    applied_resp = client.patch(
        f"/api/v1/applications/{app_id}/status",
        headers=auth_headers,
        json={"application_status": "applied"},
    )
    assert applied_resp.status_code == 200
    applied_data = applied_resp.json()
    assert applied_data["application_status"] == "applied"
    assert applied_data["applied_at"] is not None
    assert applied_data["followup_due"] is False

    # Backdate applied_at to 4 days ago -> followup_due becomes True
    app_row = db_session.query(JobApplication).filter(JobApplication.id == UUID(app_id)).first()
    app_row.applied_at = datetime.now(timezone.utc) - timedelta(days=4)
    db_session.commit()

    list_resp = client.get("/api/v1/applications", headers=auth_headers)
    assert list_resp.status_code == 200
    listed = next(item for item in list_resp.json() if item["id"] == app_id)
    assert listed["followup_due"] is True

    # Transition to followup_sent -> clears followup_due and advances status
    fu_resp = client.patch(
        f"/api/v1/applications/{app_id}/status",
        headers=auth_headers,
        json={"application_status": "followup_sent"},
    )
    assert fu_resp.status_code == 200
    assert fu_resp.json()["application_status"] == "followup_sent"
    assert fu_resp.json()["followup_due"] is False

    # Advance through interview & offer
    for next_stage in ("interview", "offer"):
        st_resp = client.patch(
            f"/api/v1/applications/{app_id}/status",
            headers=auth_headers,
            json={"application_status": next_stage},
        )
        assert st_resp.status_code == 200
        assert st_resp.json()["application_status"] == next_stage


def test_viral_referral_loop_credits_referrer_once_on_first_free_unlock(client, db_session):
    # Referrer creates account and fetches referral_code
    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": "referrer.ali@gmail.com", "password": "Password123!"},
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    me_a = client.get("/api/v1/auth/me", headers=headers_a).json()
    ref_code = me_a["referral_code"]
    assert ref_code and ref_code.startswith("FX")
    initial_vac_credits = me_a["vacancy_credits"]

    # Referred candidate signs up via OTP using referrer's code
    db_session.add(
        OTPCode(
            email="friend.sara@gmail.com",
            code_hash=get_password_hash("246810"),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            is_used=False,
        )
    )
    db_session.commit()

    verify_b = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": "friend.sara@gmail.com", "code": "246810", "referral_code": ref_code},
    )
    assert verify_b.status_code == 200
    headers_b = {"Authorization": f"Bearer {verify_b.json()['access_token']}"}

    # Referrer's referral_count is 1, credits not yet granted before 1st unlock
    me_a_mid = client.get("/api/v1/auth/me", headers=headers_a).json()
    assert me_a_mid["referral_count"] == 1
    assert me_a_mid["vacancy_credits"] == initial_vac_credits

    # Referred friend completes verified profile before claiming 1st FREE job -> Option A paid-only: referrer gets 0 credits yet
    user_b = db_session.query(User).filter(User.email == "friend.sara@gmail.com").first()
    assert user_b is not None
    db_session.add(
        Profile(
            user_id=user_b.id,
            first_name="Sara",
            last_name="Hassan",
            current_location="Dubai, UAE",
            target_job_title="Product Manager",
            skills=["Product Strategy", "Fintech", "Roadmapping"],
            experience=[
                {
                    "title": "Associate Product Manager",
                    "company": "PayTech UAE",
                    "duration": "2022 - Present",
                    "highlights": ["Led mobile checkout conversion"],
                }
            ],
            education=[{"degree": "B.Sc. Business Analytics", "institution": "AUD"}],
            completion_percentage=100,
        )
    )
    db_session.commit()

    unlock_b = client.post(
        "/api/v1/applications/generate",
        headers=headers_b,
        json={
            "job_title": "Product Manager",
            "company_name": "Tabby",
            "job_description": "Lead fintech checkout growth in UAE.",
            "language": "en",
        },
    )
    assert unlock_b.status_code == 200, unlock_b.text
    assert unlock_b.json()["is_free"] is True
    assert unlock_b.json()["free_unlocks_used"] == 1

    me_a_after_free = client.get("/api/v1/auth/me", headers=headers_a).json()
    assert me_a_after_free["vacancy_credits"] == initial_vac_credits

    # Friend completes first confirmed paid AED >= 10 transaction -> referrer earns +10 credits once
    user_a = db_session.query(User).filter(User.email == "referrer.ali@gmail.com").first()
    gateway = PaymentGateway(db_session)
    checkout = gateway.create_checkout_session(
        user=user_b,
        provider=PaymentProvider.STRIPE,
        plan_type=PlanType.STARTER,
        amount=Decimal("25.00"),
        credits=25,
        currency="AED",
        purchase_tier="tier_wallet_topup_25",
    )
    tx = db_session.query(PaymentTransaction).filter(PaymentTransaction.id == UUID(checkout["transaction_id"])).first()
    assert tx is not None
    assert gateway._fulfill_payment(
        tx.provider_transaction_id,
        str(user_b.id),
        {"id": tx.provider_transaction_id, "payment_status": "paid",
         "amount_total": int(tx.amount * 100), "currency": "aed",
         "metadata": {"tier": tx.purchase_tier, "transaction_id": str(tx.id), "user_id": str(tx.user_id)}},
        provider=tx.provider,
        fallback_tx_id=str(tx.id),
    ) is True

    me_a_after_paid = client.get("/api/v1/auth/me", headers=headers_a).json()
    assert me_a_after_paid["vacancy_credits"] == initial_vac_credits + 10

    # Idempotency: calling reward helpers again must NOT double-credit
    from services.credit_service import reward_referrer_on_first_paid_tx, reward_referrer_on_first_unlock
    assert reward_referrer_on_first_unlock(db_session, user_b) is False
    assert reward_referrer_on_first_paid_tx(db_session, user_b, Decimal("25.00"), tx_id=str(tx.id)) is False
    ledger_rows = (
        db_session.query(CreditLedger)
        .filter(CreditLedger.user_id == user_a.id, CreditLedger.reason == "referral_paid_reward")
        .all()
    )
    assert len(ledger_rows) == 1
    assert ledger_rows[0].amount == 10


def test_bilingual_and_arabic_white_label_pdf_and_docx_export(client, db_session, test_user, test_profile, auth_headers):
    # Attach tiny valid 1x1 PNG photo for Cover Letter letterhead check
    tiny_png_b64 = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    test_profile.photo_data = tiny_png_b64
    db_session.commit()

    # Test Arabic-only generation
    ar_resp = client.post(
        "/api/v1/applications/generate",
        headers=auth_headers,
        json={
            "job_title": "Operations Director",
            "company_name": "Emaar Hospitality",
            "job_description": "Lead UAE operations and guest experience standards.",
            "language": "ar",
        },
    )
    assert ar_resp.status_code == 200, ar_resp.text
    ar_data = ar_resp.json()
    assert ar_data["language"] == "ar"
    ar_cv = next(a for a in ar_data["assets"] if a["asset_type"] == "cv")["content_text"]
    ar_cl = next(a for a in ar_data["assets"] if a["asset_type"] == "cover_letter")["content_text"]
    assert "الملخص التنفيذي" in ar_cv
    assert "الكفاءات الأساسية" in ar_cv
    assert "مدير التوظيف" in ar_cl
    assert "flexir.ai" not in ar_cv.lower()
    assert "fexr" not in ar_cv.lower()

    # Give user credits for second bilingual generation
    test_user.vacancy_credits = 20
    db_session.commit()

    bi_resp = client.post(
        "/api/v1/applications/generate",
        headers=auth_headers,
        json={
            "job_title": "Project Manager",
            "company_name": "Aldar",
            "job_description": "Manage real estate development milestones in Abu Dhabi.",
            "language": "bilingual",
        },
    )
    assert bi_resp.status_code == 200, bi_resp.text
    bi_data = bi_resp.json()
    bi_app_id = bi_data["application_id"]
    bi_cv = next(a for a in bi_data["assets"] if a["asset_type"] == "cv")["content_text"]
    assert "Professional Summary" in bi_cv
    assert "الملخص التنفيذي" in bi_cv

    # Download Arabic/Bilingual PDF (CV text-only + Cover Letter)
    pdf_cv = client.get(f"/api/v1/applications/{bi_app_id}/download-pdf/cv", headers=auth_headers)
    assert pdf_cv.status_code == 200
    assert pdf_cv.content.startswith(b"%PDF-")

    pdf_cl = client.get(f"/api/v1/applications/{bi_app_id}/download-pdf/cover_letter", headers=auth_headers)
    assert pdf_cl.status_code == 200
    assert pdf_cl.content.startswith(b"%PDF-")

    # Download DOCX (CV + Cover Letter) and confirm RTL bidi + zero branding
    docx_cv = client.get(f"/api/v1/applications/{bi_app_id}/download-docx/cv", headers=auth_headers)
    assert docx_cv.status_code == 200
    assert docx_cv.content.startswith(b"PK")

    with zipfile.ZipFile(io.BytesIO(docx_cv.content)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        assert "w:bidi" in doc_xml
        assert "flexir.ai" not in doc_xml.lower()
        assert "fexr.io" not in doc_xml.lower()

    parsed_doc = docx.Document(io.BytesIO(docx_cv.content))
    full_docx_text = "\n".join(p.text for p in parsed_doc.paragraphs)
    assert "Professional Summary" in full_docx_text
    assert "الملخص التنفيذي" in full_docx_text
