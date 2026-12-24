"""
api/v1/intake.py
----------------
Endpoints for Bot 2 (QuestionnaireBot):
  - GET  /intake/questions   -> Dynamic intake questions for frontend
  - POST /intake/submit      -> Accept answers, normalize profile via Gemini, score completion
  - GET  /intake/profile     -> Return current structured profile
"""

import logging
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.deps import get_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import Profile, User
from schemas import CVParseResponse, ParseCVResponse, ProfileIntake, ProfileResponse, QuestionItem
from services.ats_preflight import MAX_UPLOAD_BYTES, extract_and_guard_document
from services.candidate_verification import build_candidate_profile_from_structured_cv
from services.rate_limiter import enforce_rate_limit, read_upload_with_limit
from services.system_monitor import record_bot_failure
from services.cv_normalizer import (
    normalize_resume_text,
    normalize_structured_cv,
    resolve_candidate_location,
    strip_placeholders,
    strip_white_label_artifacts,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/intake", tags=["Intake (Bot 2)"])


@router.get("/questions", response_model=list[QuestionItem])
def get_intake_questions(
    target_role: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuestionItem]:
    """Returns the 5 dynamic skill & achievement intake questions."""
    bot = QuestionnaireBot(db)
    role = target_role or (getattr(current_user, "profile", None) and getattr(current_user.profile, "target_job_title", "")) or ""
    raw_questions = bot.get_intake_questions(target_role=role)
    return [QuestionItem(**q) for q in raw_questions]


@router.post("/parse-cv", response_model=CVParseResponse)
async def parse_cv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CVParseResponse:
    """
    Accepts an uploaded CV document (PDF, DOCX, or text),
    extracts candidate profile sections with AI parser fallback via QuestionnaireBot,
    and returns structured profile attributes for onboarding pre-fill.
    """
    enforce_rate_limit(
        request,
        scope="intake_parse_cv",
        limit=15,
        window_seconds=600,
        user_id=current_user.id,
    )
    filename = file.filename or "cv.pdf"
    content_bytes = await read_upload_with_limit(file, MAX_UPLOAD_BYTES)
    if len(content_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded CV file is empty. Please upload a valid document.",
        )

    bot = QuestionnaireBot(db)
    try:
        extract_and_guard_document(content_bytes, filename=filename)
        logger.info(f"Candidate {current_user.email} uploaded CV '{filename}' ({len(content_bytes)} bytes)")
        parsed_data = bot.parse_uploaded_cv(content_bytes, filename=filename)
    finally:
        del content_bytes
    normalized = normalize_structured_cv(parsed_data if isinstance(parsed_data, dict) else {})

    raw_exp = parsed_data.get("experience") if isinstance(parsed_data, dict) else None
    if isinstance(raw_exp, str) and raw_exp.strip():
        exp_str = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_exp)))
    elif isinstance(raw_exp, list) and raw_exp:
        exp_str = raw_exp
    else:
        exp_str = bot._format_experience_string(normalized.get("work_history", []))

    raw_edu = parsed_data.get("education") if isinstance(parsed_data, dict) else None
    if isinstance(raw_edu, str) and raw_edu.strip():
        edu_str = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_edu)))
    elif isinstance(raw_edu, list) and raw_edu:
        edu_str = raw_edu
    else:
        edu_str = bot._format_education_string(normalized.get("education_items", []))

    return CVParseResponse(
        first_name=normalized.get("first_name") or "Candidate",
        last_name=normalized.get("last_name") or "",
        email=normalized.get("email"),
        current_location=normalized.get("current_location"),
        city=normalized.get("city"),
        country=normalized.get("country"),
        phone=normalized.get("phone"),
        linkedin_url=normalized.get("linkedin_url"),
        nationality=normalized.get("nationality"),
        visa_status=normalized.get("visa_status"),
        target_country=normalized.get("target_country") or "AE",
        target_job_title=normalized.get("target_job_title"),
        summary=normalized.get("summary"),
        skills=list(normalized.get("skills") or []),
        personal_details=list(normalized.get("personal_details") or []),
        languages=list(normalized.get("languages") or []),
        certifications=list(normalized.get("certifications") or []),
        references=list(normalized.get("references") or []),
        work_history=list(normalized.get("work_history") or []),
        education_items=list(normalized.get("education_items") or []),
        experience_json=list(normalized.get("experience_json") or []),
        education_json=list(normalized.get("education_json") or []),
        experience=exp_str,
        education=edu_str,
    )


@router.post("/parse-cv/verified", response_model=ParseCVResponse)
async def parse_cv_verified(
    request: Request,
    file: UploadFile = File(...),
    photo_data: Optional[str] = Form(None),
    photo_mode: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ParseCVResponse:
    """
    Verify stage: parses an uploaded CV into the single verified CandidateProfile
    (SSOT) consumed by both the CV and cover-letter generators.

    Dates are normalized to 'Mon YYYY'/'Present', split tenures are merged, and
    unparseable dates or photo-binding problems are surfaced as warnings instead
    of being silently invented.
    """
    enforce_rate_limit(
        request,
        scope="intake_parse_cv",
        limit=15,
        window_seconds=600,
        user_id=current_user.id,
    )
    filename = file.filename or "cv.pdf"
    content_bytes = await read_upload_with_limit(file, MAX_UPLOAD_BYTES)
    if len(content_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded CV file is empty. Please upload a valid document.",
        )

    bot = QuestionnaireBot(db)
    try:
        extract_and_guard_document(content_bytes, filename=filename)
        logger.info(
            f"Candidate {current_user.email} requested verified CV parse for '{filename}' "
            f"({len(content_bytes)} bytes)"
        )
        parsed_data = bot.parse_uploaded_cv(content_bytes, filename=filename)
    finally:
        del content_bytes
    resolved_mode = photo_mode if photo_mode in ("original", "uploaded", "none") else None
    profile = getattr(current_user, "profile", None)

    result = build_candidate_profile_from_structured_cv(
        parsed_data if isinstance(parsed_data, dict) else {},
        profile=profile,
        user=current_user,
        uploaded_photo=photo_data,
        requested_photo_mode=resolved_mode,
        session_id=str(uuid.uuid4()),
    )
    if result.warnings:
        logger.info(f"Verified CV parse warnings for {current_user.email}: {result.warnings}")
    return result


@router.post("/submit", response_model=ProfileResponse, status_code=status.HTTP_200_OK)
def submit_intake(
    payload: ProfileIntake,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    """
    Accepts candidate intake answers, normalizes them via QuestionnaireBot,
    persists the structured JSONB profile, and calculates the completion score.
    """
    bot = QuestionnaireBot(db)

    # Convert Pydantic payload to dictionary
    answers = payload.model_dump()
    if answers.get("current_location"):
        _, _, resolved_loc = resolve_candidate_location(
            raw_location=str(answers["current_location"]),
            target_country=str(payload.target_country or "AE"),
        )
        if resolved_loc:
            answers["current_location"] = resolved_loc

    # Map raw text inputs to keys expected by QuestionnaireBot
    answers["skills"] = payload.skills_raw
    answers["experience"] = payload.experience_raw
    answers["education"] = payload.education_raw
    answers["target_job_title"] = payload.target_job_title
    answers["target_company_type"] = payload.target_company_type
    answers["target_industry"] = payload.target_industry
    answers["transferable_skills"] = payload.transferable_skills or []
    if payload.photo_mode:
        answers["photo_mode"] = payload.photo_mode
    if payload.photo_data:
        answers["photo_data"] = payload.photo_data
    if payload.verified_profile is not None:
        answers["verified_profile"] = payload.verified_profile.model_dump()
    if payload.target_countries:
        answers["target_countries"] = payload.target_countries
    elif payload.target_country is not None:
        answers["target_countries"] = [str(payload.target_country)]

    try:
        profile = bot.process_answers(current_user, answers)
        db.refresh(profile)
    except ValueError as exc:
        db.rollback()
        logger.warning(f"Validation error during profile normalization for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(f"Database error during profile save for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving your profile. Please ensure database migrations are up to date.",
        )
    except Exception as exc:
        db.rollback()
        record_bot_failure("QuestionnaireBot", exc, context=f"user_id={current_user.id}", route="/api/v1/intake/submit")
        logger.exception(f"QuestionnaireBot failed for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not normalize profile data. Please review your entries and try again.",
        )

    return profile


@router.get("/profile", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    """Returns the authenticated user's structured profile."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete the intake questionnaire first.",
        )
    return profile

