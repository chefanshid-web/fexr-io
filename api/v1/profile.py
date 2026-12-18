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
import re
import uuid as uuid_lib
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from api.deps import get_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import Profile, User
from schemas import (
    DefaultCVDocumentResponse,
    DefaultCVEducationItem,
    DefaultCVExperienceItem,
    MergeCVResponse,
    ProfileResponse,
    ProfileUpdate,
    PublicProfileCardResponse,
)
from services.pdf_service import generate_asset_pdf
from services.activity_service import record_activity_event
from services.email_service import send_pdf_attachment_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["Lifelong Career Profile"])

CV_DOWNLOAD_PRICE_AED = 10.0
CV_DOWNLOAD_TIER = "tier_cv_download_10"

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _format_cv_date(value: object) -> str:
    """Renders '2021-03' / '2021-03-01' as 'Mar 2021'; passes other text through."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = re.match(r"^(\d{4})-(\d{2})", raw)
    if not match:
        return raw
    month_index = int(match.group(2)) - 1
    month_label = _MONTHS[month_index] if 0 <= month_index < 12 else match.group(2)
    return f"{month_label} {match.group(1)}"


def _format_cv_period(role: dict) -> str:
    start_raw = str(role.get("start_date") or role.get("duration") or "").strip()
    end_raw = "" if role.get("is_current") else str(role.get("end_date") or "").strip()

    # Raw intake often supplies a ready-made range such as "2020 - 2022".
    if start_raw and not re.match(r"^\d{4}-\d{2}", start_raw):
        if end_raw and end_raw.lower() not in start_raw.lower():
            return f"{start_raw} – {end_raw}"
        return start_raw

    start = _format_cv_date(start_raw)
    end = "Present" if role.get("is_current") else _format_cv_date(end_raw)
    if start and end:
        return f"{start} – {end}"
    return start or end or ""


def _normalise_work_for_cv(entries: list[dict]) -> list[dict]:
    """Accepts both the editor's work_history shape and raw intake experience."""
    normalised: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("job_title") or entry.get("title") or entry.get("role") or "").strip()
        company = str(entry.get("company") or entry.get("employer") or "").strip()
        if not title and not company:
            continue
        highlights = entry.get("highlights")
        if not isinstance(highlights, list):
            details = str(entry.get("details") or entry.get("description") or "").strip()
            highlights = [
                line.strip(" -•").strip()
                for line in details.split("\n")
                if line.strip(" -•").strip()
            ]
        normalised.append(
            {
                "job_title": title,
                "company": company,
                "city": entry.get("city") or entry.get("location"),
                "start_date": entry.get("start_date") or entry.get("duration"),
                "end_date": entry.get("end_date"),
                "is_current": entry.get("is_current"),
                "highlights": [str(item).strip() for item in highlights if str(item).strip()],
            }
        )
    return normalised


def _normalise_education_for_cv(entries: list[dict]) -> list[dict]:
    """Accepts both the editor's education_history shape and raw intake education."""
    normalised: list[dict] = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        degree = str(entry.get("degree") or entry.get("qualification") or "").strip()
        institution = str(entry.get("institution") or entry.get("school") or "").strip()
        if not degree and not institution:
            continue
        normalised.append(
            {
                "degree": degree,
                "institution": institution,
                "year": entry.get("year"),
                "field_of_study": entry.get("field_of_study"),
            }
        )
    return normalised


def _cv_summary(profile: Profile, full_name: str) -> str:
    role = (profile.headline or profile.target_job_title or "").strip()
    target = (profile.target_job_title or "").strip()
    location = (profile.current_location or "").strip()
    country = (profile.target_country or "").strip()

    if not role:
        return (
            "Your CV summary is built from your profile headline and target role. "
            "Add a headline to make this section complete."
        )

    sentence = f"{full_name} is a {role}"
    if location:
        sentence += f" based in {location}"
    sentence += "."
    if target and target.lower() != role.lower():
        sentence += f" Targeting {target} roles"
        sentence += " across the GCC." if country else "."
    elif country:
        sentence += " Open to roles across the GCC."
    return sentence


def _build_default_cv(profile: Profile, current_user: User) -> DefaultCVDocumentResponse:
    """Composes the free, read-only CV shown on the profile page."""
    full_name = " ".join(
        part for part in (profile.first_name, profile.last_name) if part
    ).strip() or (current_user.email or "").split("@")[0]

    work = profile.work_history or []
    if not work:
        work = _normalise_work_for_cv(profile.experience)
    if not work and profile.raw_intake_answers.get("experience_json"):
        work = _extract_structured_work_history(
            profile.experience, profile.raw_intake_answers.get("experience_json", [])
        )

    education = profile.education_history or []
    if not education:
        education = _normalise_education_for_cv(profile.education)
    if not education and profile.raw_intake_answers.get("education_json"):
        education = _extract_structured_education(
            profile.education, profile.raw_intake_answers.get("education_json", [])
        )

    experience_items = [
        DefaultCVExperienceItem(
            job_title=str(role.get("job_title") or role.get("title") or "").strip() or "Role",
            company=str(role.get("company") or "").strip() or "Company",
            city=str(role.get("city") or "").strip() or None,
            period=_format_cv_period(role),
            highlights=[
                str(item).strip()
                for item in (role.get("highlights") or [])
                if str(item).strip()
            ][:6],
        )
        for role in work
        if isinstance(role, dict)
    ]

    education_items = []
    for entry in education:
        if not isinstance(entry, dict):
            continue
        degree = str(entry.get("degree") or "").strip()
        institution = str(entry.get("institution") or "").strip()
        if not degree and not institution:
            continue
        detail = " · ".join(
            part
            for part in (
                str(entry.get("field_of_study") or "").strip(),
                str(entry.get("year") or "").strip(),
            )
            if part
        )
        education_items.append(
            DefaultCVEducationItem(
                degree=degree or "Qualification",
                institution=institution,
                detail=detail or None,
            )
        )

    return DefaultCVDocumentResponse(
        full_name=full_name,
        headline=profile.headline,
        email=current_user.email,
        phone=profile.phone,
        location=profile.current_location,
        linkedin_url=profile.linkedin_url,
        portfolio_url=profile.portfolio_url,
        nationality=profile.nationality,
        target_job_title=profile.target_job_title,
        target_industry=profile.target_industry,
        visa_status=profile.visa_status,
        availability=profile.availability,
        summary=_cv_summary(profile, full_name),
        skills=[skill for skill in (profile.skills or []) if skill],
        experience=experience_items,
        education=education_items,
        photo_data=profile.photo_data,
        completion_percentage=profile.completion_percentage or 0,
        has_content=bool(experience_items or education_items or profile.skills),
        cv_download_unlocked=bool(profile.cv_download_unlocked),
        download_price_aed=CV_DOWNLOAD_PRICE_AED,
    )


def _default_cv_markdown(cv: DefaultCVDocumentResponse) -> str:
    """Renders the same content as the PDF that gets downloaded."""
    contact = " | ".join(
        part
        for part in (cv.location, cv.phone, cv.email, cv.linkedin_url, cv.portfolio_url)
        if part
    )
    lines = [f"# {cv.full_name}"]
    if cv.headline:
        lines.append(f"**{cv.headline}**")
    if contact:
        lines.append(contact)

    lines.extend(["", "## Professional Summary", cv.summary])

    if cv.experience:
        lines.extend(["", "## Professional Experience"])
        for role in cv.experience:
            lines.extend(["", f"### {role.job_title} — {role.company}"])
            meta = " · ".join(part for part in (role.city, role.period) if part)
            if meta:
                lines.append(meta)
            for highlight in role.highlights:
                lines.append(f"- {highlight}")

    if cv.education:
        lines.extend(["", "## Education & Certifications"])
        for entry in cv.education:
            lines.extend(["", f"### {entry.degree}"])
            meta = " · ".join(part for part in (entry.institution, entry.detail) if part)
            if meta:
                lines.append(meta)

    if cv.skills:
        lines.extend(["", "## Skills", " · ".join(cv.skills)])

    details = []
    if cv.nationality:
        details.append(f"Nationality: {cv.nationality}")
    if cv.visa_status:
        details.append(f"Visa status: {cv.visa_status.replace('_', ' ')}")
    if cv.availability:
        details.append(f"Availability: {cv.availability.replace('_', ' ')}")
    if details:
        lines.extend(["", "## Additional Details", *[f"- {item}" for item in details]])

    return "\n".join(lines).strip()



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
    
    mutated = False
    if not profile.work_history and (profile.experience or profile.raw_intake_answers.get("experience_json")):
        exp_json = profile.raw_intake_answers.get("experience_json", [])
        profile.work_history = _extract_structured_work_history(profile.experience, exp_json)
        flag_modified(profile, "work_history")
        mutated = True

    if not profile.education_history and (profile.education or profile.raw_intake_answers.get("education_json")):
        edu_json = profile.raw_intake_answers.get("education_json", [])
        profile.education_history = _extract_structured_education(profile.education, edu_json)
        flag_modified(profile, "education_history")
        mutated = True

    if not profile.headline and profile.target_job_title:
        top_skills = ", ".join(profile.skills[:3]) if profile.skills else ""
        profile.headline = f"{profile.target_job_title}" + (f" | {top_skills}" if top_skills else "")
        mutated = True

    if mutated:
        db.commit()
        db.refresh(profile)
    return profile

@router.get("/me/cv", response_model=DefaultCVDocumentResponse)
def get_default_cv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DefaultCVDocumentResponse:
    """Free, lifelong read-only CV composed from the saved profile."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    return _build_default_cv(profile, current_user)


@router.get("/me/cv.pdf")
def download_default_cv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Exports the default CV. Requires the one-time 10 AED entitlement."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )

    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
    if not profile.cv_download_unlocked and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "payment_required": True,
                "tier": CV_DOWNLOAD_TIER,
                "amount": CV_DOWNLOAD_PRICE_AED,
                "message": "Unlock CV download once to export it as PDF. Viewing stays free.",
            },
        )

    cv = _build_default_cv(profile, current_user)
    pdf_bytes = generate_asset_pdf(
        asset_type="cv",
        content_text=_default_cv_markdown(cv),
        target_role=cv.target_job_title or "",
        candidate_name=cv.full_name,
    )
    record_activity_event(
        db,
        "pack_downloaded",
        user_id=current_user.id,
        page_path="/profile",
    )
    db.commit()

    filename = f"{''.join(ch if ch.isalnum() else '_' for ch in cv.full_name).strip('_') or 'Candidate'}_CV.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.post("/me/cv/email")
def email_default_cv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Emails the purchased default CV PDF to the account email address."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )

    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
    if not profile.cv_download_unlocked and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Unlock CV download before requesting email delivery.",
        )

    cv = _build_default_cv(profile, current_user)
    pdf_bytes = generate_asset_pdf(
        asset_type="cv",
        content_text=_default_cv_markdown(cv),
        target_role=cv.target_job_title or "",
        candidate_name=cv.full_name,
    )
    filename = f"{''.join(ch if ch.isalnum() else '_' for ch in cv.full_name).strip('_') or 'Candidate'}_CV.pdf"
    if not send_pdf_attachment_email(current_user.email, filename, pdf_bytes):
        logger.error("Unable to deliver purchased CV PDF to account email.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is currently unavailable. You can still download your CV.",
        )
    return {"status": "sent", "message": "Your CV PDF was emailed to your account address."}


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
    
    if "photo_data" in update_data:
        profile.photo_data = update_data["photo_data"] or None
    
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
        normalized_edu = []
        for entry in update_data["education_history"]:
            entry_copy = dict(entry)
            if not entry_copy.get("id"):
                entry_copy["id"] = str(uuid_lib.uuid4())
            normalized_edu.append(entry_copy)
        profile.education_history = normalized_edu
        flag_modified(profile, "education_history")

    if "work_history" in update_data and update_data["work_history"] is not None:
        normalized_work = []
        for entry in update_data["work_history"]:
            entry_copy = dict(entry)
            if not entry_copy.get("id"):
                entry_copy["id"] = str(uuid_lib.uuid4())
            normalized_work.append(entry_copy)
        profile.work_history = normalized_work
        flag_modified(profile, "work_history")

    if "portfolio_url" in update_data:
        raw_port = update_data["portfolio_url"]
        if isinstance(raw_port, str):
            raw_port = raw_port.strip()
            if not raw_port:
                raw_port = None
            elif not raw_port.startswith(("http://", "https://")):
                raw_port = f"https://{raw_port.lstrip('/')}"
        profile.portfolio_url = raw_port

    legacy_fields = [
        "phone", "nationality", "target_country", "target_countries",
        "notice_period_days", "target_company_type", "target_industry",
        "transferable_skills", "is_fresher"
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
    
    existing_work = [dict(w) for w in (profile.work_history or [])]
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
    flag_modified(profile, "work_history")

    updated_skills = list(profile.skills or [])
    existing_skills = set(s.lower() for s in updated_skills)
    merged_skills = 0
    for skill in new_skills:
        if skill.lower() not in existing_skills:
            updated_skills.append(skill)
            existing_skills.add(skill.lower())
            merged_skills += 1
    profile.skills = updated_skills
    flag_modified(profile, "skills")

    existing_edu = [dict(e) for e in (profile.education_history or [])]
    for e in existing_edu:
        if not e.get("id"):
            e["id"] = str(uuid_lib.uuid4())
    existing_degrees = {(e.get("degree", "").lower(), e.get("institution", "").lower()) for e in existing_edu}

    new_edu_entries = _extract_structured_education([], new_education_json)
    merged_education = 0
    for new_entry in new_edu_entries:
        if not new_entry.get("id"):
            new_entry["id"] = str(uuid_lib.uuid4())
        key = (new_entry["degree"].lower(), new_entry["institution"].lower())
        if key not in existing_degrees:
            existing_edu.append(new_entry)
            existing_degrees.add(key)
            merged_education += 1

    profile.education_history = existing_edu
    flag_modified(profile, "education_history")
    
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