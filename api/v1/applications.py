"""
api/v1/applications.py
----------------------
Core application engine connecting Bot 3 (MatcherBot) and Bot 4 (PrepBot).

Endpoints:
  - POST /applications/analyze       -> Bot 3: Deducts credit upfront, runs fit analysis
  - POST /applications/{id}/prepare  -> Bot 4: Asynchronous generation of ATS CV, cover letter, prep pack
  - GET  /applications               -> List user's job applications
  - GET  /applications/{id}          -> Detail view with current active assets
"""

import inspect
import logging
import time
import unicodedata
from decimal import Decimal
import re
from types import SimpleNamespace
from typing import Any, Optional, List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from google import genai
from sqlalchemy.orm import Session

from api.deps import get_current_user, get_current_user_profile
from bots.head_bot import HeadBot
from bots.matcher_bot import (
    MatcherBot,
    compute_ats_breakdown,
    compute_job_fit_score,
    compute_truth_lock_diff,
)
from bots.hunter_bot import (
    derive_company_careers_url,
    enrich_expat_job_listing,
    search_jobs,
    search_jobs_for_user,
    resolve_job_apply_url,
)
from bots.prep_bot import PrepBot
from bots.questionnaire_bot import QuestionnaireBot
from bots.network_bot import NetworkBot, draft_manager_intro, find_line_manager
from config import settings
from services.candidate_verification import (
    candidate_profile_to_work_history,
    resolve_effective_photo_data,
)
from services.cv_normalizer import (
    format_white_label_filename,
    is_placeholder_text,
    normalize_resume_text,
    normalize_structured_cv,
    resolve_candidate_location,
    strip_placeholders,
    strip_white_label_artifacts,
)
from services.email_service import email_service
from services.system_monitor import record_bot_failure
from services.enrichment_pipeline import (
    fetch_linkedin_profile_by_id,
    get_connector_status,
)
from database import SessionLocal, get_db
from enums import ApplicationStatus, PaymentProvider, PlanType
from models import JobApplication, Profile, UnlockTransaction, User
from schemas import (
    ApplicationReviseRequest,
    ApplicationStatusUpdateRequest,
    ApplicationUnlockRequest,
    ApplicationUnlockResponse,
    DiscoveryGenerateRequest,
    DiscoveryGenerateResponse,
    HunterJobItem,
    LinkedInPipelineRequest,
    LinkedInPipelineResponse,
    MatchedJobVacancy,
    MatchedJobsResponse,
    ApplicationDetailResponse,
    JobAnalyzeRequest,
    JobApplicationResponse,
    ManagerMessageResponse,
    ManagerPreviewResponse,
    ManagerUnlockResponse,
    PreparedAssetResponse,
    SimulationReplyRequest,
    SimulationReplyResponse,
)
from services import credit_service
from services.activity_service import record_activity_event
from services.email_service import EmailService
from services.pdf_service import generate_asset_pdf
from services.docx_service import generate_cover_letter_docx, generate_cv_docx
from services.payment_service import PaymentGateway, PRICING_TIERS
from services.rate_limiter import enforce_rate_limit
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/applications", tags=["Applications (Bot 3 & 4)"])


def _clean_person_name(name: Optional[str], fallback: str = "Candidate") -> str:
    """Strips internal admin/white-label tokens without corrupting titles like 'Team Member'."""
    cleaned = normalize_resume_text(strip_white_label_artifacts(str(name or ""))).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
    return cleaned or fallback


_ROLE_SKILL_SUGGESTIONS: dict[str, list[str]] = {
    "tech": ["Software Engineering", "System Architecture", "APIs", "Problem Solving"],
    "finance": ["Financial Reporting", "IFRS", "Audit & Tax", "Financial Modeling"],
    "healthcare": ["Patient Care", "Clinical Compliance", "EMR Documentation", "Quality & Safety"],
    "engineering": ["Project Delivery", "Technical Design", "QA/QC", "HSE Compliance"],
    "sales_marketing": ["B2B Pipeline", "Campaign Strategy", "CRM & Analytics", "Stakeholder Management"],
    "operations": ["Process Optimization", "Cross-Functional Coordination", "KPI Execution", "Vendor Management"],
    "hospitality": ["Service Excellence", "HACCP & Quality", "Operations Management", "Team Leadership"],
}


def _suggest_role_skills(job_title: str) -> list[str]:
    """Returns optional role-based skill suggestions for display only (never saved to DB or profile.skills)."""
    from bots.hunter_bot import _detect_job_domain

    domain_key = _detect_job_domain(job_title or "")
    suggestions = _ROLE_SKILL_SUGGESTIONS.get(
        domain_key,
        ["Domain Execution", "Operations Management", "Communication", "Leadership"],
    )
    return list(suggestions)


def _has_non_empty_evidence_items(items: Any) -> bool:
    if not isinstance(items, (list, tuple)) or not items:
        return False
    for item in items:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned and not is_placeholder_text(cleaned):
                return True
        elif isinstance(item, dict):
            for val in item.values():
                if isinstance(val, str):
                    if val.strip() and not is_placeholder_text(val.strip()):
                        return True
                elif isinstance(val, (list, tuple)):
                    if _has_non_empty_evidence_items(val):
                        return True
                elif val is not None and bool(val):
                    return True
        elif item is not None and bool(item):
            return True
    return False


def _has_real_identity_text(value: Any) -> bool:
    cleaned = str(value or "").strip()
    if not cleaned or is_placeholder_text(cleaned):
        return False
    if cleaned.lower() in {"candidate", "user"}:
        return False
    return True


def _is_verified_complete_profile(profile: Optional[Profile]) -> tuple[bool, str]:
    """Checks whether a candidate profile is present and has real verified evidence before generation."""
    if profile is None:
        return (False, "/onboarding")

    completion = int(getattr(profile, "completion_percentage", 0) or 0)
    if completion < 30:
        return (False, "/profile")

    raw_intake = getattr(profile, "raw_intake_answers", None)
    raw_intake_dict = raw_intake if isinstance(raw_intake, dict) else {}
    raw_cv_text = str(
        getattr(profile, "raw_cv_text", None)
        or raw_intake_dict.get("raw_cv_text")
        or ""
    ).strip()

    vp = getattr(profile, "verified_profile", None)
    if hasattr(vp, "model_dump"):
        vp_dict = vp.model_dump()
    elif isinstance(vp, dict):
        vp_dict = vp
    else:
        vp_dict = {}

    has_verified_profile_evidence = False
    if vp_dict:
        career_keys = ("skills", "experience", "education", "work_history", "education_history", "summary", "languages")
        if any(k in vp_dict for k in career_keys):
            for k in career_keys:
                val = vp_dict.get(k)
                if isinstance(val, str):
                    if val.strip() and not is_placeholder_text(val.strip()):
                        has_verified_profile_evidence = True
                        break
                elif isinstance(val, (list, tuple)):
                    if _has_non_empty_evidence_items(val):
                        has_verified_profile_evidence = True
                        break
                elif val is not None and bool(val):
                    has_verified_profile_evidence = True
                    break
        else:
            for val in vp_dict.values():
                if isinstance(val, str):
                    if val.strip() and not is_placeholder_text(val.strip()):
                        has_verified_profile_evidence = True
                        break
                elif isinstance(val, (list, tuple)):
                    if _has_non_empty_evidence_items(val):
                        has_verified_profile_evidence = True
                        break
                elif val is not None and bool(val):
                    has_verified_profile_evidence = True
                    break

    has_evidence = any(
        [
            _has_non_empty_evidence_items(getattr(profile, "skills", None)),
            _has_non_empty_evidence_items(getattr(profile, "work_history", None)),
            _has_non_empty_evidence_items(getattr(profile, "experience", None)),
            _has_non_empty_evidence_items(getattr(profile, "education_history", None)),
            _has_non_empty_evidence_items(getattr(profile, "education", None)),
            bool(raw_cv_text and not is_placeholder_text(raw_cv_text)),
            has_verified_profile_evidence,
        ]
    )
    if not has_evidence:
        return (False, "/profile")

    full_name = " ".join(
        part
        for part in (
            str(getattr(profile, "first_name", "") or "").strip(),
            str(getattr(profile, "last_name", "") or "").strip(),
        )
        if part
    )
    has_identity = any(
        [
            _has_real_identity_text(full_name),
            _has_real_identity_text(getattr(profile, "headline", None)),
            _has_real_identity_text(getattr(profile, "target_job_title", None)),
            _has_real_identity_text(vp_dict.get("full_name")),
            _has_real_identity_text(vp_dict.get("headline_role")),
        ]
    )
    if not has_identity:
        return (False, "/profile")

    return (True, "")


def _safe_ascii_filename_part(value: str, fallback: str = "Document") -> str:
    """Sanitizes header filename parts into safe ASCII while preserving hyphens and underscores."""
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_only)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_-")
    return cleaned or fallback


def _call_with_supported_kwargs(func, **kwargs):
    """Calls renderer with optional keyword arguments supported by its current signature."""
    sig_params = inspect.signature(func).parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
    if accepts_var_kw:
        return func(**kwargs)
    supported = {k: v for k, v in kwargs.items() if k in sig_params}
    return func(**supported)


def _resolve_asset_candidate_context(
    application: JobApplication,
    profile: Optional[Profile],
    owner_user: Optional[User],
) -> tuple[bool, dict[str, Any], str, Optional[str], str, str, str, str]:
    """
    Resolves candidate identity, photo, and contact metadata for downloads/emails.
    When proxy_candidate metadata exists, NEVER falls back to the Admin's profile photo or email.
    """
    lm_info = application.line_manager_info if isinstance(application.line_manager_info, dict) else {}
    proxy_meta = lm_info.get("proxy_candidate")
    if not isinstance(proxy_meta, dict):
        proxy_meta = {}
    is_proxy = bool(proxy_meta)

    if is_proxy:
        raw_name = (proxy_meta.get("full_name") or "").strip()
        candidate_name = _clean_person_name(raw_name, fallback="Candidate")
        photo_mode = proxy_meta.get("photo_mode")
        photo_data = resolve_effective_photo_data(photo_mode, proxy_meta.get("photo_data"))
        candidate_location = str(proxy_meta.get("location") or "").strip()
        candidate_phone = str(proxy_meta.get("phone") or "").strip()
        candidate_email = str(proxy_meta.get("email") or proxy_meta.get("delivery_email") or "").strip()
        candidate_linkedin = str(proxy_meta.get("linkedin_url") or "").strip()
    else:
        raw_name = (
            f"{getattr(profile, 'first_name', '') or ''} {getattr(profile, 'last_name', '') or ''}".strip()
            if profile
            else ""
        )
        owner_email = (getattr(owner_user, "email", "") or "").strip()
        email_fallback = _clean_person_name(owner_email.split("@")[0] if owner_email else "", fallback="Candidate")
        candidate_name = _clean_person_name(raw_name, fallback=email_fallback)
        photo_mode = getattr(profile, "photo_mode", None) if profile else None
        photo_data = resolve_effective_photo_data(photo_mode, profile.photo_data if profile else None)
        raw_loc = str(getattr(profile, "current_location", "") or "").strip() if profile else ""
        _, _, candidate_location = resolve_candidate_location(
            raw_location=raw_loc,
            target_country=str(getattr(profile, "target_country", "") or "AE") if profile else "AE",
        )
        candidate_phone = str(getattr(profile, "phone", "") or "").strip() if profile else ""
        if candidate_phone == "+971 50 123 4567":
            candidate_phone = ""
        candidate_email = owner_email
        candidate_linkedin = str(getattr(profile, "linkedin_url", "") or "").strip() if profile else ""

    return (
        is_proxy,
        proxy_meta,
        candidate_name,
        photo_data,
        candidate_location,
        candidate_phone,
        candidate_email,
        candidate_linkedin,
    )


def _run_preparation_pipeline(application_id: UUID) -> None:
    """
    Background worker: runs Bot 4 (PrepBot) then Bot 1 (HeadBot).
    Uses its own isolated DB session outside the HTTP request lifecycle.
    """
    db = SessionLocal()
    try:
        application = (
            db.query(JobApplication).filter(JobApplication.id == application_id).first()
        )
        if not application:
            logger.error(f"Background pipeline: application {application_id} not found.")
            return

        user = db.query(User).filter(User.id == application.user_id).first()
        profile = db.query(Profile).filter(Profile.user_id == user.id).first()

        if not user or not profile:
            logger.error(f"Background pipeline: missing user/profile for {application_id}.")
            return

        # Bot 4: Generate ATS CV, cover letter, STAR prep pack, and brief concurrently
        prep_bot = PrepBot(db)
        prep_bot.generate_package(user, profile, application)

        # Bot 1: Dispatch email notification with download links
        head_bot = HeadBot(db)
        head_bot.process_application_ready(application)

        logger.info(f"Background pipeline completed for application {application_id}")

    except Exception as exc:
        db.rollback()
        logger.exception(f"Background pipeline failed for {application_id}: {exc}")
        # Mark application as failed so dashboard displays retry option
        try:
            application = (
                db.query(JobApplication).filter(JobApplication.id == application_id).first()
            )
            if application:
                application.status = ApplicationStatus.FAILED
                db.commit()
        except Exception:
            logger.exception(f"Could not update status to FAILED for {application_id}")
    finally:
        db.close()


@router.post("/analyze", response_model=JobApplicationResponse, status_code=status.HTTP_201_CREATED)
def analyze_job(
    payload: JobAnalyzeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile: Profile = Depends(get_current_user_profile),
    db: Session = Depends(get_db),
) -> JobApplication:
    """
    Bot 3 (MatcherBot):
      1. Atomically deducts 1 credit (or checks unlimited plan) upfront.
      2. Analyzes the JD against user's profile with Gemini.
      3. If analysis fails, automatically refunds the credit.
    """
    enforce_rate_limit(request, scope="app_analyze", limit=25, window_seconds=600, user_id=current_user.id)
    is_admin = bool(
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or getattr(current_user, "role", "") == "admin"
    )
    is_subscribed = credit_service.has_active_subscription(current_user)
    credit_deducted = False

    # 1. Atomic credit deduction upfront to prevent concurrent request exploits (bypassed for Admin / Subscribers)
    if not is_admin and not is_subscribed:
        credit_deducted = credit_service.deduct_vacancy_credits(
            db=db,
            user=current_user,
            amount=1,
            reason="vacancy_analysis_hold",
        )
        if not credit_deducted:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient vacancy credits. Please upgrade or purchase credits to continue.",
            )

    # 2. Run Bot 3
    try:
        jd_text = payload.jd_text.strip()
        if len(jd_text) < 50:
            jd_text = f"{jd_text}\n\nTarget Role: {payload.job_title} at {payload.company}."

        matcher = MatcherBot(db)
        application = matcher.analyze_job(
            user=current_user,
            profile=profile,
            job_title=payload.job_title,
            company=payload.company,
            jd_text=jd_text,
            source_url=payload.source_url,
        )
        return application

    except Exception as exc:
        db.rollback()
        record_bot_failure("MatcherBot", exc, context="applications.analyze", route="/api/v1/applications/analyze")
        # 3. Auto-refund credit if AI analysis crashed
        if credit_deducted:
            credit_service.grant_credits_package(
                db=db,
                user=current_user,
                vacancy_amount=1,
                reason="refund_failed_analysis",
            )
        logger.exception(f"MatcherBot failed for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to analyze job description. Any deducted credit has been refunded.",
        )


@router.post("/{application_id}/prepare", status_code=status.HTTP_202_ACCEPTED)
def prepare_application(
    application_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Bot 4 (PrepBot): Generates ATS CV, cover letter, STAR prep pack, and company brief.
    Runs asynchronously via FastAPI BackgroundTasks.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    if application.status not in (ApplicationStatus.MATCHED, ApplicationStatus.ANALYZING):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Application is in '{application.status.value}' state and cannot be prepared.",
        )

    application.status = ApplicationStatus.PREPARING
    db.commit()

    # Offload heavy LLM multi-asset generation to background worker
    background_tasks.add_task(_run_preparation_pipeline, application_id)

    return {
        "status": "preparing",
        "application_id": str(application_id),
        "message": "Generating application package. You will receive an email once complete.",
    }


@router.get("", response_model=list[JobApplicationResponse])
def list_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobApplication]:
    """Lists all applications for the current user, newest first."""
    return (
        db.query(JobApplication)
        .filter(JobApplication.user_id == current_user.id)
        .order_by(JobApplication.created_at.desc())
        .all()
    )


@router.get("/search", response_model=List[HunterJobItem])
def search_jobs_endpoint(
    query: Optional[str] = None,
    country: Optional[str] = None,
    linkedin_id: Optional[str] = None,
    company: Optional[str] = None,
    source_type: str = "all",
    work_mode: str = "all",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[HunterJobItem]:
    """
    Bot 6 (Hunter): Searches live vacancies across LinkedIn, Bayt, Indeed, etc.
    Accepts an optional LinkedIn ID/URL to resolve role/skills automatically,
    plus optional target company filter. Geo-fenced to GCC for regular users
    and automatically filtered for expat eligibility.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin"
    search_query = (query or "").strip()

    explicit_linkedin = (linkedin_id or "").strip()
    user_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    country_code = (
        country
        or (getattr(user_profile, "target_country", None) if user_profile else None)
        or "ae"
    ).strip().lower()

    # 1. Explicit LinkedIn ID query parameter takes precedence over profile defaults
    if explicit_linkedin and not search_query:
        try:
            enriched = fetch_linkedin_profile_by_id(explicit_linkedin, db=db)
            search_query = (enriched.get("inferred_role") or "").strip()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # 2. Candidate's explicitly edited target_job_title preserves career pivots
    if not search_query and user_profile and getattr(user_profile, "target_job_title", None):
        search_query = str(user_profile.target_job_title).strip()

    # 3. Fallback to saved LinkedIn URL if neither query nor target_job_title exists
    if not search_query and user_profile and getattr(user_profile, "linkedin_url", None):
        try:
            enriched = fetch_linkedin_profile_by_id(str(user_profile.linkedin_url).strip(), db=db)
            search_query = (enriched.get("inferred_role") or "").strip()
        except ValueError:
            pass

    from services.ats_preflight import audit_chronology
    months = audit_chronology(getattr(user_profile, "work_history", None) or []).get("total_experience_months")
    jobs = search_jobs_for_user(
        target_job_title=search_query,
        location=getattr(user_profile, "current_location", None) if user_profile else None,
        country=country_code,
        company=company,
        skills=getattr(user_profile, "skills", None) if user_profile else None,
        nationality=getattr(user_profile, "nationality", None) if user_profile else None,
        visa_status=getattr(user_profile, "visa_status", None) if user_profile else None,
        source_type=source_type,
        work_mode=work_mode,
        is_admin=is_admin,
        mask_links=True,
        search_fn=search_jobs,
        qualifications=str(getattr(user_profile, "education_history", []) or getattr(user_profile, "education", [])),
        years=months / 12 if months else None,
    )
    enriched_items: List[HunterJobItem] = []
    for job in jobs:
        if not job.get("company_careers_url"):
            job["company_careers_url"] = derive_company_careers_url(job.get("company_name") or "")
        # Keep the checked URL private on locked cards.
        if not job.get("apply_url"):
            job.pop("verified_source_url", None)
        enriched_items.append(HunterJobItem(**job))
    return enriched_items


@router.post("/pipeline", response_model=LinkedInPipelineResponse)
def run_linkedin_automated_pipeline(
    payload: LinkedInPipelineRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LinkedInPipelineResponse:
    """
    End-to-End LinkedIn-ID Automated Job & Outreach Pipeline:
      1. Resolves LinkedIn ID via Apify -> Bright Data -> Apollo -> DB -> Slug signals
      2. Scans job boards (JSearch + Apify) for matching/company vacancies
      3. Decision Gate: halts cleanly if company filter yields 0 active vacancies
      4. Resolves direct Department Head (Apify/Apollo) & verifies email (Hunter/Apollo/Permutations)
      5. Drafts humanized note + optional dispatch (SendGrid/Mailgun/Resend/SMTP with GDPR footer)
    """
    try:
        profile_data = fetch_linkedin_profile_by_id(
            payload.linkedin_id,
            db=db,
            fallback_role=payload.target_role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin")
    has_sub = credit_service.has_active_subscription(current_user)
    inferred_role = profile_data["inferred_role"]
    search_query = inferred_role
    if payload.company_name and payload.company_name.strip():
        search_query = f"{inferred_role} {payload.company_name.strip()}".strip()

    jobs = search_jobs(
        query=search_query,
        country=payload.country or "ae",
        is_admin=is_admin,
        mask_links=not (is_admin or has_sub),
    )

    if payload.company_name and payload.company_name.strip():
        target_co = payload.company_name.strip().lower()
        co_matches = [j for j in jobs if target_co in (j.get("company_name") or "").lower()]
        # If jobs were searched against a specific company and none match, trigger decision gate
        if not co_matches and not jobs:
            return LinkedInPipelineResponse(
                linkedin_url=profile_data["linkedin_url"],
                linkedin_slug=profile_data["linkedin_slug"],
                candidate_name=profile_data["candidate_name"],
                inferred_role=inferred_role,
                inferred_skills=profile_data["inferred_skills"],
                enrichment_sources=profile_data["enrichment_sources"],
                decision_gate_passed=False,
                vacancies_found=0,
                jobs=[],
                connector_status=get_connector_status(),
                message=f"Decision gate: no active vacancies found at {payload.company_name.strip()}.",
            )
        if co_matches:
            jobs = co_matches

    if not jobs:
        return LinkedInPipelineResponse(
            linkedin_url=profile_data["linkedin_url"],
            linkedin_slug=profile_data["linkedin_slug"],
            candidate_name=profile_data["candidate_name"],
            inferred_role=inferred_role,
            inferred_skills=profile_data["inferred_skills"],
            enrichment_sources=profile_data["enrichment_sources"],
            decision_gate_passed=False,
            vacancies_found=0,
            jobs=[],
            connector_status=get_connector_status(),
            message="No matching vacancies found for this LinkedIn profile and filter.",
        )

    top_job = jobs[0]
    target_company = (payload.company_name or "").strip() or top_job.get("company_name") or "Target Employer"
    target_title = top_job.get("job_title") or inferred_role

    net_bot = NetworkBot(db)
    show_full_contact = is_admin or has_sub
    mgr = net_bot.find_line_manager(
        company_name=target_company,
        job_title=target_title,
        preview_mode=not show_full_contact,
    ) or {}

    verification_status = None
    if show_full_contact and isinstance(mgr.get("hunter_data"), dict):
        verification_status = mgr["hunter_data"].get("verification_status")

    subject = f"quick note re: {target_title} at {target_company}"
    body_text = net_bot.draft_manager_intro(
        manager_name=mgr.get("name") or "Hiring Lead",
        manager_title=mgr.get("title") or "Department Head",
        company=target_company,
        job_title=target_title,
        candidate_name=profile_data["candidate_name"],
        candidate_skills=profile_data["inferred_skills"],
    )

    dispatch_res = {
        "sent": False,
        "provider": "user_gmail_handoff",
        "note": "Send from your personal Gmail using the Review & Send in Gmail handoff to protect platform SMTP reputation.",
    }
    if payload.send_outreach and show_full_contact and mgr.get("email"):
        dispatch_res = email_service.send_outreach_email(
            to_email=mgr["email"],
            subject=subject,
            body_text=body_text,
        )

    return LinkedInPipelineResponse(
        linkedin_url=profile_data["linkedin_url"],
        linkedin_slug=profile_data["linkedin_slug"],
        candidate_name=profile_data["candidate_name"],
        inferred_role=inferred_role,
        inferred_skills=profile_data["inferred_skills"],
        enrichment_sources=profile_data["enrichment_sources"],
        decision_gate_passed=True,
        vacancies_found=len(jobs),
        jobs=jobs[:8],
        line_manager=mgr,
        email_verification_status=verification_status,
        outreach_subject=subject,
        outreach_body=body_text,
        dispatch_result=dispatch_res,
        connector_status=get_connector_status(),
        message=f"Resolved {len(jobs)} jobs from LinkedIn ID and matched decision maker at {target_company}.",
    )


@router.get("/matched-jobs", response_model=MatchedJobsResponse)
def get_matched_jobs(
    query: Optional[str] = None,
    platform: Optional[str] = None,
    location: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatchedJobsResponse:
    """
    Bot 3 Discovery Feed: Returns active GCC job postings across all industries,
    tailored directly to candidate's CV profile or explicit search query.
    Must be registered before GET /{application_id} so 'matched-jobs' is never parsed as a UUID.
    """
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    profile_name = (
        f"{getattr(profile, 'first_name', '') or ''} {getattr(profile, 'last_name', '') or ''}".strip()
        if profile
        else ""
    )
    candidate_name = profile_name or (current_user.email.split("@")[0] if current_user.email else "Candidate")
    target_title = (getattr(profile, "target_job_title", None) or "").strip()
    target_industry = (getattr(profile, "target_industry", None) or "").strip()
    candidate_headline = (
        target_title
        or getattr(profile, "headline", None)
        or "GCC Career Candidate"
    )

    items = [{**v, "is_catalog_sample": True} for v in _GCC_MULTI_INDUSTRY_VACANCIES]
    effective_query = (query or "").strip()
    profile_hint = target_title or target_industry

    if effective_query:
        q = effective_query.lower()
        q_words = [w for w in q.split() if len(w) > 2]
        filtered = [
            v for v in items
            if q in v["job_title"].lower()
            or q in v["company_name"].lower()
            or q in v["location"].lower()
            or q in v["description_snippet"].lower()
            or any(q in s.lower() for s in v["required_skills"])
            or (q_words and any(
                w in v["job_title"].lower()
                or w in v["description_snippet"].lower()
                or any(w in s.lower() for s in v["required_skills"])
                for w in q_words
            ))
        ]
        dyn = _build_dynamic_vacancies_for_query(
            effective_query,
            location if location and location.lower() != "all" else None,
            is_admin=bool(getattr(current_user, "is_admin", False)),
            profile=profile,
        )
        seen_keys = {(v["job_title"].lower(), v["company_name"].lower()) for v in filtered}
        items = filtered + [
            d for d in dyn if (d["job_title"].lower(), d["company_name"].lower()) not in seen_keys
        ]
    elif profile_hint:
        p_words = [w for w in profile_hint.lower().split() if len(w) > 2]
        prioritized = []
        others = []
        for v in items:
            hay = f"{v['job_title']} {v['description_snippet']} {' '.join(v['required_skills'])}".lower()
            if any(w in hay for w in p_words):
                prioritized.append(v)
            else:
                others.append(v)
        if len(prioritized) < 2:
            dyn = _build_dynamic_vacancies_for_query(
                profile_hint,
                location if location and location.lower() != "all" else None,
                is_admin=bool(getattr(current_user, "is_admin", False)),
                profile=profile,
            )
            seen_keys = {(v["job_title"].lower(), v["company_name"].lower()) for v in prioritized}
            prioritized.extend(
                d for d in dyn if (d["job_title"].lower(), d["company_name"].lower()) not in seen_keys
            )
        seen_all = {(v["job_title"].lower(), v["company_name"].lower()) for v in prioritized}
        items = prioritized + [v for v in others if (v["job_title"].lower(), v["company_name"].lower()) not in seen_all]

    if platform and platform.lower() != "all":
        p = platform.lower().strip()
        items = [v for v in items if v["platform"].lower() == p]

    if location and location.lower() != "all":
        loc = location.lower().strip()
        items = [v for v in items if loc in v["location"].lower()]

    for item in items:
        if item.pop("is_catalog_sample", False) and item.get("company_careers_url"):
            item["source_url"] = item["company_careers_url"]
            item["verified_live_label"] = "Official Careers Portal (Catalog Sample)"
        _apply_vacancy_scores(item, profile)

    vacancies = [MatchedJobVacancy(**item) for item in items]

    return MatchedJobsResponse(
        candidate_name=candidate_name,
        candidate_headline=candidate_headline,
        total_matched=len(vacancies),
        vacancies=vacancies,
    )


@router.post("/generate", response_model=DiscoveryGenerateResponse, status_code=status.HTTP_200_OK)
def generate_discovery_application(
    payload: DiscoveryGenerateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoveryGenerateResponse:
    """
    End-to-end 1-click generation from a discovered job card:
      - Admin (is_admin=True): 0 AED, unlimited bypass (supports optional candidate_override proxy).
      - 1st Free Unlock (free_unlocks_used == 0): 0 AED free bundle.
      - Subsequent Unlocks: uses 10 wallet credits if available, else returns payment_required=True.
    """
    enforce_rate_limit(request, scope="app_generate", limit=18, window_seconds=600, user_id=current_user.id)
    return _execute_discovery_generation(payload=payload, current_user=current_user, db=db)


def _validate_pack(assets, previous=()):
    required = {"cv", "cover_letter", "prep_pack", "brief"}
    ready = {a.asset_type for a in assets if a.is_current and a.id not in previous
             and (a.content_text or "").strip().lower() not in {"", "none", "null", "{}", "[]"}}
    if required - ready:
        raise HTTPException(502, "Incomplete application pack. No entitlement was used.")


def _generate_reserved(db, user, generate, **kwargs):
    with credit_service.pack_reservation(db, user.id) as (work, owner):
        result = generate(db=work, current_user=owner, **kwargs)
        delivery = work.info.get("pack_delivery")
    if delivery:
        app_id, options = delivery
        try:
            HeadBot(db).process_application_ready(db.get(JobApplication, app_id), **options)
        except Exception as exc:
            db.rollback()
            logger.warning("Pack saved but delivery failed for %s: %s", app_id, exc)
    return result


def _execute_discovery_generation(payload, current_user, db):
    return _generate_reserved(db, current_user, _build_discovery_pack, payload=payload)


def _build_discovery_pack(
    payload: DiscoveryGenerateRequest,
    current_user: User,
    db: Session,
) -> DiscoveryGenerateResponse:
    is_admin = bool(
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or getattr(current_user, "role", "") == "admin"
    )
    if payload.candidate_override is not None and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin accounts can generate applications on behalf of third-party candidates.",
        )

    override = payload.candidate_override
    profile: Any = None
    if override is None:
        profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
        is_complete, redirect_to = _is_verified_complete_profile(profile)
        if not is_complete:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "profile_required",
                    "message": "Please complete and verify your career profile before generating a tailored CV or application pack.",
                    "redirect_to": redirect_to,
                    "suggested_skills": _suggest_role_skills(payload.job_title),
                },
            )

    # Row-lock User to prevent concurrent first-free-unlock race exploits
    locked_user = db.query(User).populate_existing().filter(User.id == current_user.id).with_for_update().first()
    if locked_user is not None:
        current_user = locked_user

    has_sub = credit_service.has_active_subscription(current_user)
    is_first_free = (current_user.free_unlocks_used or 0) == 0
    wallet_credits = current_user.vacancy_credits or 0

    # Payment gate for post-free non-admin users without sufficient credits
    required_vac = 20 if (payload.add_manager and (current_user.contact_credits or 0) < 1) else 10
    if not is_admin and not has_sub and not is_first_free and wallet_credits < required_vac:
        gateway = PaymentGateway(db)
        provider = payload.provider or PaymentProvider.STRIPE
        if payload.add_manager:
            tier_key = "tier_bundle_with_manager_20"
            amount = Decimal("20.00")
        else:
            tier_key = "tier_single_unlock_10"
            amount = Decimal("10.00")
        checkout = gateway.create_checkout_session(
            user=current_user,
            provider=provider,
            plan_type=PlanType.STARTER,
            amount=amount,
            credits=10,
            currency="AED",
            purchase_tier=tier_key,
            add_manager=bool(payload.add_manager),
        )
        return DiscoveryGenerateResponse(
            application_id="",
            status="payment_required",
            is_unlocked=False,
            is_free=False,
            free_unlocks_used=current_user.free_unlocks_used or 0,
            apply_url=None,
            has_manager_addon=False,
            payment_required=True,
            checkout_url=checkout["checkout_url"],
            wallet_balance=wallet_credits,
            suggested_skills=_suggest_role_skills(payload.job_title),
            message=f"Free application already used. Checkout of {amount} AED (+ 1.50 AED fee) required to unlock.",
        )

    effective_delivery_email = (
        (payload.delivery_email or (override.email if override else None) or current_user.email or "")
        .strip()
    )

    if override is not None:
        # Build non-destructive in-memory proxy Profile so Admin's own Profile row is NEVER modified
        from bots.hunter_bot import _detect_job_domain

        verified_override = getattr(override, "verified_profile", None)
        override_photo_mode = getattr(override, "photo_mode", None) or (
            verified_override.photo_mode if verified_override is not None else "none"
        )
        if override_photo_mode == "none" and override.photo_data:
            # Backward compatibility if legacy callers send photo_data without photo_mode
            if "photo_mode" not in getattr(override, "model_fields_set", set()):
                override_photo_mode = "uploaded"
        override_photo_data = resolve_effective_photo_data(
            override_photo_mode,
            override.photo_data or (verified_override.photo_url if verified_override is not None else None),
        )
        if override_photo_data is None:
            override_photo_mode = "none"

        clean_name = _clean_person_name(
            (verified_override.full_name if verified_override and verified_override.full_name else override.full_name),
            fallback="Candidate",
        )
        parts = clean_name.split()
        first_name = parts[0]
        last_name = " ".join(parts[1:]) if len(parts) > 1 else ""

        raw_cv_text = (override.raw_cv_text or "").strip()
        exp_summary_text = (override.experience_summary or "").strip()
        qb = QuestionnaireBot(db)
        parsed_cv = qb._heuristic_parse_cv(raw_cv_text) if raw_cv_text else {}

        parsed_summary = normalize_resume_text(
            strip_placeholders(
                strip_white_label_artifacts(
                    str((verified_override.summary if verified_override and verified_override.summary else parsed_cv.get("summary")) or "")
                )
            )
        ).strip()
        if is_placeholder_text(parsed_summary):
            parsed_summary = ""

        override_work = (
            candidate_profile_to_work_history(verified_override)
            if verified_override is not None and verified_override.experience
            else getattr(override, "work_history", None)
        )
        if isinstance(override_work, list) and override_work:
            proxy_work_history = normalize_structured_cv({"work_history": override_work, "summary": parsed_summary}).get("work_history", [])
        else:
            proxy_work_history = list(parsed_cv.get("work_history") or [])

        if not proxy_work_history and exp_summary_text:
            parsed_exp_lines = qb._parse_work_history_lines(
                exp_summary_text.splitlines(),
                summary_text=parsed_summary,
            )
            if parsed_exp_lines:
                proxy_work_history = normalize_structured_cv(
                    {"work_history": parsed_exp_lines, "summary": parsed_summary}
                ).get("work_history", [])

        proxy_experience: list[dict[str, Any]] = []
        for w in proxy_work_history:
            highlights = list(w.get("highlights") or [])
            proxy_experience.append(
                {
                    "title": w.get("job_title") or "",
                    "job_title": w.get("job_title") or "",
                    "company": w.get("company") or "",
                    "city": w.get("city"),
                    "duration": w.get("duration") or "",
                    "start_date": w.get("start_date"),
                    "end_date": w.get("end_date"),
                    "is_current": bool(w.get("is_current")),
                    "highlights": highlights,
                    "details": "\n".join(highlights),
                }
            )
        if not proxy_experience and exp_summary_text:
            cleaned_exp_summary = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(exp_summary_text))
            ).strip()
            if cleaned_exp_summary and not is_placeholder_text(cleaned_exp_summary):
                proxy_experience = [{"title": "", "details": cleaned_exp_summary}]

        override_edu = getattr(override, "education", None) or getattr(override, "education_items", None)
        if isinstance(override_edu, list) and override_edu:
            proxy_education = normalize_structured_cv({"education_items": override_edu}).get("education_items", [])
        else:
            proxy_education = list(parsed_cv.get("education_items") or [])

        explicit_loc_set = "location" in getattr(override, "model_fields_set", set())
        verified_loc = (verified_override.location if verified_override is not None else "") or ""
        raw_loc_input = (
            str(override.location or "").strip()
            if explicit_loc_set and str(override.location or "").strip()
            else str(verified_loc or parsed_cv.get("current_location") or "").strip()
        )
        city_val, country_val, resolved_loc = resolve_candidate_location(
            raw_location=raw_loc_input,
            city=str(getattr(override, "city", None) or parsed_cv.get("city") or ""),
            country=str(getattr(override, "country", None) or parsed_cv.get("country") or ""),
            target_country=str(parsed_cv.get("target_country") or "AE"),
        )

        proxy_skills: list[str] = []
        seen_skills: set[str] = set()
        seed_skills = (
            list(verified_override.skills or [])
            if verified_override is not None and verified_override.skills
            else list(override.skills or [])
        )
        for sk in seed_skills + list(parsed_cv.get("skills") or []):
            s_clean = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(sk or "")))).strip()
            if s_clean and not is_placeholder_text(s_clean) and s_clean.lower() not in seen_skills:
                seen_skills.add(s_clean.lower())
                proxy_skills.append(s_clean)

        proxy_phone = str(override.phone or parsed_cv.get("phone") or "").strip()
        if proxy_phone == "+971 50 123 4567":
            proxy_phone = ""
        proxy_linkedin = str(override.linkedin_url or parsed_cv.get("linkedin_url") or "").strip() or None
        proxy_target_title = normalize_resume_text(
            strip_white_label_artifacts(str(override.target_job_title or parsed_cv.get("target_job_title") or payload.job_title))
        ).strip()
        domain_key = _detect_job_domain(proxy_target_title or payload.job_title)
        domain_labels = {
            "tech": "Technology & Software Engineering",
            "finance": "Finance & Accounting",
            "healthcare": "Healthcare & Clinical Services",
            "engineering": "Engineering & Construction",
            "sales_marketing": "Sales, Growth & Marketing",
            "operations": "Operations, Logistics & Corporate",
            "hospitality": "Hospitality & Culinary",
        }
        inferred_industry = domain_labels.get(domain_key)
        proxy_languages = list(parsed_cv.get("languages") or [])
        proxy_certs = list(parsed_cv.get("certifications") or [])
        proxy_refs = list(parsed_cv.get("references") or [])

        profile = SimpleNamespace(
            user_id=current_user.id,
            user=SimpleNamespace(email=(override.email or effective_delivery_email).strip()),
            first_name=first_name,
            last_name=last_name,
            phone=proxy_phone or None,
            city=city_val or None,
            country=country_val or None,
            current_location=resolved_loc or None,
            linkedin_url=proxy_linkedin,
            target_country=parsed_cv.get("target_country") or "AE",
            target_countries=[str(parsed_cv.get("target_country") or "AE").lower()],
            target_job_title=proxy_target_title,
            target_industry=inferred_industry,
            target_company_type="Corporate",
            headline=parsed_summary or proxy_target_title,
            summary=parsed_summary or None,
            skills=proxy_skills,
            transferable_skills=list(proxy_skills[:5]),
            languages=proxy_languages,
            certifications=proxy_certs,
            references=proxy_refs,
            work_history=proxy_work_history,
            education_history=proxy_education,
            experience=proxy_experience,
            education=proxy_education,
            raw_cv_text=raw_cv_text,
            raw_intake_answers={
                "summary": parsed_summary,
                "city": city_val,
                "country": country_val,
                "languages": proxy_languages,
                "certifications": proxy_certs,
                "references": proxy_refs,
                "photo_mode": override_photo_mode,
                "verified_profile": verified_override.model_dump() if verified_override is not None else None,
            },
            photo_mode=override_photo_mode,
            photo_data=override_photo_data,
        )

    resolved_apply_url = resolve_job_apply_url(
        company_name=payload.company_name,
        job_title=payload.job_title,
        publisher=payload.publisher or "",
        explicit_url=payload.source_url,
    )

    jd_text = (payload.job_description or "").strip()
    if len(jd_text) < 30:
        jd_text = f"{payload.job_title} at {payload.company_name} ({payload.location or 'UAE'}). {jd_text}".strip()

    matcher = MatcherBot(db)
    application = matcher.analyze_job(
        user=current_user,
        profile=profile,
        job_title=payload.job_title,
        company=payload.company_name,
        jd_text=jd_text,
        source_url=resolved_apply_url,
    )

    confirmed_clean = [
        str(s).strip() for s in (payload.confirmed_skills or []) if isinstance(s, str) and str(s).strip()
    ]
    if confirmed_clean:
        existing_skills = list(getattr(profile, "skills", None) or [])
        existing_lower = {s.lower() for s in existing_skills}
        for sk in confirmed_clean:
            if sk.lower() not in existing_lower:
                existing_skills.append(sk)
                existing_lower.add(sk.lower())
        profile.skills = existing_skills

        cur_matched = list(application.matched_skills or [])
        matched_lower = {s.lower() for s in cur_matched}
        for sk in confirmed_clean:
            if sk.lower() not in matched_lower:
                cur_matched.append(sk)
                matched_lower.add(sk.lower())
        application.matched_skills = cur_matched

        confirmed_lower = {s.lower() for s in confirmed_clean}
        application.missing_skills = [
            m for m in list(application.missing_skills or []) if str(m).strip().lower() not in confirmed_lower
        ]
        matcher.recalculate_fit_score(application, profile, jd_text)

    # Apply unlock billing rules
    is_free_unlock = False
    manager_addon_authorized = False
    manager_addon_skipped_no_credits = False
    addon_deducted_wallet: Optional[str] = None
    if is_admin:
        is_free_unlock = True
        if payload.add_manager:
            application.has_manager_addon = True
            manager_addon_authorized = True
    elif is_first_free:
        current_user.free_unlocks_used = 1
        is_free_unlock = True
        if payload.add_manager:
            if (current_user.contact_credits or 0) >= 1 and credit_service.deduct_contact_credits(
                db=db, user=current_user, amount=1, reason="unlock_manager_addon", reference_id=str(application.id)
            ):
                application.has_manager_addon = True
                manager_addon_authorized = True
                addon_deducted_wallet = "contact"
            elif not has_sub and (current_user.vacancy_credits or 0) >= 10 and credit_service.deduct_vacancy_credits(
                db=db, user=current_user, amount=10, reason="unlock_manager_addon", reference_id=str(application.id)
            ):
                application.has_manager_addon = True
                manager_addon_authorized = True
                addon_deducted_wallet = "vacancy"
            else:
                manager_addon_skipped_no_credits = True
        record_activity_event(
            db,
            "first_pack_generated",
            user_id=current_user.id,
            page_path="/dashboard",
        )
    elif not has_sub:
        deducted_ok = credit_service.deduct_vacancy_credits(
            db=db,
            user=current_user,
            amount=10,
            reason="unlock_application_bundle",
            reference_id=str(application.id),
        )
        if not deducted_ok:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient vacancy credits to unlock this application bundle.",
            )
        if payload.add_manager:
            if (current_user.contact_credits or 0) >= 1 and credit_service.deduct_contact_credits(
                db=db, user=current_user, amount=1, reason="unlock_manager_addon", reference_id=str(application.id)
            ):
                application.has_manager_addon = True
                manager_addon_authorized = True
                addon_deducted_wallet = "contact"
            elif credit_service.deduct_vacancy_credits(
                db=db, user=current_user, amount=10, reason="unlock_manager_addon", reference_id=str(application.id)
            ):
                application.has_manager_addon = True
                manager_addon_authorized = True
                addon_deducted_wallet = "vacancy"
    elif payload.add_manager:
        if (current_user.contact_credits or 0) >= 1 and credit_service.deduct_contact_credits(
            db=db, user=current_user, amount=1, reason="unlock_manager_addon", reference_id=str(application.id)
        ):
            application.has_manager_addon = True
            manager_addon_authorized = True
            addon_deducted_wallet = "contact"

    line_manager_payload = None
    drafted_intro = None
    followup_intro = None
    candidate_display_name = f"{profile.first_name} {profile.last_name}".strip() or "Candidate"

    if payload.add_manager and (is_admin or manager_addon_authorized):
        network_bot = NetworkBot(db)
        line_manager_payload = network_bot.find_line_manager(
            company_name=payload.company_name,
            job_title=payload.job_title,
        ) or {"contact_status": "no_verified_contact_found", "verification_tier": "unavailable"}
        if line_manager_payload:
            contact_found = (
                line_manager_payload.get("contact_status") != "no_verified_contact_found"
                and bool(line_manager_payload.get("name"))
            )
            if not contact_found and not is_admin:
                # Never keep user credits when no verified hiring-manager contact exists
                refunded_addon = False
                if addon_deducted_wallet == "contact":
                    refunded_addon = credit_service.refund_contact_credit_idempotent(
                        db=db,
                        user=current_user,
                        amount=1,
                        reason="manager_contact_unavailable_refund",
                        reference_id=f"{application.id}:addon_refund",
                        application_reference_id=str(application.id),
                    )
                elif addon_deducted_wallet == "vacancy":
                    credit_service.grant_credits_package(
                        db=db,
                        user=current_user,
                        vacancy_amount=10,
                        reason="manager_contact_unavailable_refund",
                        reference_id=f"{application.id}:addon_refund",
                    )
                    refunded_addon = True
                application.has_manager_addon = False
                application.has_unlocked_manager = False
                line_manager_payload["credit_refunded"] = refunded_addon

            skills_list = list(profile.skills or [])
            mgr_name_for_draft = line_manager_payload.get("name") or "Hiring Team"
            mgr_title_for_draft = line_manager_payload.get("title") or "Direct Manager"
            drafted_intro = network_bot.draft_manager_intro(
                manager_name=mgr_name_for_draft,
                manager_title=mgr_title_for_draft,
                company=payload.company_name,
                job_title=payload.job_title,
                candidate_name=candidate_display_name,
                candidate_skills=skills_list,
            )
            followup_intro = network_bot.draft_followup_email(
                manager_name=mgr_name_for_draft,
                company=payload.company_name,
                job_title=payload.job_title,
                candidate_name=candidate_display_name,
            )

    if override is not None:
        stored_lm = dict(line_manager_payload or {})
        stored_lm["document_language"] = payload.language
        stored_lm["proxy_candidate"] = {
            "full_name": candidate_display_name,
            "email": override.email,
            "delivery_email": effective_delivery_email,
            "photo_mode": getattr(profile, "photo_mode", "none"),
            "photo_data": getattr(profile, "photo_data", None),
            "location": getattr(profile, "current_location", None) or "",
            "city": getattr(profile, "city", None) or "",
            "country": getattr(profile, "country", None) or "",
            "phone": getattr(profile, "phone", None) or "",
            "linkedin_url": getattr(profile, "linkedin_url", None) or "",
            "target_job_title": override.target_job_title,
        }
        application.line_manager_info = stored_lm
        application.has_unlocked_manager = bool(
            line_manager_payload
            and line_manager_payload.get("contact_status") != "no_verified_contact_found"
            and line_manager_payload.get("name")
        )
    elif line_manager_payload:
        stored_lm = dict(line_manager_payload)
        stored_lm["document_language"] = payload.language
        application.line_manager_info = stored_lm
        application.has_unlocked_manager = bool(
            line_manager_payload.get("contact_status") != "no_verified_contact_found"
            and line_manager_payload.get("name")
        )
    elif payload.language != "en":
        application.line_manager_info = {"document_language": payload.language}

    application.is_unlocked = True
    application.unlocked_at = datetime.now(timezone.utc)
    application.application_status = "unlocked"
    application.apply_url = resolved_apply_url
    application.status = ApplicationStatus.PREPARING
    db.commit()
    db.refresh(application)
    db.refresh(current_user)

    cv_header_meta = {
        k: str(v).strip()
        for k, v in {
            "visa": payload.cv_visa_label,
            "availability": payload.cv_availability,
            "languages": payload.cv_languages,
        }.items()
        if v and str(v).strip()
    }

    # Synthesize all 4 assets synchronously and dispatch 5-attachment email bundle
    prep_bot: Optional[PrepBot] = None
    try:
        prep_bot = PrepBot(db)
        prep_bot.generate_package(
            current_user,
            profile,
            application,
            language=payload.language,
            cv_header_meta=cv_header_meta or None,
        )
        db.refresh(application)
        _validate_pack(application.assets)
        db.info["pack_delivery"] = (application.id, dict(
            recipient_email=effective_delivery_email,
            candidate_name_override=candidate_display_name if override is not None else None,
            photo_data_override=getattr(profile, "photo_data", None) if override is not None else None,
        ))
    except Exception as exc:
        record_bot_failure(
            "PrepHeadPipeline",
            exc,
            context=f"application_id={application.id}",
            route="/api/v1/applications/generate",
        )
        raise HTTPException(502, "Pack generation failed. No entitlement was used.") from exc


    db.refresh(application)

    current_assets = [
        a for a in (application.assets or [])
        if getattr(a, "is_current", True)
    ]
    cv_asset_obj = next((a for a in current_assets if getattr(a, "asset_type", "") == "cv"), None)
    tailored_cv_str = (getattr(cv_asset_obj, "content_text", "") or "") if cv_asset_obj else ""
    raw_cv_str = override.raw_cv_text if (override and override.raw_cv_text) else ""
    ats_breakdown = compute_ats_breakdown(
        profile=profile,
        job_title=payload.job_title,
        jd_text=jd_text,
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        tailored_cv_text=tailored_cv_str,
        raw_cv_text=raw_cv_str,
    )
    truth_lock = compute_truth_lock_diff(
        profile=profile,
        job_title=payload.job_title,
        jd_text=jd_text,
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        tailored_cv_text=tailored_cv_str,
        raw_cv_text=raw_cv_str,
    )
    visa_feas = enrich_expat_job_listing(
        {
            "job_title": payload.job_title,
            "job_description": jd_text,
            "location": payload.location or "UAE",
        },
        candidate_role=payload.job_title,
        candidate_skills=list(getattr(profile, "skills", None) or []),
        visa_status=getattr(profile, "visa_status", None),
        nationality=getattr(profile, "nationality", None),
    ).get("visa_feasibility_note")

    if cv_asset_obj is not None and cv_asset_obj.ats_score != ats_breakdown["ats_keyword_coverage"]:
        cv_asset_obj.ats_score = ats_breakdown["ats_keyword_coverage"]

    app_score_status = (
        "scored"
        if (application.fit_score is not None or ats_breakdown["ats_keyword_coverage"] is not None)
        else "insufficient_data"
    )
    application.ats_keyword_coverage = ats_breakdown["ats_keyword_coverage"]
    application.score_status = app_score_status
    db.commit()
    db.refresh(application)
    current_assets = [
        a for a in (application.assets or [])
        if getattr(a, "is_current", True)
    ]

    assets_payload = [PreparedAssetResponse.model_validate(a) for a in current_assets]
    existing_profile_skills_lower = {
        str(s).strip().lower()
        for s in (getattr(profile, "skills", None) or [])
        if str(s).strip()
    }
    suggested_skills_for_display = [
        s for s in _suggest_role_skills(payload.job_title)
        if s.lower() not in existing_profile_skills_lower
    ]

    return DiscoveryGenerateResponse(
        application_id=str(application.id),
        status=application.status.value if hasattr(application.status, "value") else str(application.status),
        is_unlocked=True,
        is_free=is_free_unlock,
        free_unlocks_used=current_user.free_unlocks_used or 0,
        application_status=application.application_status or "unlocked",
        applied_at=application.applied_at,
        language=payload.language,
        apply_url=resolved_apply_url,
        has_manager_addon=bool(application.has_manager_addon),
        payment_required=False,
        wallet_balance=current_user.vacancy_credits or 0,
        fit_score=application.fit_score,
        job_fit_score=application.fit_score,
        ats_keyword_coverage=ats_breakdown["ats_keyword_coverage"],
        baseline_ats_score=ats_breakdown["baseline_ats_score"],
        tailored_ats_score=ats_breakdown["tailored_ats_score"],
        score_status=app_score_status,
        matched_keywords=ats_breakdown["matched_keywords"],
        added_keywords=truth_lock["added_keywords"],
        diff_highlights=truth_lock["diff_highlights"],
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        suggested_skills=suggested_skills_for_display,
        assets=assets_payload,
        revision_count=int(getattr(application, "revision_count", 0) or 0),
        revisions_remaining=max(0, 1 - int(getattr(application, "revision_count", 0) or 0)),
        verification_warnings=list(getattr(prep_bot, "last_verification_warnings", None) or []),
        unlocked_at=application.unlocked_at,
        visa_feasibility_note=visa_feas,
        company_brief_cached=bool(getattr(prep_bot, "last_brief_cached", False)),
        line_manager=line_manager_payload,
        drafted_message=drafted_intro,
        followup_message=followup_intro,
        delivery_email=effective_delivery_email,
        message=(
            f"Admin Proxy: Tailored white-label package generated at 0 AED for {candidate_display_name}."
            if override is not None
            else (
                "Admin Bypass: Tailored application package unlocked at 0 AED."
                if is_admin
                else "1st Job Application unlocked FREE! Tailored CV, Cover Letter & Prep Pack are ready. Note: Line Manager add-on requires credits or 10 AED checkout and was not included."
                if is_free_unlock and manager_addon_skipped_no_credits
                else "1st Job Application unlocked FREE! Tailored CV, Cover Letter & Prep Pack are ready."
                if is_free_unlock
                else "Application package generated and unlocked!"
            )
        ),
    )


@router.get("/{application_id}", response_model=ApplicationDetailResponse)
def get_application_detail(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplication:
    """Returns application details populated with current active assets."""
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )
    return application


@router.post("/{application_id}/find-manager")
def find_application_manager(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    DISCOVER LINE MANAGER:
    If the user is Free, returns a preview with Manager's Name and Title,
    masking the LinkedIn URL and Email with requires_payment: true and price: 1.00.
    If the user is Pro, Admin, or already unlocked, returns unmasked contact details.
    """
    is_pro = (
        current_user.subscription_tier == PlanType.PRO_MONTHLY
        or current_user.subscription_tier == "pro_monthly"
    )
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)

    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    # Call NetworkBot
    network_bot = NetworkBot(db)
    job = application.job_posting
    manager_info = network_bot.find_line_manager(
        company_name=job.company_name if job else "Company",
        job_title=job.job_title if job else "Role",
    ) or {}

    contact_unavailable = (
        manager_info.get("contact_status") == "no_verified_contact_found"
        or not manager_info.get("name")
    )
    application.line_manager_info = manager_info
    db.commit()
    db.refresh(application)

    is_unlocked = application.has_unlocked_manager or is_pro or is_admin
    is_fallback = bool(manager_info.get("is_fallback", False))
    verification_tier = str(manager_info.get("verification_tier") or "unavailable")
    if contact_unavailable:
        note = "No verified contact found — use official careers portal or LinkedIn search."
    elif is_fallback:
        note = "(Fallback: Executive level)"
    else:
        note = None

    if contact_unavailable:
        return {
            "name": None,
            "manager_name": None,
            "title": manager_info.get("title", "Hiring Team"),
            "linkedin_url": None,
            "linkedin_profile_url": None,
            "linkedin_search_url": manager_info.get("linkedin_search_url"),
            "official_careers_url": manager_info.get("official_careers_url"),
            "email": None,
            "manager_email": None,
            "contact_status": "no_verified_contact_found",
            "verification_tier": verification_tier,
            "mx_valid": manager_info.get("mx_valid"),
            "mx_status_label": manager_info.get("mx_status_label"),
            "email_pattern": None,
            "verification_status": manager_info.get("verification_status"),
            "is_fallback": is_fallback,
            "is_synthesized": False,
            "requires_payment": False,
            "price": 0.0,
            "note": note,
        }

    # Paywall: free users must not have unmasked contact channels persisted.
    if not is_unlocked:
        application.line_manager_info = {
            "name": manager_info.get("name"),
            "manager_name": manager_info.get("name"),
            "title": manager_info.get("title", "Direct Manager"),
            "contact_status": manager_info.get("contact_status"),
            "verification_tier": verification_tier,
            "official_careers_url": manager_info.get("official_careers_url"),
            "linkedin_search_url": manager_info.get("linkedin_search_url"),
            "is_fallback": is_fallback,
            "is_synthesized": False,
            "verification_status": manager_info.get("verification_status"),
            "note": note,
        }
        db.commit()
        db.refresh(application)

    if is_unlocked:
        return {
            "name": manager_info.get("name"),
            "manager_name": manager_info.get("name"),
            "title": manager_info.get("title", "Direct Manager"),
            "linkedin_url": manager_info.get("linkedin_url"),
            "linkedin_profile_url": manager_info.get("linkedin_profile_url") or manager_info.get("linkedin_url"),
            "linkedin_search_url": manager_info.get("linkedin_search_url"),
            "official_careers_url": manager_info.get("official_careers_url"),
            "email": manager_info.get("email"),
            "manager_email": manager_info.get("email"),
            "contact_status": manager_info.get("contact_status"),
            "verification_tier": verification_tier,
            "mx_valid": manager_info.get("mx_valid"),
            "mx_status_label": manager_info.get("mx_status_label"),
            "email_pattern": manager_info.get("email_pattern"),
            "verification_status": manager_info.get("verification_status"),
            "is_fallback": is_fallback,
            "is_synthesized": False,
            "requires_payment": False,
            "price": 0.0,
            "note": note,
        }
    else:
        # Free user preview: mask contact channels
        return {
            "name": manager_info.get("name"),
            "manager_name": manager_info.get("name"),
            "title": manager_info.get("title", "Direct Manager"),
            "linkedin_url": None,
            "linkedin_profile_url": None,
            "linkedin_search_url": manager_info.get("linkedin_search_url"),
            "official_careers_url": manager_info.get("official_careers_url"),
            "email": None,
            "manager_email": None,
            "contact_status": manager_info.get("contact_status"),
            "verification_tier": verification_tier,
            "is_fallback": is_fallback,
            "is_synthesized": False,
            "requires_payment": True,
            "price": 1.00,
            "note": note,
        }


@router.post("/{application_id}/draft-manager-message", response_model=ManagerMessageResponse)
def draft_direct_manager_message(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    profile: Profile = Depends(get_current_user_profile),
    db: Session = Depends(get_db),
) -> ManagerMessageResponse:
    """
    PREMIUM GATE:
    Drafts a personalized 3-sentence direct outreach message to the line manager
    using Gemini. References the specific role and connects candidate strengths.
    Requires 'pro_monthly' subscription tier OR admin privileges.
    """
    is_pro = (
        current_user.subscription_tier == PlanType.PRO_MONTHLY
        or current_user.subscription_tier == "pro_monthly"
    )
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)

    if not (is_pro or is_admin):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Upgrade to Pro to unlock the Line Manager Finder and message hiring managers directly.",
        )

    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    # If line manager wasn't already stored, discover it now
    job = application.job_posting
    network_bot = NetworkBot(db)
    if not application.line_manager_info and job:
        application.line_manager_info = network_bot.find_line_manager(
            company_name=job.company_name,
            job_title=job.job_title,
        )
        db.commit()
        db.refresh(application)

    manager = application.line_manager_info or {}
    candidate_name = f"{profile.first_name} {profile.last_name}".strip() or "Candidate"
    
    # Extract candidate skills from profile or application match
    skills_list = profile.skills if profile and profile.skills else (application.matched_skills or [])
    candidate_skills = ", ".join(skills_list) if isinstance(skills_list, list) else str(skills_list)

    message = network_bot.draft_manager_intro(
        manager_name=manager.get("name", "Hiring Manager"),
        manager_title=manager.get("title", "Direct Manager"),
        company=job.company_name if job else "Company",
        job_title=job.job_title if job else "Role",
        candidate_name=candidate_name,
        candidate_skills=candidate_skills,
    )
    followup_message = network_bot.draft_followup_email(
        manager_name=manager.get("name", "Hiring Manager"),
        company=job.company_name if job else "Company",
        job_title=job.job_title if job else "Role",
        candidate_name=candidate_name,
    )

    return ManagerMessageResponse(
        message=message,
        followup_message=followup_message,
        line_manager=manager,
    )


@router.post("/{application_id}/preview-manager", response_model=ManagerPreviewResponse)
def preview_line_manager_endpoint(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ManagerPreviewResponse:
    """
    PREVIEW DECISION MAKER:
    Discovers the direct line manager and returns ONLY Name and Title.
    If hierarchy fallback was used, appends note: "(Fallback: Executive level)".
    Does NOT return LinkedIn URL or work email.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    job = application.job_posting
    company_name = job.company_name if job else "Company"
    job_title = job.job_title if job else "Role"

    network_bot = NetworkBot(db)
    manager_info = network_bot.find_line_manager(
        company_name=company_name,
        job_title=job_title,
    ) or {}

    is_admin_or_unlocked = (
        application.has_unlocked_manager
        or getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
    )
    contact_unavailable = (
        manager_info.get("contact_status") == "no_verified_contact_found"
        or not manager_info.get("name")
    )
    verification_tier = str(manager_info.get("verification_tier") or "unavailable")
    if is_admin_or_unlocked:
        application.line_manager_info = manager_info
    else:
        application.line_manager_info = {
            "name": manager_info.get("name"),
            "manager_name": manager_info.get("name"),
            "title": manager_info.get("title", "Hiring Team"),
            "contact_status": manager_info.get("contact_status", "no_verified_contact_found"),
            "verification_tier": verification_tier,
            "official_careers_url": manager_info.get("official_careers_url"),
            "linkedin_search_url": manager_info.get("linkedin_search_url"),
            "is_fallback": bool(manager_info.get("is_fallback", False)),
            "is_synthesized": False,
            "verification_status": manager_info.get("verification_status"),
        }
    db.commit()
    db.refresh(application)

    is_fallback = bool(manager_info.get("is_fallback", False))
    if contact_unavailable:
        note = "No verified contact found — use official careers portal or LinkedIn search."
    elif is_fallback:
        note = "(Fallback: Executive level)"
    else:
        note = None

    return ManagerPreviewResponse(
        name=None if contact_unavailable else manager_info.get("name"),
        manager_name=None if contact_unavailable else manager_info.get("name"),
        title=manager_info.get("title", "Hiring Team"),
        contact_status=str(manager_info.get("contact_status") or "no_verified_contact_found"),
        verification_tier=verification_tier if verification_tier in {"source_verified", "inferred_unverified", "domain_mx_only", "unavailable"} else "unavailable",
        official_careers_url=manager_info.get("official_careers_url"),
        linkedin_search_url=manager_info.get("linkedin_search_url"),
        is_fallback=is_fallback,
        note=note,
        has_unlocked_manager=application.has_unlocked_manager,
    )


@router.post("/{application_id}/unlock-manager", response_model=ManagerUnlockResponse)
def unlock_line_manager_endpoint(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ManagerUnlockResponse:
    """
    $1 MICRO-TRANSACTION PAYWALL:
    Deducts 1 credit ($1) via credit_service to unlock the hiring manager's
    verified LinkedIn URL / work email and a tailored 3-sentence outreach message.
    If no verified contact is found (no_verified_contact_found), never keeps the credit:
    automatically restores it once cleanly (idempotent) and returns search/careers alternatives.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.with_for_update().first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    existing_refund_tx = (
        db.query(UnlockTransaction)
        .filter(
            UnlockTransaction.user_id == current_user.id,
            UnlockTransaction.application_id == application.id,
            UnlockTransaction.status == "refunded",
        )
        .order_by(UnlockTransaction.created_at.desc())
        .first()
    )

    # 1. Micro-transaction balance check & deduction (never bypassed by PRO_MONTHLY)
    legacy_wallet = (current_user.contact_credits or 0) < 1
    has_deducted = False
    if not application.has_unlocked_manager and not is_admin:
        if existing_refund_tx is None:
            success = credit_service.deduct_contact_credits(
                db=db,
                user=current_user,
                amount=1,
                reason="unlock_line_manager", commit=False,
                reference_id=str(application.id),
            )
            if not success:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail="Insufficient credits to unlock manager contact details. 1 credit ($1) required. Please purchase contact credits (10 AED) or upgrade.",
                )
            has_deducted = True
        else:
            # Retry after an unavailable lookup: verify balance before charging, avoid double-charge/double-refund
            has_balance = (current_user.contact_credits or 0) >= 1 or (current_user.credits or 0) >= 1
            if not has_balance:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail="Insufficient credits to unlock manager contact details. 1 credit ($1) required. Please purchase contact credits (10 AED) or upgrade.",
                )
    elif is_admin:
        has_deducted = False

    # 2. Call Apollo/Hunter/X-Ray via NetworkBot
    job = application.job_posting
    network_bot = NetworkBot(db)
    company_name = job.company_name if job else "Company"
    job_title = job.job_title if job else "Role"

    manager = network_bot.find_line_manager(
        company_name=company_name,
        job_title=job_title,
    )

    # 3. Handle unavailable contact -> Idempotently refund credit and return explicit unavailable state
    contact_unavailable = (
        not manager
        or manager.get("contact_status") == "no_verified_contact_found"
        or not manager.get("name")
    )
    if contact_unavailable:
        mgr_dict = manager if isinstance(manager, dict) else {}
        verification_tier = str(mgr_dict.get("verification_tier") or "unavailable")
        if verification_tier not in {"domain_mx_only", "unavailable"}:
            verification_tier = "unavailable"

        application.line_manager_info = mgr_dict or {
            "contact_status": "no_verified_contact_found",
            "verification_tier": verification_tier,
            "name": None,
            "manager_name": None,
            "email": None,
            "manager_email": None,
            "linkedin_url": None,
            "linkedin_profile_url": None,
            "official_careers_url": mgr_dict.get("official_careers_url"),
            "linkedin_search_url": mgr_dict.get("linkedin_search_url"),
        }
        application.has_unlocked_manager = False

        credit_refunded = False
        tx_id_str: Optional[str] = None
        if has_deducted:
            tx = UnlockTransaction(
                user_id=current_user.id,
                application_id=application.id,
                amount=Decimal("1.00"),
                currency="USD",
                status="refunded",
                apollo_data=mgr_dict.get("apollo_data") or {"error": "no_decision_maker_found"},
                hunter_data=mgr_dict.get("hunter_data") or {"error": "no_verified_contact_found"},
            )
            db.add(tx)
            db.flush()
            tx_id_str = str(tx.id)
            credit_refunded = credit_service.refund_contact_credit_idempotent(
                db=db,
                user=current_user,
                amount=1,
                reason="manager_contact_unavailable_refund",
                reference_id=tx_id_str,
                legacy_wallet=legacy_wallet,
                application_reference_id=str(application.id),
            )
            if not credit_refunded:
                db.rollback()
                raise HTTPException(status_code=500, detail="Contact unlock rolled back.")
        else:
            db.commit()
            tx_id_str = str(existing_refund_tx.id) if existing_refund_tx else None

        return ManagerUnlockResponse(
            name=None,
            manager_name=None,
            title=str(mgr_dict.get("title") or job_title or "Hiring Team"),
            linkedin_url=None,
            linkedin_profile_url=None,
            linkedin_search_url=mgr_dict.get("linkedin_search_url"),
            official_careers_url=mgr_dict.get("official_careers_url"),
            email=None,
            manager_email=None,
            contact_status="no_verified_contact_found",
            verification_tier=verification_tier,  # type: ignore[arg-type]
            mx_valid=mgr_dict.get("mx_valid"),
            mx_status_label=mgr_dict.get("mx_status_label"),
            email_pattern=None,
            verification_status=mgr_dict.get("verification_status", verification_tier),
            drafted_message="",
            followup_message=None,
            is_fallback=bool(mgr_dict.get("is_fallback", False)),
            credit_refunded=credit_refunded,
            message=(
                "No verified contact found — your contact credit was automatically restored."
                if credit_refunded
                else "No verified contact found — no credit was charged."
            ),
            transaction_id=tx_id_str,
        )

    # If a retry now succeeded after an earlier unavailable refund, deduct 1 credit cleanly now
    if not application.has_unlocked_manager and not is_admin and not has_deducted:
        success = credit_service.deduct_contact_credits(
            db=db,
            user=current_user,
            amount=1,
            reason="unlock_line_manager", commit=False,
            reference_id=str(application.id),
        )
        if not success:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient credits to unlock manager contact details. 1 credit ($1) required. Please purchase contact credits (10 AED) or upgrade.",
            )

    # 4. Successful Unlock -> Record Transaction & Update DB
    application.line_manager_info = manager
    application.has_unlocked_manager = True
    db.commit()
    db.refresh(application)

    tx = UnlockTransaction(
        user_id=current_user.id,
        application_id=application.id,
        amount=Decimal("1.00"),
        currency="USD",
        status="success",
        apollo_data=manager.get("apollo_data") or {},
        hunter_data=manager.get("hunter_data") or {},
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    candidate_name = f"{profile.first_name} {profile.last_name}".strip() if profile else "Candidate"
    skills_list = profile.skills if profile and profile.skills else (application.matched_skills or [])
    candidate_skills = ", ".join(skills_list) if isinstance(skills_list, list) else str(skills_list)

    # 5. Draft 3-sentence intro message with Gemini
    mgr_name = manager.get("name")
    mgr_title = manager.get("title") or "Direct Manager"
    drafted_message = network_bot.draft_manager_intro(
        manager_name=mgr_name,
        manager_title=mgr_title,
        company=company_name,
        job_title=job_title,
        candidate_name=candidate_name,
        candidate_skills=candidate_skills,
    )
    followup_message = network_bot.draft_followup_email(
        manager_name=mgr_name,
        company=company_name,
        job_title=job_title,
        candidate_name=candidate_name,
    )

    verification_tier = str(manager.get("verification_tier") or "inferred_unverified")
    if verification_tier not in {"source_verified", "inferred_unverified", "domain_mx_only", "unavailable"}:
        verification_tier = "inferred_unverified"

    return ManagerUnlockResponse(
        name=mgr_name,
        manager_name=mgr_name,
        title=mgr_title,
        linkedin_url=manager.get("linkedin_url"),
        linkedin_profile_url=manager.get("linkedin_profile_url") or manager.get("linkedin_url"),
        linkedin_search_url=manager.get("linkedin_search_url"),
        official_careers_url=manager.get("official_careers_url"),
        email=manager.get("email"),
        manager_email=manager.get("email"),
        contact_status=str(manager.get("contact_status") or verification_tier),
        verification_tier=verification_tier,  # type: ignore[arg-type]
        mx_valid=manager.get("mx_valid"),
        mx_status_label=manager.get("mx_status_label"),
        email_pattern=manager.get("email_pattern"),
        verification_status=manager.get("verification_status"),
        drafted_message=drafted_message,
        followup_message=followup_message,
        is_fallback=bool(manager.get("is_fallback", False)),
        credit_refunded=False,
        transaction_id=str(tx.id),
    )


@router.post("/{application_id}/unlock", response_model=ApplicationUnlockResponse)
def unlock_application_bundle(
    application_id: UUID,
    payload: ApplicationUnlockRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationUnlockResponse:
    """
    Unlocks the complete job application bundle:
    - Unlock #1 (free_unlocks_used == 0): 100% FREE (0 AED).
      Unlocks ATS CV (PDF + DOCX), Cover Letter (PDF + DOCX with photo),
      Prep Pack PDF, and direct apply_url.
      Line Manager add-on requires 1 contact credit or 10 AED checkout (+ 1.50 AED fee).
    - Active Pro Unlimited subscription: Unlocks application bundles without deducting vacancy credits.
      Line Manager add-on requires 1 contact credit or 10 AED checkout (+ 1.50 AED fee).
    - Subsequent non-subscription unlocks: Deducts 10 vacancy credits (or 20 with Line Manager add-on
      when no contact credit is available), or creates a 10 AED / 20 AED checkout (+ 1.50 AED fee).
    """
    is_admin = bool(
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or getattr(current_user, "role", "") == "admin"
    )
    # Row-lock User to prevent concurrent free-unlock double-claim race conditions
    locked_user = db.query(User).populate_existing().filter(User.id == current_user.id).with_for_update().first()
    if locked_user is not None:
        current_user = locked_user

    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.populate_existing().with_for_update().first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    job = application.job_posting
    apply_url = resolve_job_apply_url(
        company_name=job.company_name if job else "",
        job_title=job.job_title if job else "",
        explicit_url=(job.source_url if job and job.source_url else application.apply_url),
    )

    # Already unlocked check
    if application.is_unlocked:
        return ApplicationUnlockResponse(
            application_id=str(application.id),
            is_unlocked=True,
            is_free=False,
            free_unlocks_used=current_user.free_unlocks_used or 0,
            apply_url=application.apply_url or apply_url,
            has_manager_addon=bool(application.has_manager_addon),
            payment_required=False,
            wallet_balance=current_user.vacancy_credits or 0,
            message="Application bundle is already unlocked.",
        )

    # 0. Admin 100% Free & Unlimited Bypass
    if is_admin:
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.apply_url = apply_url
        if payload.add_manager:
            application.has_manager_addon = True

        db.commit()
        db.refresh(application)

        try:
            head_bot = HeadBot(db)
            head_bot.process_application_ready(application)
        except Exception as exc:
            logger.warning(f"Failed to dispatch package email on admin unlock: {exc}")

        return ApplicationUnlockResponse(
            application_id=str(application.id),
            is_unlocked=True,
            is_free=True,
            free_unlocks_used=current_user.free_unlocks_used or 0,
            apply_url=apply_url,
            has_manager_addon=bool(application.has_manager_addon),
            payment_required=False,
            wallet_balance=current_user.vacancy_credits or 0,
            message="Admin Bypass: Application bundle and manager unlocked with 0 AED fee.",
        )

    has_sub = credit_service.has_active_subscription(current_user)

    # Check availability before spending a wallet balance on a bundle add-on.
    include_manager = payload.add_manager
    if include_manager and ((current_user.contact_credits or 0) >= 1 or (
        current_user.free_unlocks_used and not has_sub and (current_user.vacancy_credits or 0) >= 20
    )):
        contact = NetworkBot(db).find_line_manager(
            company_name=job.company_name if job else "Company",
            job_title=job.job_title if job else "Role",
        ) or {"contact_status": "no_verified_contact_found", "verification_tier": "unavailable"}
        include_manager = bool(contact.get("name")) and contact.get("contact_status") != "no_verified_contact_found"
        if not include_manager:
            application.line_manager_info = contact

    # 1. First Unlock is 100% Free
    if (current_user.free_unlocks_used or 0) == 0:
        current_user.free_unlocks_used = 1
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.application_status = "unlocked"
        application.apply_url = apply_url
        
        # Check if user requested manager add-on
        if include_manager:
            if (current_user.contact_credits or 0) >= 1:
                if not credit_service.deduct_contact_credits(
                    db=db,
                    user=current_user,
                    amount=1,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id), commit=False,
                ):
                    db.rollback()
                    raise HTTPException(409, "Credit balance changed. Please retry.")
                application.has_manager_addon = True
                application.line_manager_info = contact
                application.has_unlocked_manager = True
            else:
                # Add-on requires 10 AED payment
                gateway = PaymentGateway(db)
                checkout = gateway.create_checkout_session(
                    user=current_user,
                    provider=payload.provider or PaymentProvider.STRIPE,
                    plan_type=PlanType.STARTER,
                    amount=Decimal("10.00"),
                    credits=0,
                    currency="AED",
                    purchase_tier="tier_manager_addon_10",
                    application_id=str(application.id),
                    add_manager=True,
                )
                db.commit()
                return ApplicationUnlockResponse(
                    application_id=str(application.id),
                    is_unlocked=True,
                    is_free=True,
                    free_unlocks_used=1,
                    apply_url=apply_url,
                    has_manager_addon=False,
                    payment_required=True,
                    checkout_url=checkout["checkout_url"],
                    wallet_balance=current_user.vacancy_credits or 0,
                    message="First application bundle unlocked for free! Checkout created for UAE Line Manager add-on.",
                )

        record_activity_event(
            db,
            "first_pack_generated",
            user_id=current_user.id,
            page_path="/dashboard",
        )
        db.commit()
        db.refresh(application)
        db.refresh(current_user)

        # Trigger HeadBot email notification
        try:
            head_bot = HeadBot(db)
            head_bot.process_application_ready(application)
        except Exception as exc:
            logger.warning(f"Failed to dispatch package email on free unlock: {exc}")

        return ApplicationUnlockResponse(
            application_id=str(application.id),
            is_unlocked=True,
            is_free=True,
            free_unlocks_used=current_user.free_unlocks_used,
            apply_url=apply_url,
            has_manager_addon=bool(application.has_manager_addon),
            payment_required=False,
            wallet_balance=current_user.vacancy_credits or 0,
            message="Congratulations! Your first application bundle has been unlocked for free.",
        )

    # 1b. Active Pro Monthly Subscription unlocks application packs without vacancy credit deduction
    if has_sub:
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.application_status = "unlocked"
        application.apply_url = apply_url

        if include_manager:
            if (current_user.contact_credits or 0) >= 1 and credit_service.deduct_contact_credits(
                db=db,
                user=current_user,
                amount=1,
                reason="unlock_manager_addon",
                reference_id=str(application.id), commit=False,
            ):
                application.has_manager_addon = True
                application.line_manager_info = contact
                application.has_unlocked_manager = True
            else:
                gateway = PaymentGateway(db)
                checkout = gateway.create_checkout_session(
                    user=current_user,
                    provider=payload.provider or PaymentProvider.STRIPE,
                    plan_type=PlanType.STARTER,
                    amount=Decimal("10.00"),
                    credits=0,
                    currency="AED",
                    purchase_tier="tier_manager_addon_10",
                    application_id=str(application.id),
                    add_manager=True,
                )
                db.commit()
                return ApplicationUnlockResponse(
                    application_id=str(application.id),
                    is_unlocked=True,
                    is_free=False,
                    free_unlocks_used=current_user.free_unlocks_used or 0,
                    apply_url=apply_url,
                    has_manager_addon=False,
                    payment_required=True,
                    checkout_url=checkout["checkout_url"],
                    wallet_balance=current_user.vacancy_credits or 0,
                    message="Application bundle unlocked under Pro Unlimited. Checkout created for UAE Line Manager add-on.",
                )

        db.commit()
        db.refresh(application)
        try:
            head_bot = HeadBot(db)
            head_bot.process_application_ready(application)
        except Exception as exc:
            logger.warning(f"Failed to dispatch package email on Pro unlock: {exc}")

        return ApplicationUnlockResponse(
            application_id=str(application.id),
            is_unlocked=True,
            is_free=False,
            free_unlocks_used=current_user.free_unlocks_used or 0,
            apply_url=apply_url,
            has_manager_addon=bool(application.has_manager_addon),
            payment_required=False,
            wallet_balance=current_user.vacancy_credits or 0,
            message="Application bundle unlocked with your Pro Unlimited subscription.",
        )

    # 2. Subsequent Unlocks: Check Wallet Credits (10 Credits = 10 AED)
    user_credits = current_user.vacancy_credits or 0
    has_sufficient_for_request = user_credits >= (
        20 if (include_manager and (current_user.contact_credits or 0) < 1) else 10
    )
    if has_sufficient_for_request:
        if not credit_service.deduct_vacancy_credits(
            db=db,
            user=current_user,
            amount=10,
            reason="unlock_application_bundle",
            reference_id=str(application.id), commit=False,
        ):
            db.rollback()
            raise HTTPException(409, "Credit balance changed. Please retry.")
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.apply_url = apply_url

        if include_manager:
            if (current_user.contact_credits or 0) >= 1:
                if not credit_service.deduct_contact_credits(
                    db=db,
                    user=current_user,
                    amount=1,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id), commit=False,
                ):
                    db.rollback()
                    raise HTTPException(409, "Credit balance changed. Please retry.")
                application.has_manager_addon = True
                application.line_manager_info = contact
                application.has_unlocked_manager = True
            elif user_credits >= 20:  # 10 for job + 10 for manager
                if not credit_service.deduct_vacancy_credits(
                    db=db,
                    user=current_user,
                    amount=10,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id), commit=False,
                ):
                    db.rollback()
                    raise HTTPException(409, "Credit balance changed. Please retry.")
                application.has_manager_addon = True
                application.line_manager_info = contact
                application.has_unlocked_manager = True

        db.commit()
        db.refresh(application)
        db.refresh(current_user)

        try:
            head_bot = HeadBot(db)
            head_bot.process_application_ready(application)
        except Exception as exc:
            logger.warning(f"Failed to dispatch package email on credit unlock: {exc}")

        return ApplicationUnlockResponse(
            application_id=str(application.id),
            is_unlocked=True,
            is_free=False,
            free_unlocks_used=current_user.free_unlocks_used or 0,
            apply_url=apply_url,
            has_manager_addon=bool(application.has_manager_addon),
            payment_required=False,
            wallet_balance=current_user.vacancy_credits or 0,
            message="Application bundle unlocked using 10 wallet credits.",
        )

    # 3. Insufficient Credits -> Direct Checkout (10 AED or 20 AED bundled)
    gateway = PaymentGateway(db)
    provider = payload.provider or PaymentProvider.STRIPE
    if payload.add_manager:
        tier_key = "tier_bundle_with_manager_20"
        amount = Decimal("20.00")
    else:
        tier_key = "tier_single_unlock_10"
        amount = Decimal("10.00")

    checkout = gateway.create_checkout_session(
        user=current_user,
        provider=provider,
        plan_type=PlanType.STARTER,
        amount=amount,
        credits=10,
        currency="AED",
        purchase_tier=tier_key,
        application_id=str(application.id),
        add_manager=bool(payload.add_manager),
    )

    return ApplicationUnlockResponse(
        application_id=str(application.id),
        is_unlocked=False,
        is_free=False,
        free_unlocks_used=current_user.free_unlocks_used or 0,
        apply_url=None,
        has_manager_addon=False,
        payment_required=True,
        checkout_url=checkout["checkout_url"],
        wallet_balance=user_credits,
        message=f"Insufficient credits. Payment of {amount} AED required to unlock application bundle.",
    )



def _call_simulation_llm(prompt: str) -> str:
    """Calls Gemini model with fallback for tough interviewer simulation."""
    if not settings.GEMINI_API_KEY:
        return "Could you elaborate on how your specific background qualifies you for this role?"

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    for model in ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash"]:
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
            )
            text = (response.text or "").strip()
            if text:
                return text
        except Exception as exc:
            err_str = str(exc).lower()
            if "404" in err_str or "not found" in err_str or "429" in err_str or "quota" in err_str:
                continue
            time.sleep(0.5)

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return (response.text or "").strip()
    except Exception:
        return "That is an interesting perspective, but how would you measure the direct business impact of that decision in high-stakes GCC conditions?"


@router.post("/{application_id}/simulate-reply", response_model=SimulationReplyResponse)
def simulate_interview_reply(
    application_id: UUID,
    payload: SimulationReplyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationReplyResponse:
    """
    ASSESSMENT PREP PACK: SIMULATION MODE (FREE FOR ALL USERS)
    AI outputs questions as text (user reads them), user answers by voice (converted to text),
    AI continues with follow-up questions based on the text.
    Prompt: "You are a tough industry expert interviewing a candidate.
    Based on the conversation history, ask a follow-up question or challenge their answer. Keep responses under 3 sentences."
    """
    enforce_rate_limit(request, scope="app_simulate_reply", limit=45, window_seconds=600, user_id=current_user.id)
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    job = application.job_posting
    company_name = job.company_name if job else "Company"
    job_title = job.job_title if job else "Target Role"
    jd_snippet = job.description_text[:1200] if (job and job.description_text) else ""

    history = payload.conversation_history or []
    user_msg = (payload.user_message or "").strip()

    # Initial opening scenario question if simulation just started
    if not history and (not user_msg or user_msg.upper() == "START_SIMULATION"):
        prompt = (
            f"You are a tough industry expert interviewing a candidate for the role of {job_title} at {company_name}.\n"
            f"Job Description context: {jd_snippet}\n"
            "Ask the first challenging scenario question to begin the interview. Keep your response under 3 sentences."
        )
    else:
        # Build formatted conversation history
        history_formatted = []
        for msg in history:
            role = msg.get("role", "assistant")
            speaker = "Interviewer" if role in ("assistant", "interviewer") else "Candidate"
            content = msg.get("content", msg.get("text", "")).strip()
            if content:
                history_formatted.append(f"{speaker}: {content}")
        if user_msg:
            history_formatted.append(f"Candidate: {user_msg}")

        history_text = "\n".join(history_formatted)

        prompt = (
            "You are a tough industry expert interviewing a candidate. "
            "Based on the conversation history, ask a follow-up question or challenge their answer. "
            "Keep responses under 3 sentences.\n\n"
            f"Target Position: {job_title} at {company_name}\n"
            f"Job Context:\n{jd_snippet}\n\n"
            f"Conversation History:\n{history_text}\n\n"
            "Interviewer Follow-up Question or Challenge (under 3 sentences):"
        )

    reply_text = _call_simulation_llm(prompt)
    return SimulationReplyResponse(
        response=reply_text,
        application_id=str(application_id),
    )


@router.get("/{application_id}/download-pdf/{asset_type}")
def download_asset_pdf_endpoint(
    application_id: UUID,
    asset_type: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Directly compiles and downloads a professional ATS-formatted PDF for the requested asset.
    Supported asset_types: cv, cover_letter, prep_pack, brief.
    """
    enforce_rate_limit(request, scope="app_export", limit=35, window_seconds=600, user_id=current_user.id)
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    # Paywall: job-pack PDF downloads require an unlocked application
    if not is_admin and not application.is_unlocked:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "payment_required": True,
                "tier": "tier_single_unlock_10",
                "message": "Unlock this application pack to export ATS documents.",
            },
        )

    asset_type_clean = asset_type.lower().strip()
    matching_assets = [
        a for a in application.assets
        if (a.asset_type.value if hasattr(a.asset_type, "value") else str(a.asset_type)).lower() == asset_type_clean
        and getattr(a, "is_current", True)
        and a.content_text
    ]
    if not matching_assets:
        matching_assets = [
            a for a in application.assets
            if (a.asset_type.value if hasattr(a.asset_type, "value") else str(a.asset_type)).lower() == asset_type_clean
            and a.content_text
        ]
    matching_assets.sort(key=lambda a: int(getattr(a, "version", 1) or 1), reverse=True)
    target_asset = matching_assets[0] if matching_assets else None

    if not target_asset or not target_asset.content_text:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset '{asset_type}' not found or not yet generated.",
        )

    job = application.job_posting
    job_title = job.job_title if job else "Position"
    company_name = job.company_name if job else "Company"

    owner_user = application.user or db.query(User).filter(User.id == application.user_id).first()
    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    (
        is_proxy,
        proxy_meta,
        candidate_name,
        proxy_photo,
        candidate_location,
        candidate_phone,
        candidate_email,
        candidate_linkedin,
    ) = _resolve_asset_candidate_context(application, profile, owner_user)
    effective_photo_mode = proxy_meta.get("photo_mode") if is_proxy else (getattr(profile, "photo_mode", None) if profile else None)
    ats_score = target_asset.ats_score

    pdf_bytes = _call_with_supported_kwargs(
        generate_asset_pdf,
        asset_type=asset_type_clean,
        content_text=target_asset.content_text,
        target_role=job_title,
        target_company=company_name,
        candidate_name=candidate_name,
        ats_score=ats_score,
        photo_data=proxy_photo,
        photo_mode=effective_photo_mode,
        cv_data=target_asset.content_json,
        candidate_location=candidate_location,
        candidate_phone=candidate_phone,
        candidate_email=candidate_email,
        candidate_linkedin=candidate_linkedin,
    )

    filename = format_white_label_filename(
        candidate_name,
        job_title if asset_type_clean != "cover_letter" else company_name,
        doc_kind=asset_type_clean,
        ext="pdf",
    )
    record_activity_event(
        db,
        "pack_downloaded",
        user_id=current_user.id,
        page_path=f"/applications/{application.id}",
    )
    db.commit()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.get("/{application_id}/download-docx/{asset_type}")
def download_asset_docx_endpoint(
    application_id: UUID,
    asset_type: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Downloads a white-labeled Word (.docx) document for CV or Cover Letter."""
    enforce_rate_limit(request, scope="app_export", limit=35, window_seconds=600, user_id=current_user.id)
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    # Paywall: job-pack DOCX downloads require an unlocked application
    if not is_admin and not application.is_unlocked:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "payment_required": True,
                "tier": "tier_single_unlock_10",
                "message": "Unlock this application pack to export ATS documents.",
            },
        )

    asset_type_clean = asset_type.lower().strip()
    if asset_type_clean not in ("cv", "cover_letter"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="DOCX supported for 'cv' and 'cover_letter'.")

    matching_docx = [
        a for a in application.assets
        if (a.asset_type.value if hasattr(a.asset_type, "value") else str(a.asset_type)).lower() == asset_type_clean
        and getattr(a, "is_current", True)
        and a.content_text
    ]
    if not matching_docx:
        matching_docx = [
            a for a in application.assets
            if (a.asset_type.value if hasattr(a.asset_type, "value") else str(a.asset_type)).lower() == asset_type_clean
            and a.content_text
        ]
    matching_docx.sort(key=lambda a: int(getattr(a, "version", 1) or 1), reverse=True)
    target_asset = matching_docx[0] if matching_docx else None
    if not target_asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Asset '{asset_type}' not found.")

    job = application.job_posting
    job_title = job.job_title if job else "Position"
    company_name = job.company_name if job else "Company"
    owner_user = application.user or db.query(User).filter(User.id == application.user_id).first()
    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    (
        is_proxy,
        proxy_meta,
        candidate_name,
        proxy_photo,
        candidate_location,
        candidate_phone,
        candidate_email,
        _candidate_linkedin,
    ) = _resolve_asset_candidate_context(application, profile, owner_user)
    effective_photo_mode = proxy_meta.get("photo_mode") if is_proxy else (getattr(profile, "photo_mode", None) if profile else None)

    if asset_type_clean == "cv":
        docx_bytes = _call_with_supported_kwargs(
            generate_cv_docx,
            content_text=target_asset.content_text,
            candidate_name=candidate_name,
            target_role=job_title,
            target_company=company_name,
            cv_data=target_asset.content_json,
        )
    else:
        docx_bytes = _call_with_supported_kwargs(
            generate_cover_letter_docx,
            content_text=target_asset.content_text,
            candidate_name=candidate_name,
            target_role=job_title,
            target_company=company_name,
            photo_data=proxy_photo,
            photo_mode=effective_photo_mode,
            candidate_location=candidate_location,
            candidate_phone=candidate_phone,
            candidate_email=candidate_email,
        )

    filename = format_white_label_filename(
        candidate_name,
        job_title if asset_type_clean != "cover_letter" else company_name,
        doc_kind=asset_type_clean,
        ext="docx",
    )
    record_activity_event(
        db,
        "pack_downloaded",
        user_id=current_user.id,
        page_path=f"/applications/{application.id}",
    )
    db.commit()
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(docx_bytes)),
        },
    )


@router.patch("/{application_id}/status", response_model=JobApplicationResponse)
def update_application_pipeline_status(
    application_id: UUID,
    payload: ApplicationStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplication:
    """
    Updates interactive application tracker stage:
      unlocked -> applied -> followup_sent -> interview -> offer
    Records applied_at timestamp when transitioning to 'applied'.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    application.application_status = payload.application_status
    if payload.application_status == "applied":
        if application.applied_at is None:
            application.applied_at = datetime.now(timezone.utc)
    elif payload.application_status == "followup_sent":
        if application.status == ApplicationStatus.PACKAGE_READY:
            application.status = ApplicationStatus.OUTREACH_SENT
        lm = dict(application.line_manager_info) if isinstance(application.line_manager_info, dict) else {}
        lm["outreach_sent_at"] = datetime.now(timezone.utc).isoformat()
        application.line_manager_info = lm

    db.commit()
    db.refresh(application)
    return application


@router.post("/{application_id}/revise", response_model=DiscoveryGenerateResponse)
def revise_application_bundle(
    application_id: UUID,
    payload: ApplicationReviseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoveryGenerateResponse:
    return _generate_reserved(db, current_user, _build_revision, application_id=application_id, payload=payload)


def _build_revision(application_id, payload, current_user, db):
    """
    Regenerates an unlocked application bundle using the user's latest Profile/CV.
    Policy: 1 free revision allowed within 30 days of unlocked_at; subsequent
    revisions or revisions after 30 days cost 10 vacancy credits (or 402 payment).
    """
    is_admin = (
        bool(getattr(current_user, "is_admin", False))
        or bool(getattr(current_user, "is_superuser", False))
        or getattr(current_user, "role", "") == "admin"
    )
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    if not application.is_unlocked and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unlock this application before requesting a revision.",
        )

    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate profile not found. Complete onboarding before revising.",
        )

    unlocked_ref = application.unlocked_at or application.created_at or datetime.now(timezone.utc)
    if unlocked_ref.tzinfo is None:
        unlocked_ref = unlocked_ref.replace(tzinfo=timezone.utc)
    within_30_days = (datetime.now(timezone.utc) - unlocked_ref) <= timedelta(days=30)
    current_revisions = int(getattr(application, "revision_count", 0) or 0)
    is_free_revision = is_admin or (within_30_days and current_revisions < 1)

    if not is_free_revision:
        if (current_user.vacancy_credits or 0) >= 10:
            credit_service.deduct_vacancy_credits(
                db=db,
                user=current_user,
                amount=10,
                reason="revise_application_bundle",
                reference_id=str(application.id),
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Your 1 free 30-day revision has been used or expired. Top up 10 credits (10 AED) to regenerate this pack.",
            )

    application.revision_count = current_revisions + 1
    lm_info = dict(application.line_manager_info) if isinstance(application.line_manager_info, dict) else {}
    lm_info["document_language"] = payload.language
    application.line_manager_info = lm_info
    db.commit()
    db.refresh(application)

    previous = {asset.id for asset in application.assets}
    prep_bot = PrepBot(db)
    prep_bot.generate_package(current_user, profile, application, language=payload.language)
    db.refresh(application)
    _validate_pack(application.assets, previous)
    db.info["pack_delivery"] = (application.id, {})

    db.refresh(application)
    db.refresh(current_user)

    job = application.job_posting
    job_title = (job.job_title if job else None) or "Target Role"
    company_name = (job.company_name if job else None) or "Company"
    jd_text = (job.description_text if job else None) or f"{job_title} at {company_name}"
    location_text = (job.location if job else None) or getattr(profile, "current_location", None) or "UAE"

    current_assets = [
        a for a in (application.assets or [])
        if getattr(a, "is_current", True)
    ]
    cv_asset_obj = next((a for a in current_assets if getattr(a, "asset_type", "") == "cv"), None)
    tailored_cv_str = (getattr(cv_asset_obj, "content_text", "") or "") if cv_asset_obj else ""
    ats_breakdown = compute_ats_breakdown(
        profile=profile,
        job_title=job_title,
        jd_text=jd_text,
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        tailored_cv_text=tailored_cv_str,
    )
    truth_lock = compute_truth_lock_diff(
        profile=profile,
        job_title=job_title,
        jd_text=jd_text,
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        tailored_cv_text=tailored_cv_str,
    )
    visa_feas = enrich_expat_job_listing(
        {
            "job_title": job_title,
            "job_description": jd_text,
            "location": location_text,
        },
        candidate_role=job_title,
        candidate_skills=list(getattr(profile, "skills", None) or []),
        visa_status=getattr(profile, "visa_status", None),
        nationality=getattr(profile, "nationality", None),
    ).get("visa_feasibility_note")

    if cv_asset_obj is not None and cv_asset_obj.ats_score != ats_breakdown["ats_keyword_coverage"]:
        cv_asset_obj.ats_score = ats_breakdown["ats_keyword_coverage"]

    app_score_status = (
        "scored"
        if (application.fit_score is not None or ats_breakdown["ats_keyword_coverage"] is not None)
        else "insufficient_data"
    )
    application.ats_keyword_coverage = ats_breakdown["ats_keyword_coverage"]
    application.score_status = app_score_status
    db.commit()
    db.refresh(application)
    current_assets = [
        a for a in (application.assets or [])
        if getattr(a, "is_current", True)
    ]

    assets_payload = [PreparedAssetResponse.model_validate(a) for a in current_assets]
    new_rev_count = int(getattr(application, "revision_count", 0) or 0)

    return DiscoveryGenerateResponse(
        application_id=str(application.id),
        status=application.status.value if hasattr(application.status, "value") else str(application.status),
        is_unlocked=True,
        is_free=is_free_revision,
        free_unlocks_used=current_user.free_unlocks_used or 0,
        application_status=application.application_status or "unlocked",
        applied_at=application.applied_at,
        language=payload.language,
        apply_url=application.apply_url or (job.source_url if job else None),
        has_manager_addon=bool(application.has_manager_addon),
        payment_required=False,
        wallet_balance=current_user.vacancy_credits or 0,
        fit_score=application.fit_score,
        job_fit_score=application.fit_score,
        ats_keyword_coverage=ats_breakdown["ats_keyword_coverage"],
        baseline_ats_score=ats_breakdown["baseline_ats_score"],
        tailored_ats_score=ats_breakdown["tailored_ats_score"],
        score_status=app_score_status,
        matched_keywords=ats_breakdown["matched_keywords"],
        added_keywords=truth_lock["added_keywords"],
        diff_highlights=truth_lock["diff_highlights"],
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        assets=assets_payload,
        revision_count=new_rev_count,
        revisions_remaining=max(0, 1 - new_rev_count),
        unlocked_at=application.unlocked_at,
        visa_feasibility_note=visa_feas,
        company_brief_cached=bool(getattr(prep_bot, "last_brief_cached", False)),
        delivery_email=current_user.email,
        message=(
            f"Free 30-day revision complete (revision {new_rev_count} of 1). Updated white-label pack emailed to you."
            if is_free_revision
            else "Revised white-label pack generated using 10 wallet credits and emailed to you."
        ),
    )


@router.post("/{application_id}/email", status_code=status.HTTP_200_OK)
def email_application_package(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Emails the comprehensive application package (ATS CV, Cover Letter, Direct Job Link,
    Executive Brief, Assessment Q&A, Hiring Manager Preview) with attached PDFs to candidate.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    if not is_admin and not application.is_unlocked:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "payment_required": True,
                "tier": "tier_single_unlock_10",
                "message": "Unlock this application pack to email ATS documents.",
            },
        )

    job = application.job_posting
    company_name = job.company_name if job else "Target Employer"
    job_title = job.job_title if job else "Target Position"
    source_url = job.source_url if (job and job.source_url) else ""

    # Ensure line manager info is populated or predicted
    mgr_info = application.line_manager_info
    if not mgr_info:
        try:
            network_bot = NetworkBot(db)
            mgr_info = network_bot.find_line_manager(
                company_name=company_name,
                job_title=job_title,
            ) or {}
            # Paywall: do not persist unmasked contact channels for locked managers
            if application.has_unlocked_manager or is_admin:
                application.line_manager_info = mgr_info
            else:
                application.line_manager_info = {
                    "name": mgr_info.get("name", "Hiring Manager"),
                    "title": mgr_info.get("title", "Direct Manager"),
                    "is_fallback": bool(mgr_info.get("is_fallback", False)),
                    "is_synthesized": bool(mgr_info.get("is_synthesized", False)),
                }
            db.commit()
            db.refresh(application)
        except Exception as e:
            logger.warning(f"Failed to auto-lookup line manager for email: {e}")
            mgr_info = {"name": "Hiring Manager", "title": f"Head of {job_title}"}

    owner_user = application.user or db.query(User).filter(User.id == application.user_id).first() or current_user
    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    (
        is_proxy,
        proxy_meta,
        candidate_name,
        photo_val,
        _candidate_location,
        _candidate_phone,
        _candidate_email,
        _candidate_linkedin,
    ) = _resolve_asset_candidate_context(application, profile, owner_user)
    recipient_addr = (proxy_meta.get("delivery_email") or owner_user.email).strip()
    current_assets = [a for a in application.assets if getattr(a, "is_current", True)] or list(application.assets)

    job_payload = {
        "job_title": job_title,
        "company_name": company_name,
        "source_url": source_url,
    }
    if is_proxy:
        EmailService.send_proxy_application_bundle(
            email=recipient_addr,
            application_id=str(application.id),
            assets=current_assets,
            job_info=job_payload,
            candidate_name=candidate_name,
            photo_data=photo_val,
            manager_info=mgr_info,
        )
    else:
        EmailService.send_package_email(
            email=recipient_addr,
            application_id=str(application.id),
            assets=current_assets,
            job_info=job_payload,
            manager_info=mgr_info,
            has_unlocked_manager=application.has_unlocked_manager,
            candidate_name=candidate_name,
            photo_data=photo_val,
        )

    # Record delivery log in EmailDeliveryLog
    try:
        from models import EmailDeliveryLog
        log_entry = EmailDeliveryLog(
            user_id=application.user_id,
            application_id=application.id,
            recipient_email=recipient_addr,
            status="sent",
            attempt_count=1,
        )
        db.add(log_entry)
        db.commit()
    except Exception as exc:
        logger.warning(f"Failed to record EmailDeliveryLog: {exc}")

    return {
        "status": "success",
        "message": f"Application package with attached PDFs dispatched to {recipient_addr}",
        "application_id": str(application.id),
    }


@router.post("/{application_id}/mark-outreach", status_code=status.HTTP_200_OK)
def mark_outreach_sent_endpoint(
    application_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Marks the job application outreach as sent and logs the timestamp.
    Updates application.status to OUTREACH_SENT and records outreach_sent_at in line_manager_info.
    """
    from datetime import datetime, timedelta, timezone

    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    application.status = ApplicationStatus.OUTREACH_SENT

    lm_info = dict(application.line_manager_info or {})
    lm_info["outreach_sent_at"] = now_iso
    application.line_manager_info = lm_info

    db.commit()
    db.refresh(application)

    return {
        "status": "outreach_sent",
        "outreach_sent_at": now_iso,
        "message": "Outreach marked as sent.",
    }




# ==============================================================================
# GCC MULTI-INDUSTRY MATCHED VACANCIES ENGINE (Bot 3 Discovery Feed)
# ==============================================================================

_GCC_MULTI_INDUSTRY_VACANCIES = [
    {
        "id": "gcc-tech-careem-01",
        "job_title": "Full Stack Software Engineer (Python / TypeScript)",
        "company_name": "Careem",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 22,000 - 30,000 / mo + Equity, Health & Relocation",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Full%20Stack%20Software%20Engineer%20Careem&location=Dubai",
        "company_careers_url": "https://www.careem.com/en-ae/careers/",
        "required_skills": ["Python", "TypeScript", "React", "Next.js", "PostgreSQL", "Docker"],
        "transferable_strengths": ["Distributed API delivery", "Cloud scalability", "End-to-end product ownership"],
        "description_snippet": "Careem is hiring a Full Stack Software Engineer to build high-throughput mobility, fintech, and super-app services across MENA using Python, TypeScript, and cloud-native infrastructure.",
        "full_description": """Role: Full Stack Software Engineer (Python / TypeScript)
Company: Careem
Location: Dubai Internet City, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Key Responsibilities:
- Design, build, and scale resilient backend APIs and modern React/Next.js interfaces serving millions of MENA users.
- Collaborate with Product, Data, and DevOps teams to ship low-latency, tested releases with high observability.
- Optimize PostgreSQL queries, caching layers, and containerized CI/CD deployments.

Ideal Candidate Profile:
- 3+ years building production web applications in Python/FastAPI or Node/TypeScript and React.
- Strong grounding in relational databases, automated testing, and cloud architecture.""",
        "hiring_manager_teaser": "Engineering Manager - Careem",
    },
    {
        "id": "gcc-ai-g42-02",
        "job_title": "AI / Machine Learning Engineer - Enterprise Platforms",
        "company_name": "G42",
        "platform": "LinkedIn",
        "location": "Abu Dhabi, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 26,000 - 36,000 / mo + Annual Bonus & Medical",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=AI%20Engineer%20G42&location=Abu%20Dhabi",
        "company_careers_url": "https://www.g42.ai/careers",
        "required_skills": ["Python", "Machine Learning", "LLM Systems", "FastAPI", "Kubernetes", "SQL"],
        "transferable_strengths": ["Production AI pipelines", "Data engineering rigor", "Model evaluation"],
        "description_snippet": "G42 Abu Dhabi is seeking an AI / ML Engineer to architect enterprise generative AI workflows, RAG pipelines, and scalable inference services across regional cloud deployments.",
        "full_description": """Role: AI / Machine Learning Engineer - Enterprise Platforms
Company: G42
Location: Masdar City, Abu Dhabi, UAE
Platform Source: LinkedIn GCC Careers

Key Responsibilities:
- Build, fine-tune, and evaluate LLM and predictive ML pipelines for healthcare, finance, and smart-city clients.
- Deploy inference microservices on Kubernetes with strict latency, security, and audit guarantees.""",
        "hiring_manager_teaser": "Head of AI Engineering - G42",
    },
    {
        "id": "gcc-fin-enbd-03",
        "job_title": "Senior Financial Accountant - IFRS & Corporate Reporting",
        "company_name": "Emirates NBD",
        "platform": "Bayt",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 18,000 - 25,000 / mo + Housing & Banking Benefits",
        "source_url": "https://www.bayt.com/en/uae/jobs/?keyword=Senior+Financial+Accountant",
        "company_careers_url": "https://www.emiratesnbd.com/en/careers",
        "required_skills": ["IFRS", "Financial Modeling", "VAT Compliance", "ERP Reconciliation", "Audit Readiness"],
        "transferable_strengths": ["Month-end close leadership", "GCC tax governance", "Executive reporting"],
        "description_snippet": "Emirates NBD seeks a qualified Senior Financial Accountant (CPA/ACCA/CA) to lead IFRS statutory reporting, UAE Corporate Tax/VAT reconciliations, and audit controls.",
        "full_description": """Role: Senior Financial Accountant - IFRS & Corporate Reporting
Company: Emirates NBD
Location: DIFC / Deira HQ, Dubai, UAE
Platform Source: Bayt

Key Responsibilities:
- Own monthly, quarterly, and annual IFRS financial statements and variance commentary.
- Coordinate FTA VAT/Corporate Tax filings and external Big-4 statutory audits.""",
        "hiring_manager_teaser": "Finance Controller - Emirates NBD",
    },
    {
        "id": "gcc-eng-emaar-04",
        "job_title": "Civil / MEP Project Engineer - Commercial Developments",
        "company_name": "Emaar Properties",
        "platform": "Indeed",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 16,000 - 23,000 / mo + Transport & Medical",
        "source_url": "https://ae.indeed.com/jobs?q=Civil+MEP+Project+Engineer+Emaar",
        "company_careers_url": "https://properties.emaar.com/en/careers/",
        "required_skills": ["AutoCAD", "Revit / BIM", "QA/QC", "HSE Compliance", "Project Scheduling"],
        "transferable_strengths": ["Contractor milestone tracking", "BOQ cost control", "Site handover delivery"],
        "description_snippet": "Emaar Properties is recruiting a Civil / MEP Project Engineer to oversee consultant drawings, site QA/QC inspections, HSE compliance, and contractor delivery across flagship UAE developments.",
        "full_description": """Role: Civil / MEP Project Engineer - Commercial Developments
Company: Emaar Properties
Location: Downtown Dubai, UAE
Platform Source: Indeed UAE

Key Responsibilities:
- Review AutoCAD/Revit BIM shop drawings, material submittals, and method statements.
- Track contractor KPIs, RFIs, QA/QC inspections, and authority approvals through final handover.""",
        "hiring_manager_teaser": "Engineering Director - Emaar Properties",
    },
    {
        "id": "gcc-health-ccad-05",
        "job_title": "Registered Nurse (DHA / DOH Licensed) - Acute & Specialty Care",
        "company_name": "Cleveland Clinic Abu Dhabi",
        "platform": "LinkedIn",
        "location": "Abu Dhabi, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 13,000 - 18,500 / mo + Accommodation, Flight & CME",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Registered%20Nurse%20Cleveland%20Clinic%20Abu%20Dhabi",
        "company_careers_url": "https://www.clevelandclinicabudhabi.ae/en/careers",
        "required_skills": ["Patient Care", "DOH / DHA License", "EMR Documentation", "JCI Standards", "BLS / ACLS"],
        "transferable_strengths": ["Multidisciplinary triage", "Medication safety compliance", "High-acuity care"],
        "description_snippet": "Cleveland Clinic Abu Dhabi is hiring DOH/DHA-eligible Registered Nurses committed to JCI patient safety standards, accurate EMR charting, and compassionate inpatient care.",
        "full_description": """Role: Registered Nurse (DHA / DOH Licensed) - Acute & Specialty Care
Company: Cleveland Clinic Abu Dhabi
Location: Al Maryah Island, Abu Dhabi, UAE
Platform Source: LinkedIn GCC Careers

Key Responsibilities:
- Deliver evidence-based bedside nursing care, clinical assessments, and patient education.
- Maintain strict JCI, infection control, and EMR documentation accuracy alongside attending physicians.""",
        "hiring_manager_teaser": "Nursing Director - Cleveland Clinic Abu Dhabi",
    },
    {
        "id": "gcc-sales-maf-06",
        "job_title": "Enterprise B2B Sales & Growth Manager",
        "company_name": "Majid Al Futtaim",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 18,000 - 26,000 / mo + Commission & Benefits",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Enterprise%20B2B%20Sales%20Manager%20Dubai",
        "company_careers_url": "https://www.majidalfuttaim.com/en/careers",
        "required_skills": ["B2B Sales", "Pipeline Management", "CRM", "Contract Negotiation", "Account Growth"],
        "transferable_strengths": ["Enterprise quota attainment", "C-level stakeholder pitches", "Commercial structuring"],
        "description_snippet": "Majid Al Futtaim is hiring an Enterprise B2B Sales & Growth Manager to expand commercial partnerships, manage executive deal cycles, and drive recurring revenue across GCC accounts.",
        "full_description": """Role: Enterprise B2B Sales & Growth Manager
Company: Majid Al Futtaim
Location: Mall of the Emirates Corporate HQ, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Key Responsibilities:
- Build and close strategic B2B accounts across retail, digital ecosystems, and enterprise loyalty.
- Own CRM forecasting, commercial proposals, and multi-year SLA renewals.""",
        "hiring_manager_teaser": "Head of Sales - Majid Al Futtaim",
    },
    {
        "id": "gcc-ops-dpworld-07",
        "job_title": "Supply Chain & Logistics Operations Specialist",
        "company_name": "DP World",
        "platform": "Naukrigulf",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 14,000 - 20,000 / mo + Medical & Annual Bonus",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Supply%20Chain%20Operations%20DP%20World",
        "company_careers_url": "https://www.dpworld.com/careers",
        "required_skills": ["Supply Chain", "ERP / SAP", "Freight & Customs", "Inventory Control", "SLA Management"],
        "transferable_strengths": ["Port & warehouse throughput", "Vendor cost negotiation", "KPI dashboarding"],
        "description_snippet": "DP World Jebel Ali is seeking a Supply Chain & Logistics Operations Specialist to optimize inbound/outbound freight coordination, customs clearance, and vendor SLAs.",
        "full_description": """Role: Supply Chain & Logistics Operations Specialist
Company: DP World
Location: Jebel Ali Free Zone (JAFZA), Dubai, UAE
Platform Source: Naukrigulf

Key Responsibilities:
- Coordinate multi-modal shipments, port documentation, and 3PL warehouse turnarounds.
- Track OTIF KPIs, resolve bottlenecks, and optimize freight/storage unit costs.""",
        "hiring_manager_teaser": "Operations Manager - DP World",
    },
    {
        "id": "gcc-pm-talabat-08",
        "job_title": "Product Manager - Consumer & Merchant Experience",
        "company_name": "Talabat",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 24,000 - 33,000 / mo + Equity & Hybrid Policy",
        "source_url": "https://www.linkedin.com/jobs/search/?keywords=Product%20Manager%20Talabat%20Dubai",
        "company_careers_url": "https://careers.deliveryhero.com/talabat",
        "required_skills": ["Product Management", "Product Discovery", "SQL / Analytics", "A/B Testing", "Agile Roadmaps"],
        "transferable_strengths": ["Funnel conversion gains", "Cross-squad alignment", "Customer research"],
        "description_snippet": "Talabat seeks a Product Manager to own experimentation, checkout conversion, and merchant workflow tools in close partnership with Engineering, Design, and Operations.",
        "full_description": """Role: Product Manager - Consumer & Merchant Experience
Company: Talabat
Location: City Walk, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Key Responsibilities:
- Define quarterly product roadmaps backed by SQL funnel data and qualitative user research.
- Partner with engineers and UX designers to ship iterative experiments across GCC markets.""",
        "hiring_manager_teaser": "Head of Product - Talabat",
    },
    {
        "id": "gcc-hr-emirates-09",
        "job_title": "Human Resources & Talent Acquisition Partner",
        "company_name": "Emirates Group",
        "platform": "Indeed",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 15,000 - 21,000 / mo + Travel Privileges & Medical",
        "source_url": "https://ae.indeed.com/jobs?q=Talent+Acquisition+Partner+Emirates+Group",
        "company_careers_url": "https://www.emiratesgroupcareers.com/",
        "required_skills": ["Talent Acquisition", "UAE Labor Law", "HRIS", "Stakeholder Hiring", "Employee Relations"],
        "transferable_strengths": ["High-volume GCC sourcing", "Structured interviewing", "Onboarding compliance"],
        "description_snippet": "Emirates Group is hiring an HR & Talent Acquisition Partner to run full-cycle recruiting, workforce planning, and UAE Labor Law compliant onboarding across technical and corporate units.",
        "full_description": """Role: Human Resources & Talent Acquisition Partner
Company: Emirates Group
Location: Garhoud HQ, Dubai, UAE
Platform Source: Indeed UAE

Key Responsibilities:
- Partner with department heads to source, assess, and hire specialist and corporate talent.
- Oversee offer governance, visa onboarding workflows, and retention initiatives.""",
        "hiring_manager_teaser": "HR Director - Emirates Group",
    },
    {
        "id": "gcc-hosp-mo-10",
        "job_title": "Demi Chef De Partie - Western Grill & Fine Dining",
        "company_name": "Emirates Palace Mandarin Oriental",
        "platform": "CatererGlobal",
        "location": "Abu Dhabi, UAE",
        "posted_at": "Active today",
        "ats_fit_score": None,
        "salary_range": "AED 7,500 - 10,000 / mo + Accommodation, Meals & Flight",
        "source_url": "https://www.catererglobal.com/jobs/Demi+Chef+De+Partie",
        "company_careers_url": "https://www.mandarinoriental.com/en/careers",
        "required_skills": ["HACCP Level 3", "Western Cuisine", "Josper Grill", "Station Management"],
        "transferable_strengths": ["5-star luxury resort execution", "Portion cost control", "High-volume prep"],
        "description_snippet": "Emirates Palace Mandarin Oriental is seeking a Demi Chef De Partie to lead its grill section with strong HACCP Level 3 compliance and five-star service standards.",
        "full_description": """Role: Demi Chef De Partie - Western Grill & Fine Dining
Company: Emirates Palace Mandarin Oriental, Abu Dhabi
Location: Corniche Rd, Abu Dhabi, UAE
Platform Source: CatererGlobal

Key Responsibilities:
- Manage hot grill and saute stations during high-volume luxury dining services.
- Ensure 100% adherence to ADFCA and HACCP Level 3 hygiene and temperature standards.""",
        "hiring_manager_teaser": "Executive Sous Chef - Emirates Palace Mandarin Oriental",
    },
]

_GCC_HOSPITALITY_VACANCIES = _GCC_MULTI_INDUSTRY_VACANCIES


def _apply_vacancy_scores(item: dict[str, Any], profile: Optional[Profile]) -> dict[str, Any]:
    """Computes real job_fit_score and ats_keyword_coverage for a vacancy against user profile."""
    if profile is None:
        item["ats_fit_score"] = None
        item["job_fit_score"] = None
        item["ats_keyword_coverage"] = None
        item["score_status"] = "insufficient_data"
        return item

    v_title = str(item.get("job_title") or "").strip()
    v_desc = str(item.get("full_description") or item.get("description_snippet") or "").strip()
    v_skills = [str(s).strip() for s in (item.get("required_skills") or []) if str(s).strip()]
    jd_combined = " ".join(p for p in [v_desc, " ".join(v_skills)] if p).strip()

    job_fit, fit_status = compute_job_fit_score(
        profile=profile,
        job_title=v_title,
        jd_text=jd_combined,
    )
    ats_bd = compute_ats_breakdown(
        profile=profile,
        job_title=v_title,
        jd_text=jd_combined,
    )
    ats_cov = ats_bd["ats_keyword_coverage"]
    if fit_status == "insufficient_data" or (job_fit is None and ats_cov is None):
        item["ats_fit_score"] = None
        item["job_fit_score"] = None
        item["ats_keyword_coverage"] = None
        item["score_status"] = "insufficient_data"
    else:
        item["ats_fit_score"] = job_fit
        item["job_fit_score"] = job_fit
        item["ats_keyword_coverage"] = ats_cov
        item["score_status"] = "scored"
    return item


def _build_dynamic_vacancies_for_query(
    query_text: str,
    location_hint: Optional[str],
    is_admin: bool,
    profile: Optional[Profile] = None,
) -> list[dict[str, Any]]:
    """Uses HunterBot multi-industry search to supplement the catalog for any profession."""
    loc_lower = (location_hint or "").lower()
    country_code = "ae"
    if "saudi" in loc_lower or "riyadh" in loc_lower or "jeddah" in loc_lower or "ksa" in loc_lower:
        country_code = "sa"
    elif "qatar" in loc_lower or "doha" in loc_lower:
        country_code = "qa"
    elif "kuwait" in loc_lower:
        country_code = "kw"
    elif "bahrain" in loc_lower:
        country_code = "bh"
    elif "oman" in loc_lower or "muscat" in loc_lower:
        country_code = "om"

    raw_jobs = search_jobs(query=query_text, country=country_code, is_admin=is_admin, mask_links=False)
    dynamic_items: list[dict[str, Any]] = []
    q_tokens = [tok for tok in query_text.lower().split() if len(tok) > 2]

    for idx, job in enumerate(raw_jobs[:6]):
        title = (job.get("job_title") or "").strip()
        company = (job.get("company_name") or "").strip()
        if not title or not company:
            continue
        publisher = job.get("source_board") or job.get("publisher") or "LinkedIn"
        loc = job.get("location") or "Dubai, UAE"
        desc = (job.get("job_description") or "").strip()
        resolved_url = resolve_job_apply_url(
            company_name=company,
            job_title=title,
            publisher=publisher,
            explicit_url=job.get("apply_url") or job.get("job_url"),
        )
        skill_seeds = [tok.capitalize() for tok in q_tokens[:4]] or ["Domain Expertise", "Stakeholder Delivery", "GCC Readiness"]
        careers_url = job.get("company_careers_url") or derive_company_careers_url(company)
        item = {
            "id": job.get("external_job_id") or f"dyn-{abs(hash((title, company, idx))) % 1000000}",
            "job_title": title,
            "company_name": company,
            "platform": publisher,
            "location": loc,
            "posted_at": job.get("posted_date") or "Recently Posted",
            "ats_fit_score": None,
            "job_fit_score": None,
            "ats_keyword_coverage": None,
            "score_status": "insufficient_data",
            "salary_range": "Competitive GCC Compensation Package",
            "source_url": resolved_url,
            "company_careers_url": careers_url,
            "required_skills": skill_seeds,
            "transferable_strengths": [f"Direct {title} alignment", "Proven execution track record"],
            "description_snippet": desc[:260] + ("..." if len(desc) > 260 else ""),
            "full_description": desc or f"{company} is hiring a {title} in {loc}.",
            "hiring_manager_teaser": f"Department Head - {company}",
        }
        _apply_vacancy_scores(item, profile)
        dynamic_items.append(item)
    return dynamic_items
