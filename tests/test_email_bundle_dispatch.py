import uuid
import pytest
from unittest.mock import patch, MagicMock
from enums import ApplicationStatus
from models import JobApplication, JobPosting, PreparedAsset, Profile, User
from services.email_service import send_package_email
from bots.head_bot import HeadBot

def test_send_package_email_includes_pdf_and_docx(db_session, test_user):
    job = JobPosting(
        user_id=test_user.id,
        job_title="Executive Chef",
        company_name="Bulgari Resort Dubai",
        description_text="Luxury kitchen director.",
        source_url="https://bulgarihotels.com/careers/101",
    )
    db_session.add(job)
    db_session.commit()

    app = JobApplication(
        user_id=test_user.id,
        job_posting_id=job.id,
        status=ApplicationStatus.PACKAGE_READY,
        is_unlocked=True,
    )
    db_session.add(app)
    db_session.commit()

    cv_asset = PreparedAsset(
        application_id=app.id,
        asset_type="cv",
        content_text="# Executive Chef CV\nOver 10 years experience in Michelin-grade luxury kitchens.",
        ats_score=95,
        is_current=True,
    )
    cl_asset = PreparedAsset(
        application_id=app.id,
        asset_type="cover_letter",
        content_text="Dear General Manager, I am writing to express my interest in leading your culinary team.",
        is_current=True,
    )
    prep_asset = PreparedAsset(
        application_id=app.id,
        asset_type="prep_pack",
        content_text="# Interview Prep Pack\nQ1: How do you manage food cost?\nA1: Through strict inventory control.",
        is_current=True,
    )
    db_session.add_all([cv_asset, cl_asset, prep_asset])
    db_session.commit()

    captured_params = {}

    def mock_send(params):
        captured_params.update(params)
        return {"id": "msg_test123"}

    with patch("services.email_service.is_resend_configured", return_value=True):
        with patch("services.email_service.resend.Emails.send", side_effect=mock_send):
            success = send_package_email(
                email=test_user.email,
                application_id=str(app.id),
                assets=[cv_asset, cl_asset, prep_asset],
                job_info={
                    "job_title": job.job_title,
                    "company_name": job.company_name,
                    "source_url": job.source_url,
                },
                photo_data=test_user.profile.photo_data if test_user.profile else None,
                candidate_name="Muhammed Ansheed KP",
            )
            assert success is True
            assert "attachments" in captured_params
            filenames = [att["filename"] for att in captured_params["attachments"]]
            # Must include both PDF and DOCX formats for CV and Cover Letter
            assert any(f.endswith(".pdf") and "CV" in f for f in filenames)
            assert any(f.endswith(".docx") and "CV" in f for f in filenames)
            assert any(f.endswith(".pdf") and "Cover_Letter" in f for f in filenames)
            assert any(f.endswith(".docx") and "Cover_Letter" in f for f in filenames)
            assert any(f.endswith(".pdf") and "Prep_Pack" in f for f in filenames)
