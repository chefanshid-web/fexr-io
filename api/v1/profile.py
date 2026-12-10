"""
api/v1/profile.py
-----------------
Lifelong Career Profile endpoints:
  - GET  /profile/me           -> Current user's full lifelong profile
  - PATCH /profile/me          -> Update profile fields (photo, headline, visa, availability, work_history, etc.)
  - POST /profile/merge-cv     -> Merge newly parsed CV data into existing profile
  - GET  /profile/public/{slug} -> White-label Executive Candidate Card (public)
  - POST /profile/public       -> Toggle public card visibility
"""

import logging
import uuid as uuid_lib
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from api.deps import get_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import Profile, User
from schemas import (
    MergeCVResponse,
    ProfileResponse,
    ProfileUpdate,
    PublicProfileCardResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["Lifelong Career Profile"])


def _generate_public_slug() -> str:
    return f"fx-{uuid_lib.uuid4().hex[:10]}"


def _normalize_visa_status(raw: str) -> str:
    val = str(raw or "").strip().lower()
    if any(k in val for k in ("visit", "tourist", "inside_uae_visit", "on visit", "grace period")):
        return "inside_uae_visit"
    if any(k in val for k in ("outside", "needs_sponsorship", "need sponsorship", "relocat", "overseas", "offshore")):
        return "outside_gcc_needs_sponsorship"
    if any(k in val for k in ("transferable", "residence", "employment visa", "golden visa", "iqama", "noc", "sponsored")):
        return "transferable_residence"
    return str(raw).strip() if raw and str(raw).strip() else "transferable_residence"
import re


def _extract_structured_work_history(experience: list[dict], experience_json: list[dict]) -> list[dict]:
    work_history = []
    for idx, exp in enumerate(experience_json or []):
        if not isinstance(exp, dict):
            continue
        title = str(exp.get("title") or exp.get("role") or "").strip()
        company = str(exp.get("company") or "").strip()
        if not title or not company:
            continue
        duration = str(exp.get("duration") or "").strip()
        details = str(exp.get("details") or exp.get("description") or "").strip()
        
        start_date = ""
        end_date = None
        is_current = False
        
        if duration:
            dur_lower = duration.lower()
            if "present" in dur_lower or "current" in dur_lower:
                is_current = True
            years = re.findall(r'(20\d{2})', duration)
            if len(years) >= 1:
                start_date = f"{years[0]}-01"
            if len(years) >= 2 and not is_current:
                end_date = f"{years[1]}-12"
        
        highlights = []
        if details:
            for line in details.split("\n"):
                line = line.strip(" -•").strip()
                if line:
                    highlights.append(line)
        
        work_history.append({
            "id": str(uuid_lib.uuid4()),
            "job_title": title,
            "company": company,
            "city": str(exp.get("location") or exp.get("city") or "").strip() or None,
            "start_date": start_date,
            "end_date": end_date,
            "is_current": is_current,
            "highlights": highlights[:5],
        })
    
    if not work_history and experience:
        for idx, exp in enumerate(experience):
            if isinstance(exp, dict):
                details = str(exp.get("details") or "").strip()
            else:
                details = str(exp).strip()
            if not details:
                continue
            
            work_history.append({
                "id": str(uuid_lib.uuid4()),
                "job_title": f"Role {idx + 1}",
                "company": "Previous Employer",
                "city": None,
                "start_date": "",
                "end_date": None,
                "is_current": idx == 0,
                "highlights": [details] if details else [],
            })
    
    return work_history

def _extract_structured_education(education: list[dict], education_json: list[dict]) -> list[dict]:
    education_history = []
    for idx, edu in enumerate(education_json or []):
        if not isinstance(edu, dict):
            continue
        degree = str(edu.get("degree") or "").strip()
        institution = str(edu.get("institution") or "").strip()
        if not degree and not institution:
            continue
        
        year = str(edu.get("year") or "").strip()
        field_of_study = str(edu.get("field_of_study") or "").strip()
        
        education_history.append({
            "id": str(uuid_lib.uuid4()),
            "degree": degree,
            "institution": institution,
            "year": year,
            "field_of_study": field_of_study or None,
        })
    
    if not education_history and education:
        for idx, edu in enumerate(education):
            if isinstance(edu, dict):
                details = str(edu.get("details") or "").strip()
            else:
                details = str(edu).strip()
            if not details:
                continue
            
            education_history.append({
                "id": str(uuid_lib.uuid4()),
                "degree": f"Degree {idx + 1}",
                "institution": "Institution",
                "year": "",
                "field_of_study": details,
            })
    
    return education_history

@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    
    if not profile.work_history and (profile.experience or profile.raw_intake_answers.get("experience_json")):
        exp_json = profile.raw_intake_answers.get("experience_json", [])
        profile.work_history = _extract_structured_work_history(profile.experience, exp_json)
    
    if not profile.education_history and (profile.education or profile.raw_intake_answers.get("education_json")):
        edu_json = profile.raw_intake_answers.get("education_json", [])
        profile.education_history = _extract_structured_education(profile.education, edu_json)
    
    if not profile.headline and profile.target_job_title:
        top_skills = ", ".join(profile.skills[:3]) if profile.skills else ""
        profile.headline = f"{profile.target_job_title}" + (f" | {top_skills}" if top_skills else "")
    
    db.commit()
    db.refresh(profile)
    return profile

@router.patch("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    
    update_data = payload.model_dump(exclude_unset=True)
    
    if "photo_data" in update_data and update_data["photo_data"]:
        profile.photo_data = update_data["photo_data"]
    
    if "headline" in update_data:
        profile.headline = update_data["headline"]
    
    if "current_location" in update_data:
        profile.current_location = update_data["current_location"]
    
    if "visa_status" in update_data and update_data["visa_status"]:
        profile.visa_status = _normalize_visa_status(update_data["visa_status"])
    
    if "availability" in update_data:
        profile.availability = update_data["availability"]
    
    if "linkedin_url" in update_data:
        raw_li = update_data["linkedin_url"]
        if isinstance(raw_li, str):
            raw_li = raw_li.strip()
            if not raw_li:
                raw_li = None
            elif not raw_li.startswith(("http://", "https://")):
                raw_li = f"https://{raw_li.lstrip('/')}"
        profile.linkedin_url = raw_li
    
    if "target_job_title" in update_data:
        profile.target_job_title = update_data["target_job_title"]
    
    if "skills" in update_data and update_data["skills"] is not None:
        profile.skills = update_data["skills"]
    
    if "education" in update_data and update_data["education"] is not None:
        profile.education = update_data["education"]
    
    if "education_history" in update_data and update_data["education_history"] is not None:
        profile.education_history = update_data["education_history"]
    
    if "work_history" in update_data and update_data["work_history"] is not None:
        for entry in update_data["work_history"]:
            if not entry.get("id"):
                entry["id"] = str(uuid_lib.uuid4())
        profile.work_history = update_data["work_history"]
    
    legacy_fields = [
        "phone", "nationality", "target_country", "target_countries",
        "notice_period_days", "target_company_type", "target_industry",
        "transferable_skills", "is_fresher", "portfolio_url"
    ]
    for field in legacy_fields:
        if field in update_data:
            setattr(profile, field, update_data[field])
    
    score = 0
    if profile.first_name and profile.last_name:
        score += 20
    if profile.skills:
        score += 20
    if profile.education_history or profile.education:
        score += 15
    if profile.work_history or profile.experience:
        score += 20
    if profile.target_job_title:
        score += 10
    if profile.headline:
        score += 5
    if profile.visa_status:
        score += 5
    if profile.availability:
        score += 5
    
    profile.completion_percentage = min(score, 100)
    
    db.commit()
    db.refresh(profile)
    return profile

@router.post("/merge-cv", response_model=MergeCVResponse)
async def merge_cv_updates(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MergeCVResponse:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    
    filename = file.filename or "cv.pdf"
    content_bytes = await file.read()
    if len(content_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded CV file is empty.",
        )
    
    logger.info(f"User {current_user.email} uploading CV for merge: '{filename}' ({len(content_bytes)} bytes)")
    
    bot = QuestionnaireBot(db)
    parsed_data = bot.parse_uploaded_cv(content_bytes, filename=filename)
    
    new_experience_json = parsed_data.get("experience_json", [])
    new_education_json = parsed_data.get("education_json", [])
    new_skills = parsed_data.get("skills", [])
    
    existing_work = profile.work_history or []
    existing_companies = {(w.get("company", "").lower(), w.get("job_title", "").lower()) for w in existing_work}
    
    new_work_entries = _extract_structured_work_history([], new_experience_json)
    merged_roles = 0
    for new_entry in new_work_entries:
        key = (new_entry["company"].lower(), new_entry["job_title"].lower())
        if key not in existing_companies:
            existing_work.append(new_entry)
            existing_companies.add(key)
            merged_roles += 1
    
    profile.work_history = existing_work
    
    existing_skills = set(s.lower() for s in profile.skills)
    merged_skills = 0
    for skill in new_skills:
        if skill.lower() not in existing_skills:
            profile.skills.append(skill)
            existing_skills.add(skill.lower())
            merged_skills += 1
    
    existing_edu = profile.education_history or []
    existing_degrees = {(e.get("degree", "").lower(), e.get("institution", "").lower()) for e in existing_edu}
    
    new_edu_entries = _extract_structured_education([], new_education_json)
    merged_education = 0
    for new_entry in new_edu_entries:
        key = (new_entry["degree"].lower(), new_entry["institution"].lower())
        if key not in existing_degrees:
            existing_edu.append(new_entry)
            existing_degrees.add(key)
            merged_education += 1
    
    profile.education_history = existing_edu
    
    if parsed_data.get("target_job_title"):
        profile.target_job_title = parsed_data["target_job_title"]
    if parsed_data.get("visa_status"):
        profile.visa_status = _normalize_visa_status(parsed_data["visa_status"])
    if parsed_data.get("current_location"):
        profile.current_location = parsed_data["current_location"]
    if parsed_data.get("linkedin_url"):
        profile.linkedin_url = parsed_data["linkedin_url"]
    
    score = 0
    if profile.first_name and profile.last_name:
        score += 20
    if profile.skills:
        score += 20
    if profile.education_history:
        score += 15
    if profile.work_history:
        score += 20
    if profile.target_job_title:
        score += 10
    if profile.headline:
        score += 5
    if profile.visa_status:
        score += 5
    if profile.availability:
        score += 5
    profile.completion_percentage = min(score, 100)
    
    db.commit()
    db.refresh(profile)
    
    return MergeCVResponse(
        merged_roles=merged_roles,
        merged_skills=merged_skills,
        merged_education=merged_education,
        updated_work_history=profile.work_history,
        updated_skills=profile.skills,
        updated_education_history=profile.education_history,
    )


@router.get("/public/{slug}", response_model=PublicProfileCardResponse)
def get_public_profile_card(
    slug: str,
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(
        Profile.public_slug == slug,
        Profile.is_public_card == True
    ).first()
    
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile card not found or not public.",
        )
    
    return profile


@router.post("/public", response_model=ProfileResponse)
def toggle_public_card(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found.",
        )
    
    profile.is_public_card = not profile.is_public_card
    if profile.is_public_card and not profile.public_slug:
        profile.public_slug = _generate_public_slug()
        while db.query(Profile).filter(Profile.public_slug == profile.public_slug).first():
            profile.public_slug = _generate_public_slug()
    
    db.commit()
    db.refresh(profile)
    return profile