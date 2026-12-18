"""
api/v1/public.py
----------------
Public zero-signup 60-second instant matching funnel endpoints for FLEXIR.AI.
Lets visitors preview GCC/startup role matches, decision-maker titles, and humanized
direct outreach hooks via LinkedIn URL, PDF/DOCX resume drop, or 60-second quiz
before creating an account via Gmail OTP.
"""

from collections import defaultdict
import re
import time
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from bots.hunter_bot import derive_company_careers_url, detect_work_mode, search_jobs
from bots.network_bot import NetworkBot
from bots.prep_bot import calculate_uae_gratuity, estimate_gcc_salary_and_script
from bots.questionnaire_bot import QuestionnaireBot
from sqlalchemy.orm import selectinload

from database import get_db
from models import UserReview
from services.activity_service import record_activity_event
from schemas import (
    GratuitySalaryEstimateRequest,
    GratuitySalaryEstimateResponse,
    InstantMatchItem,
    InstantMatchRequest,
    InstantMatchResponse,
    PublicReviewsResponse,
)
from services.enrichment_pipeline import (
    fetch_linkedin_profile_by_id,
    get_connector_status,
    normalize_linkedin_profile_url,
)

router = APIRouter(prefix="/public", tags=["Public Funnel"])

# Simple sliding-window in-memory rate limiter (30 requests / 10 min per IP)
_PUBLIC_RATE_BUCKET: dict[str, list[float]] = defaultdict(list)
_RATE_WINDOW_SEC = 600
_RATE_LIMIT = 30
_MAX_RESUME_BYTES = 10 * 1024 * 1024


def _enforce_rate_limit(request: Request) -> None:
    forwarded_for = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    ip = cf_ip or forwarded_for or (request.client.host if request.client else "unknown")
    now = time.time()
    recent = [t for t in _PUBLIC_RATE_BUCKET[ip] if now - t < _RATE_WINDOW_SEC]
    if len(recent) >= _RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many preview searches. Please sign in with Gmail for unlimited searches.",
        )
    recent.append(now)
    _PUBLIC_RATE_BUCKET[ip] = recent


def _validate_and_normalize_linkedin(raw_url: Optional[str]) -> Optional[str]:
    if not raw_url or not raw_url.strip():
        return None
    cleaned = raw_url.strip()
    if "linkedin.com" in cleaned.lower():
        if not re.search(r"linkedin\.com/(?:mwlite/)?(?:in|pub)/([^/?#]+)", cleaned, re.IGNORECASE):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please paste your profile link like linkedin.com/in/yourname.",
            )
    elif "/" in re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE) and not re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE).lower().startswith("in/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That doesn't look like a LinkedIn profile link or ID (expected linkedin.com/in/yourname).",
        )
    try:
        return normalize_linkedin_profile_url(cleaned)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/connectors")
def public_connector_status() -> dict[str, bool]:
    """Reports safe boolean connection status of configured LinkedIn/Email/Job APIs."""
    return get_connector_status()


@router.get("/reviews", response_model=PublicReviewsResponse)
def get_public_reviews(db: Session = Depends(get_db)) -> PublicReviewsResponse:
    """
    Returns featured/approved candidate reviews and aggregate rating stats
    for public /match and /login social proof.
    """
    all_reviews = (
        db.query(UserReview)
        .options(selectinload(UserReview.comments))
        .order_by(UserReview.created_at.desc())
        .all()
    )
    total = len(all_reviews)
    avg = round(sum(r.rating for r in all_reviews) / total, 1) if total > 0 else 0.0
    featured = [r for r in all_reviews if r.is_featured]
    if featured:
        display_reviews = featured[:12]
    else:
        display_reviews = [r for r in all_reviews if r.rating >= 4][:12]

    return PublicReviewsResponse(
        average_rating=avg,
        total_reviews=total,
        featured_count=len(featured),
        reviews=display_reviews,
    )


def _build_instant_matches(
    db: Session,
    role: str,
    skills: list[str],
    country: str = "ae",
    work_mode: str = "either",
    candidate_name: Optional[str] = None,
) -> list[InstantMatchItem]:
    query = role.strip()
    if work_mode == "remote" and "remote" not in query.lower():
        query = f"Remote {query}"

    safe_country = (country or "ae").lower()
    if safe_country not in ("ae", "sa", "qa", "kw", "bh", "om"):
        safe_country = "ae"

    raw_jobs = search_jobs(query=query, country=safe_country, is_admin=False)
    net_bot = NetworkBot(db)
    skills_clean = [s for s in skills if isinstance(s, str) and s.strip()][:4]
    skill_line = ", ".join(skills_clean) if skills_clean else "hands-on execution and measurable delivery"

    results: list[InstantMatchItem] = []
    for idx, job in enumerate(raw_jobs[:5]):
        title = job.get("job_title") or role
        company = job.get("company_name") or "Growth Company"
        location = job.get("location") or "Dubai, UAE"
        platform = job.get("publisher") or "Direct Hiring"

        preview_mgr = net_bot.preview_line_manager(company_name=company, job_title=title)
        mgr_title = preview_mgr.get("title") or "Hiring Lead / Department Head"
        mgr_name = preview_mgr.get("name") or "Hiring Lead"
        first_name = mgr_name.split()[0] if mgr_name else "there"

        # Masked preview name (First name + initial) so free funnel stays preview-only
        parts = mgr_name.split()
        masked_name = f"{parts[0]} {parts[1][0]}." if len(parts) >= 2 else mgr_name

        subject = f"quick note re: {title} at {company}"
        pitch = (
            f"Hey {first_name}, saw {company} is hiring for {title}. "
            f"In my recent work, I've built strong results around {skill_line}. "
            f"Open to a quick 15-min chat next week?"
        )

        # Deterministic match estimate bounded 82-95%
        fit = max(82, min(95, 93 - idx * 2 + (1 if skills_clean else 0)))
        why = (
            f"Matches your {role} background"
            + (f" and {skills_clean[0]} skills" if skills_clean else "")
            + f" in {location}."
        )

        description = (job.get("job_description") or "").strip()
        careers_url = job.get("company_careers_url") or derive_company_careers_url(company)

        results.append(
            InstantMatchItem(
                job_title=title,
                company_name=company,
                location=location,
                platform=platform,
                ats_fit_estimate=fit,
                decision_maker_title=mgr_title,
                decision_maker_preview=masked_name,
                outreach_subject=subject,
                outreach_preview=pitch,
                why_fit=why,
                source_board=job.get("source_board") or platform,
                posted_date=job.get("posted_date"),
                work_mode=detect_work_mode(title, description, location),
                salary_range=job.get("salary_range"),
                description_snippet=description[:240] + ("..." if len(description) > 240 else ""),
                full_description=description or None,
                company_careers_url=careers_url,
                apply_url_masked=True,
            )
        )

    return results


@router.post("/instant-match", response_model=InstantMatchResponse)
def public_instant_match(
    payload: InstantMatchRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> InstantMatchResponse:
    """Zero-signup 60-second match endpoint via LinkedIn ID/URL or quick quiz inputs."""
    _enforce_rate_limit(request)
    normalized_linkedin = _validate_and_normalize_linkedin(payload.linkedin_url)
    explicit_role = (payload.target_role or "").strip()
    if not normalized_linkedin and len(explicit_role) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please paste your LinkedIn ID/URL or enter a target role.",
        )

    candidate_hint = None
    inferred_role = explicit_role
    inferred_skills = list(payload.skills or [])
    enrichment_sources: list[str] = ["quiz_inputs"]

    if normalized_linkedin:
        enriched = fetch_linkedin_profile_by_id(
            normalized_linkedin,
            db=db,
            fallback_role=explicit_role or None,
            fallback_skills=inferred_skills or None,
        )
        candidate_hint = enriched.get("candidate_name") or None
        inferred_role = enriched.get("inferred_role") or explicit_role or "Operations & Growth Specialist"
        inferred_skills = enriched.get("inferred_skills") or inferred_skills
        enrichment_sources = enriched.get("enrichment_sources") or ["linkedin_slug_signals"]

    search_role = inferred_role
    if payload.company_name and payload.company_name.strip():
        search_role = f"{inferred_role} {payload.company_name.strip()}"

    matches = _build_instant_matches(
        db=db,
        role=search_role,
        skills=inferred_skills,
        country=payload.country or "ae",
        work_mode=payload.work_mode or "either",
        candidate_name=candidate_hint,
    )
    iso_country = (payload.country or "AE").strip().upper()
    record_activity_event(
        db,
        "match_completed",
        page_path="/match",
        country=iso_country if len(iso_country) == 2 and iso_country.isalpha() else None,
    )
    db.commit()
    return InstantMatchResponse(
        source="linkedin" if normalized_linkedin else "quiz",
        candidate_name=candidate_hint,
        inferred_role=inferred_role,
        inferred_skills=inferred_skills[:8],
        linkedin_url=normalized_linkedin,
        company_name=payload.company_name.strip() if payload.company_name else None,
        enrichment_sources=enrichment_sources,
        total_matches=len(matches),
        matches=matches,
    )


@router.post("/instant-match/from-resume", response_model=InstantMatchResponse)
async def public_instant_match_from_resume(
    request: Request,
    file: UploadFile = File(...),
    country: str = Form("ae"),
    work_mode: str = Form("either"),
    db: Session = Depends(get_db),
) -> InstantMatchResponse:
    """Zero-signup instant match from a dropped PDF/DOCX resume."""
    _enforce_rate_limit(request)

    filename = (file.filename or "").strip()
    if not filename.lower().endswith((".pdf", ".docx", ".doc", ".txt")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please drop a PDF or DOCX resume.",
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(file_bytes) > _MAX_RESUME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That file is over 10 MB. Please upload a smaller copy.",
        )

    bot = QuestionnaireBot(db)
    raw_text = bot._extract_text_from_bytes(file_bytes, filename)
    if not raw_text or len(raw_text.strip()) < 25:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That PDF looks like a scanned image with no readable text. Please export as text PDF or DOCX.",
        )

    parsed = bot._heuristic_parse_cv(raw_text, filename)
    inferred_role = (parsed.get("target_job_title") or "Operations Specialist").strip()
    inferred_skills = parsed.get("skills") or []
    candidate_name = (
        f"{parsed.get('first_name') or ''} {parsed.get('last_name') or ''}".strip() or None
    )
    linkedin = parsed.get("linkedin_url") or None

    matches = _build_instant_matches(
        db=db,
        role=inferred_role,
        skills=inferred_skills,
        country=country,
        work_mode=work_mode,
        candidate_name=candidate_name,
    )
    iso_country = (country or "AE").strip().upper()
    record_activity_event(
        db,
        "match_completed",
        page_path="/match",
        country=iso_country if len(iso_country) == 2 and iso_country.isalpha() else None,
    )
    db.commit()

    return InstantMatchResponse(
        source="resume",
        candidate_name=candidate_name,
        inferred_role=inferred_role,
        inferred_skills=inferred_skills[:8],
        linkedin_url=linkedin,
        total_matches=len(matches),
        matches=matches,
    )


@router.post("/gratuity-estimate", response_model=GratuitySalaryEstimateResponse)
def estimate_uae_gratuity_and_salary(
    payload: GratuitySalaryEstimateRequest,
) -> GratuitySalaryEstimateResponse:
    """
    Free Public Lead-Magnet Calculator:
    Estimates UAE End-of-Service Gratuity under Federal Decree-Law No. 33 of 2021
    plus GCC role monthly salary range & Basic/Housing/Transport breakdown in AED.
    """
    gratuity = calculate_uae_gratuity(
        basic_salary_aed=payload.basic_salary_aed,
        years_of_service=payload.years_of_service,
        contract_type=payload.contract_type,
    )
    benchmark = estimate_gcc_salary_and_script(
        role=payload.target_role,
        target_country=payload.target_country,
        experience_level=payload.experience_level,
    )
    return GratuitySalaryEstimateResponse(
        **gratuity,
        salary_benchmark=benchmark,
    )
