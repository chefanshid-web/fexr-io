"""
api/v1/intake.py
----------------
Endpoints for Bot 2 (QuestionnaireBot):
  - GET  /intake/questions   -> Dynamic intake questions for frontend
  - POST /intake/submit      -> Accept answers, normalize profile via Gemini, score completion
  - GET  /intake/profile     -> Return current structured profile
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.deps import get_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import Profile, User
from schemas import CVParseResponse, ProfileIntake, ProfileResponse, QuestionItem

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
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CVParseResponse:
    """
    Accepts an uploaded CV document (PDF, DOCX, or text),
    extracts candidate profile sections with AI parser fallback via QuestionnaireBot,
    and returns structured profile attributes for onboarding pre-fill.
    """
    filename = file.filename or "cv.pdf"
    content_bytes = await file.read()
    if len(content_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded CV file is empty. Please upload a valid document.",
        )

    logger.info(f"Candidate {current_user.email} uploaded CV '{filename}' ({len(content_bytes)} bytes)")

    bot = QuestionnaireBot(db)
    parsed_data = bot.parse_uploaded_cv(content_bytes, filename=filename)
    return CVParseResponse(**parsed_data)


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

    # Map raw text inputs to keys expected by QuestionnaireBot
    answers["skills"] = payload.skills_raw
    answers["experience"] = payload.experience_raw
    answers["education"] = payload.education_raw
    answers["target_job_title"] = payload.target_job_title
    answers["target_company_type"] = payload.target_company_type
    answers["target_industry"] = payload.target_industry
    answers["transferable_skills"] = payload.transferable_skills or []
    if payload.photo_data:
        answers["photo_data"] = payload.photo_data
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

