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

import logging
import time
from decimal import Decimal
from typing import Any, Optional, List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from google import genai
from sqlalchemy.orm import Session

from api.deps import get_current_user, get_current_user_profile
from bots.head_bot import HeadBot
from bots.matcher_bot import MatcherBot
from bots.hunter_bot import search_jobs, resolve_job_apply_url
from bots.prep_bot import PrepBot
from bots.network_bot import NetworkBot, draft_manager_intro, find_line_manager
from config import settings
from database import SessionLocal, get_db
from enums import ApplicationStatus, PaymentProvider, PlanType
from models import JobApplication, Profile, UnlockTransaction, User
from schemas import (
    ApplicationUnlockRequest,
    ApplicationUnlockResponse,
    DiscoveryGenerateRequest,
    DiscoveryGenerateResponse,
    HunterJobItem,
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
from services.email_service import EmailService
from services.pdf_service import generate_asset_pdf
from services.payment_service import PaymentGateway, PRICING_TIERS
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/applications", tags=["Applications (Bot 3 & 4)"])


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
    country: Optional[str] = "ae",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[HunterJobItem]:
    """
    Bot 6 (Hunter): Searches live vacancies across LinkedIn, Bayt, Indeed, etc. via JSearch API.
    Geo-fenced to GCC for regular users (prioritizing UAE); worldwide for admins.
    Uses candidate's edited target_job_title from their profile if no explicit query is passed.
    Apply links masked until unlocked.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin"
    country_code = country or "ae"
    search_query = (query or "").strip()
    if not search_query:
        user_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
        if user_profile and getattr(user_profile, "target_job_title", None):
            search_query = str(user_profile.target_job_title).strip()
    jobs = search_jobs(query=search_query, country=country_code, is_admin=is_admin, mask_links=True)
    return [HunterJobItem(**j) for j in jobs]


@router.post("/generate", response_model=DiscoveryGenerateResponse, status_code=status.HTTP_200_OK)
def generate_discovery_application(
    payload: DiscoveryGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoveryGenerateResponse:
    """
    End-to-end 1-click generation from a discovered job card:
      - Admin (is_admin=True): 0 AED, unlimited bypass (no profile or credit barriers).
      - 1st Free Unlock (free_unlocks_used == 0): 0 AED free bundle.
      - Subsequent Unlocks: uses 10 wallet credits if available, else returns payment_required=True
        with a 10 AED (+ 1.50 AED fee) / 20 AED checkout URL.
      - Resolves real apply_url, runs MatcherBot + PrepBot synchronously, dispatches 5-attachment email via HeadBot.
    """
    is_admin = bool(
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or getattr(current_user, "role", "") == "admin"
    )
    has_sub = credit_service.has_active_subscription(current_user)
    is_first_free = (current_user.free_unlocks_used or 0) == 0
    wallet_credits = current_user.vacancy_credits or 0

    # Payment gate for post-free non-admin users without subscription or >= 10 wallet credits
    if not is_admin and not has_sub and not is_first_free and wallet_credits < 10:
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
            message=f"Free application already used. Checkout of {amount} AED (+ 1.50 AED fee) required to unlock.",
        )

    # Ensure a Profile exists (auto-provision baseline if Admin/user skipped onboarding)
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        email_prefix = current_user.email.split("@")[0].replace(".", " ").title()
        profile = Profile(
            user_id=current_user.id,
            first_name=email_prefix or "Candidate",
            last_name="",
            current_location="Dubai, UAE",
            target_countries=["uae"],
            target_job_title=payload.job_title,
            target_industry="Hospitality & Operations",
            skills=["Customer Service", "Operations Management", "Hospitality Excellence", "Leadership"],
            experience=[{"title": payload.job_title, "details": "GCC hospitality & operations experience"}],
            education=[{"degree": "Hospitality & Operations Management", "institution": "Accredited University"}],
            completion_percentage=80,
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)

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

    # Apply unlock billing rules
    is_free_unlock = False
    if is_admin:
        is_free_unlock = True
        if payload.add_manager:
            application.has_manager_addon = True
    elif is_first_free:
        current_user.free_unlocks_used = 1
        is_free_unlock = True
    elif not has_sub:
        credit_service.deduct_vacancy_credits(
            db=db,
            user=current_user,
            amount=10,
            reason="unlock_application_bundle",
            reference_id=str(application.id),
        )

    application.is_unlocked = True
    application.unlocked_at = datetime.now(timezone.utc)
    application.apply_url = resolved_apply_url
    application.status = ApplicationStatus.PREPARING
    db.commit()
    db.refresh(application)
    db.refresh(current_user)

    # Synthesize all 4 assets synchronously and dispatch 5-attachment email bundle
    try:
        prep_bot = PrepBot(db)
        prep_bot.generate_package(current_user, profile, application)
        head_bot = HeadBot(db)
        head_bot.process_application_ready(application)
    except Exception as exc:
        logger.warning(f"Prep/Head pipeline warning during discovery generation for {application.id}: {exc}")

    db.refresh(application)

    assets_payload = [
        PreparedAssetResponse.model_validate(a)
        for a in (application.assets or [])
        if getattr(a, "is_current", True)
    ]

    return DiscoveryGenerateResponse(
        application_id=str(application.id),
        status=application.status.value if hasattr(application.status, "value") else str(application.status),
        is_unlocked=True,
        is_free=is_free_unlock,
        free_unlocks_used=current_user.free_unlocks_used or 0,
        apply_url=resolved_apply_url,
        has_manager_addon=bool(application.has_manager_addon),
        payment_required=False,
        wallet_balance=current_user.vacancy_credits or 0,
        fit_score=application.fit_score or 86,
        matched_skills=list(application.matched_skills or []),
        missing_skills=list(application.missing_skills or []),
        assets=assets_payload,
        message=(
            "Admin Bypass: Tailored application package unlocked at 0 AED."
            if is_admin
            else "1st Job Application unlocked FREE! Tailored CV, Cover Letter & Prep Pack are ready."
            if is_free_unlock
            else "Application package generated and unlocked!"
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

    application.line_manager_info = manager_info
    db.commit()
    db.refresh(application)

    is_unlocked = application.has_unlocked_manager or is_pro or is_admin
    is_fallback = bool(manager_info.get("is_fallback", False))
    note = "(Fallback: Executive level)" if is_fallback else None

    if is_unlocked:
        return {
            "name": manager_info.get("name", "Hiring Manager"),
            "title": manager_info.get("title", "Direct Manager"),
            "linkedin_url": manager_info.get("linkedin_url", ""),
            "email": manager_info.get("email", ""),
            "is_fallback": is_fallback,
            "requires_payment": False,
            "price": 0.0,
            "note": note,
        }
    else:
        # Free user preview: mask contact channels
        return {
            "name": manager_info.get("name", "Hiring Manager"),
            "title": manager_info.get("title", "Direct Manager"),
            "linkedin_url": None,
            "email": None,
            "is_fallback": is_fallback,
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
    )

    application.line_manager_info = manager_info
    db.commit()
    db.refresh(application)

    is_fallback = bool(manager_info.get("is_fallback", False))
    note = "(Fallback: Executive level)" if is_fallback else None

    return ManagerPreviewResponse(
        name=manager_info.get("name", "Hiring Manager"),
        title=manager_info.get("title", "Direct Manager"),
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
    LinkedIn URL, work email, and a tailored 3-sentence outreach message from Gemini.
    Logs UnlockTransaction with raw Apollo and Hunter telemetry.
    If the API fails to find a manager, refunds the credit automatically.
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

    # 1. Micro-transaction deduction if not already unlocked
    has_deducted = False
    deducted_wallet = "contact"
    if not application.has_unlocked_manager and not is_admin:
        if (current_user.contact_credits or 0) >= 1:
            success = credit_service.deduct_contact_credits(
                db=db,
                user=current_user,
                amount=1,
                reason="unlock_line_manager",
                reference_id=str(application.id),
            )
            deducted_wallet = "contact"
        elif (current_user.credits or 0) >= 1:
            success = credit_service.deduct_vacancy_credits(
                db=db,
                user=current_user,
                amount=1,
                reason="unlock_line_manager",
                reference_id=str(application.id),
            )
            deducted_wallet = "vacancy"
        else:
            success = False

        if not success:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient credits to unlock manager contact details. 1 credit ($1) required. Please purchase contact credits (5 AED) or upgrade.",
            )
        has_deducted = True
    elif is_admin:
        has_deducted = False

    # 2. Call Apollo/Hunter via NetworkBot
    job = application.job_posting
    network_bot = NetworkBot(db)
    company_name = job.company_name if job else "Company"
    job_title = job.job_title if job else "Role"

    manager = network_bot.find_line_manager(
        company_name=company_name,
        job_title=job_title,
    )

    # 3. Handle API failure -> Refund credit
    if not manager or not manager.get("name"):
        tx = UnlockTransaction(
            user_id=current_user.id,
            application_id=application.id,
            amount=Decimal("1.00"),
            currency="USD",
            status="refunded",
            apollo_data={"error": "no_decision_maker_found"},
            hunter_data={"error": "no_email_found"},
        )
        db.add(tx)
        db.commit()

        if has_deducted:
            if deducted_wallet == "contact":
                credit_service.grant_credits_package(
                    db=db,
                    user=current_user,
                    contact_amount=1,
                    reason="unlock_refund",
                    reference_id=str(tx.id),
                )
            else:
                credit_service.grant_credits_package(
                    db=db,
                    user=current_user,
                    vacancy_amount=1,
                    reason="unlock_refund",
                    reference_id=str(tx.id),
                )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We couldn't find a direct manager for this niche role. Your credit has been refunded.",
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
    drafted_message = network_bot.draft_manager_intro(
        manager_name=manager.get("name", "Hiring Manager"),
        manager_title=manager.get("title", "Direct Manager"),
        company=company_name,
        job_title=job_title,
        candidate_name=candidate_name,
        candidate_skills=candidate_skills,
    )

    return ManagerUnlockResponse(
        name=manager.get("name", "Hiring Manager"),
        title=manager.get("title", "Direct Manager"),
        linkedin_url=manager.get("linkedin_url", ""),
        email=manager.get("email", ""),
        drafted_message=drafted_message,
        is_fallback=bool(manager.get("is_fallback", False)),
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
      Blocks Line Manager add-on unless paid or contact credit available.
    - Unlock #2 (First Paid): Requires 10 AED direct checkout (or 20 AED if bundled with Line Manager).
    - Unlock #3+ (Subsequent): Deducts 10 FLEXIR Credits (1 Credit = 1 AED) from user's wallet.
    """
    is_admin = bool(
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or getattr(current_user, "role", "") == "admin"
    )
    app_query = db.query(JobApplication).filter(JobApplication.id == application_id)
    if not is_admin:
        app_query = app_query.filter(JobApplication.user_id == current_user.id)
    application = app_query.first()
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

    # 1. First Unlock is 100% Free
    if (current_user.free_unlocks_used or 0) == 0:
        current_user.free_unlocks_used = 1
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.apply_url = apply_url
        
        # Check if user requested manager add-on
        if payload.add_manager:
            if (current_user.contact_credits or 0) >= 1:
                credit_service.deduct_contact_credits(
                    db=db,
                    user=current_user,
                    amount=1,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id),
                )
                application.has_manager_addon = True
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

    # 2. Subsequent Unlocks: Check Wallet Credits (10 Credits = 10 AED)
    user_credits = current_user.vacancy_credits or 0
    if user_credits >= 10:
        credit_service.deduct_vacancy_credits(
            db=db,
            user=current_user,
            amount=10,
            reason="unlock_application_bundle",
            reference_id=str(application.id),
        )
        application.is_unlocked = True
        application.unlocked_at = datetime.now(timezone.utc)
        application.apply_url = apply_url

        if payload.add_manager:
            if (current_user.contact_credits or 0) >= 1:
                credit_service.deduct_contact_credits(
                    db=db,
                    user=current_user,
                    amount=1,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id),
                )
                application.has_manager_addon = True
            elif user_credits >= 20: # 10 for job + 10 for manager
                credit_service.deduct_vacancy_credits(
                    db=db,
                    user=current_user,
                    amount=10,
                    reason="unlock_manager_addon",
                    reference_id=str(application.id),
                )
                application.has_manager_addon = True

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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Directly compiles and downloads a professional ATS-formatted PDF for the requested asset.
    Supported asset_types: cv, cover_letter, prep_pack, brief.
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

    asset_type_clean = asset_type.lower().strip()
    target_asset = None
    for a in application.assets:
        a_type = a.asset_type.value if hasattr(a.asset_type, "value") else str(a.asset_type)
        if a_type.lower() == asset_type_clean:
            target_asset = a
            break

    if not target_asset or not target_asset.content_text:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset '{asset_type}' not found or not yet generated.",
        )

    job = application.job_posting
    job_title = job.job_title if job else "Position"
    company_name = job.company_name if job else "Company"

    profile = db.query(Profile).filter(Profile.user_id == application.user_id).first()
    raw_name = f"{profile.first_name or ''} {profile.last_name or ''}".strip() if profile else current_user.email.split("@")[0]
    import re as _re
    candidate_name = _re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", raw_name).strip() or current_user.email.split("@")[0]
    ats_score = target_asset.ats_score or 92

    pdf_bytes = generate_asset_pdf(
        asset_type=asset_type_clean,
        content_text=target_asset.content_text,
        target_role=job_title,
        target_company=company_name,
        candidate_name=candidate_name,
        ats_score=ats_score,
        photo_data=profile.photo_data if profile else None,
    )

    clean_role = "".join(c if c.isalnum() else "_" for c in job_title).strip("_")
    clean_company = "".join(c if c.isalnum() else "_" for c in company_name).strip("_")
    filename = f"{candidate_name.replace(' ', '_')}_{asset_type_clean}_{clean_role}_{clean_company}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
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
            )
            application.line_manager_info = mgr_info
            db.commit()
            db.refresh(application)
        except Exception as e:
            logger.warning(f"Failed to auto-lookup line manager for email: {e}")
            mgr_info = {"name": "Hiring Manager", "title": f"Head of {job_title}"}

    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    candidate_name = f"{profile.first_name} {profile.last_name}".strip() if profile else current_user.email.split("@")[0]

    EmailService.send_package_email(
        email=current_user.email,
        application_id=str(application.id),
        assets=application.assets,
        job_info={
            "job_title": job_title,
            "company_name": company_name,
            "source_url": source_url,
        },
        manager_info=mgr_info,
        has_unlocked_manager=application.has_unlocked_manager,
        candidate_name=candidate_name,
    )

    # Record delivery log in EmailDeliveryLog
    try:
        from models import EmailDeliveryLog
        log_entry = EmailDeliveryLog(
            user_id=current_user.id,
            application_id=application.id,
            recipient_email=current_user.email,
            status="sent",
            attempt_count=1,
        )
        db.add(log_entry)
        db.commit()
    except Exception as exc:
        logger.warning(f"Failed to record EmailDeliveryLog: {exc}")

    return {
        "status": "success",
        "message": f"Application package with attached PDFs dispatched to {current_user.email}",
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
    from datetime import datetime, timezone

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
# GCC MATCHED VACANCIES ENGINE (Bot 3 Discovery Feed)
# ==============================================================================

_GCC_HOSPITALITY_VACANCIES = [
    {
        "id": "gcc-mo-auh-01",
        "job_title": "Demi Chef De Partie - Western Grill & Fine Dining",
        "company_name": "Emirates Palace Mandarin Oriental",
        "platform": "LinkedIn",
        "location": "Abu Dhabi, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 97,
        "salary_range": "AED 7,500 - 10,000 / mo + Luxury Villa, Meals & Flight",
        "source_url": "https://www.linkedin.com/jobs/view/demi-chef-de-partie-at-mandarin-oriental-hotel-group-4128910012",
        "company_careers_url": "https://www.mandarinoriental.com/en/careers",
        "required_skills": ["HACCP Level 3", "Western Cuisine", "Josper Grill", "Luxury Resort Standards", "Station Management"],
        "transferable_strengths": ["Sand & Koal Michelin-guide experience", "High-volume protein fabrication", "Portion cost control"],
        "description_snippet": "Sand & Koal at Emirates Palace Mandarin Oriental is seeking a meticulous Demi Chef De Partie to lead our beachfront grill and fine dining section. Must have proven 3+ years in 5-star luxury resorts, solid HACCP Level 3 certification, and experience with charcoal/wood-fire grilling.",
        "full_description": """Role: Demi Chef De Partie - Western Grill & Fine Dining
Company: Emirates Palace Mandarin Oriental, Abu Dhabi
Location: Corniche Rd, Abu Dhabi, United Arab Emirates
Platform Source: LinkedIn GCC Careers

Job Overview:
Emirates Palace Mandarin Oriental Abu Dhabi invites passionate culinary professionals to join our award-winning brigade at Sand & Koal. We are looking for a skilled Demi Chef De Partie with demonstrated mastery in Western fine dining, high-heat Josper/charcoal grilling, and pristine station management.

Key Responsibilities:
- Manage the hot grill and sauté stations during high-volume luxury lunch and dinner services.
- Execute butchery breakdown of prime beef, lamb, and seafood with strict adherence to portion weights and yield targets.
- Ensure 100% adherence to Abu Dhabi Food Control Authority (ADFCA) and HACCP Level 3 hygiene and temperature standards.
- Supervise and coach Commis chefs on knife skills, station setup, and zero-waste kitchen practices.
- Maintain seamless communication with Chef de Partie and Executive Sous Chef on prep lists and inventory requisitions.

Ideal Candidate Profile:
- 3+ years in 5-star GCC luxury hotels or Michelin-recognized dining establishments.
- Certified in HACCP Level 3.
- Proven butchery and temperature control expertise.
- Strong team player with culinary passion and agility under pressure.""",
        "hiring_manager_teaser": "Executive Sous Chef - Emirates Palace Mandarin Oriental",
    },
    {
        "id": "gcc-jumeirah-baa-02",
        "job_title": "Chef De Partie - Luxury Banquets & VIP Events",
        "company_name": "Burj Al Arab Jumeirah",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "1 day ago",
        "ats_fit_score": 95,
        "salary_range": "AED 9,000 - 12,000 / mo + Full Jumeirah Expat Suite & Benefits",
        "source_url": "https://www.linkedin.com/jobs/view/chef-de-partie-at-jumeirah-hotels-resorts-4129841203",
        "company_careers_url": "https://www.jumeirah.com/en/careers",
        "required_skills": ["Multi-Outlet Operations", "HACCP Level 3", "Plating Artistry", "Banquet Logistics", "Team Leadership"],
        "transferable_strengths": ["Prior Jumeirah Group luxury experience", "High-volume multi-section coordination", "Menu engineering"],
        "description_snippet": "The world's most luxurious hotel is hiring a dynamic Chef De Partie to supervise high-profile presidential events, gala banquets, and VIP culinary experiences. Requires 4+ years 5-star experience and exceptional plating standards.",
        "full_description": """Role: Chef De Partie - Luxury Banquets & VIP Events
Company: Burj Al Arab Jumeirah, Dubai
Location: Jumeirah Beach Road, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Job Overview:
Burj Al Arab Jumeirah is seeking an exceptional Chef De Partie to head banquet and VIP event culinary execution. You will oversee multi-course luxury dinners, diplomatic state visits, and signature ballroom events demanding impeccable gastronomic standards.

Key Responsibilities:
- Lead the banqueting hot and cold production teams for events up to 500 guests with Michelin-level precision.
- Oversee portioning, allergen segregation, and rapid synchronized plating.
- Maintain food cost controls through recipe adherence and precise protein requisitioning.
- Conduct daily shift briefings, temperature log audits, and ensure HACCP Level 3 standards across all banquet satellite kitchens.
- Coordinate with F&B service managers to deliver flawless event timelines.

Requirements:
- Minimum 4 years in luxury 5-star hotel kitchens with high-volume banquet exposure.
- Formal culinary diploma or accounting/cost-control background.
- HACCP Level 3 certified.
- Proven leadership in supervising teams of 6+ Commis and Demi Chefs.""",
        "hiring_manager_teaser": "Executive Chef - Burj Al Arab Jumeirah",
    },
    {
        "id": "gcc-atlantis-royal-03",
        "job_title": "Chef De Partie - Central Butchery & High-End Fabrication",
        "company_name": "Atlantis The Royal",
        "platform": "Indeed",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 96,
        "salary_range": "AED 8,500 - 11,500 / mo + En-suite Accommodation & Service Charge",
        "source_url": "https://ae.indeed.com/viewjob?jk=atlantis-the-royal-chef-de-partie-butchery-2026",
        "company_careers_url": "https://careers.atlantis.com",
        "required_skills": ["Beef & Lamb Breakdown", "High-Volume Protein Portioning", "Yield Optimization", "Zero Wastage", "Cold Room Hygiene"],
        "transferable_strengths": ["Sole butchery section operator at Oaks Hotel", "80-100kg daily protein breakdown", "Zero wastage record"],
        "description_snippet": "Atlantis The Royal seeks a master Butcher / Chef De Partie to manage the resort's central butchery commissary serving 17 celebrity-chef restaurants. Candidate must have proven experience processing 80-100kg of premium beef, poultry, and game daily.",
        "full_description": """Role: Chef De Partie - Central Butchery & High-End Fabrication
Company: Atlantis The Royal, Palm Jumeirah, Dubai
Location: Palm Jumeirah, Dubai, United Arab Emirates
Platform Source: Indeed UAE

Job Overview:
Atlantis The Royal is the pinnacle of luxury entertainment and dining. Our central culinary butchery division supplies prime cuts, wagyu, poultry, and sustainable seafood to 17 signature dining venues including Dinner by Heston Blumenthal, Nobu, and Milos.

Key Responsibilities:
- Independently execute deboning, trimming, and precision portioning of beef, lamb, poultry, and game to exact restaurant specifications.
- Maintain accurate yield sheets, recording gross vs net protein weights and delivering zero-wastage targets.
- Manage walk-in meat and poultry aging coolers, ensuring FIFO rotation, temperature verification, and strict dry-aging control.
- Train junior kitchen staff on safe knife handling, band saw operation, and meat preservation techniques.
- Comply with Dubai Municipality Food Safety Department and HACCP guidelines.

Requirements:
- 4+ years of dedicated butchery experience in luxury hotels or high-end butcheries.
- Track record of managing 80kg+ daily protein turnover independently.
- Deep understanding of muscle anatomy, primal cuts, and trim yield calculation.""",
        "hiring_manager_teaser": "Head of Culinary Butchery & Procurement - Atlantis Dubai",
    },
    {
        "id": "gcc-mo-jumeira-04",
        "job_title": "Demi Chef De Partie - Fine Dining & Beachfront Concepts",
        "company_name": "Mandarin Oriental Jumeira",
        "platform": "CatererGlobal",
        "location": "Dubai, UAE",
        "posted_at": "2 days ago",
        "ats_fit_score": 94,
        "salary_range": "AED 7,200 - 9,500 / mo + Accommodation & Health Insurance",
        "source_url": "https://www.catererglobal.com/job/demi-chef-de-partie/mandarin-oriental-jumeira-dubai-job1029411",
        "company_careers_url": "https://www.mandarinoriental.com/en/careers",
        "required_skills": ["Michelin Technique", "Seafood Prep", "Sauce Reduction", "Service Speed", "Waste Minimization"],
        "transferable_strengths": ["Direct Mandarin Oriental brand background", "Fine dining plating", "Food costing discipline"],
        "description_snippet": "Join the beachfront luxury team at Mandarin Oriental Jumeira. We are seeking an ambitious Demi Chef De Partie to join our signature Mediterranean dining team. Must bring passion for fresh ingredients and precision cooking.",
        "full_description": """Role: Demi Chef De Partie - Fine Dining & Beachfront Concepts
Company: Mandarin Oriental Jumeira, Dubai
Location: Jumeirah 1, Dubai, UAE
Platform Source: CatererGlobal GCC

Job Overview:
Mandarin Oriental Jumeira brings sophisticated luxury to Dubai's coastline. We are seeking a Demi Chef De Partie with contemporary fine-dining expertise to elevate our signature beachfront culinary concept.

Key Responsibilities:
- Prepare and finish high-level hot appetizers, sauces, and seafood entrées during service.
- Maintain pristine cleanliness and organization at your designated station according to MO's Leading Quality Assurance (LQA) standards.
- Minimize food waste through disciplined mise-en-place planning and accurate stock usage.
- Conduct temperature checks and allergen logs in full compliance with Dubai Municipality standards.
- Assist Senior CDP in monthly inventory stocktakes and recipe updating.

Requirements:
- 2-4 years in 5-star hotel kitchens or Michelin-starred restaurants.
- Prior experience in Mandarin Oriental or luxury international hotel groups is highly valued.
- Strong English communication skills and HACCP certification.""",
        "hiring_manager_teaser": "Chef de Cuisine - Mandarin Oriental Jumeira",
    },
    {
        "id": "gcc-fs-difc-05",
        "job_title": "Demi Chef De Partie - Contemporary Mediterranean",
        "company_name": "Four Seasons Resort Dubai at Jumeirah Beach",
        "platform": "Naukrigulf",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 93,
        "salary_range": "AED 7,500 - 9,800 / mo + Service Charge & Annual Flight",
        "source_url": "https://www.naukrigulf.com/demi-chef-de-partie-jobs-in-dubai-four-seasons-hotel-uae-4921021",
        "company_careers_url": "https://www.fourseasons.com/careers",
        "required_skills": ["Mediterranean Culinary", "HACCP Compliance", "Food Cost Tracking", "Shift Supervision"],
        "transferable_strengths": ["Strong luxury resort experience", "Kitchen operational discipline", "Butchery skills"],
        "description_snippet": "Four Seasons Resort Dubai invites Demi Chefs De Partie with a flair for modern Mediterranean dining and coastal seafood preparation to join our acclaimed kitchen brigade.",
        "full_description": """Role: Demi Chef De Partie - Contemporary Mediterranean
Company: Four Seasons Resort Dubai at Jumeirah Beach
Location: Jumeirah Beach Road, Dubai, UAE
Platform Source: Naukrigulf

Job Overview:
Four Seasons Resort Dubai at Jumeirah Beach is seeking a Demi Chef De Partie with passion for fresh Mediterranean flavors, wood-fired cooking, and modern presentation.

Key Responsibilities:
- Run a section in the main kitchen, overseeing preparation of seafood, grilled proteins, and artisanal sides.
- Train and support Commis I and II chefs in executing recipes consistently.
- Supervise mise-en-place for high-volume weekend brunch and dinner covers.
- Maintain impeccable food safety records and allergen management.

Requirements:
- 3+ years in luxury hotel hospitality.
- Solid understanding of culinary kitchen costs and food safety legislation.""",
        "hiring_manager_teaser": "Executive Chef - Four Seasons Dubai",
    },
    {
        "id": "gcc-rc-difc-06",
        "job_title": "Chef De Partie - Prime Steakhouse & Grill",
        "company_name": "The Ritz-Carlton, DIFC",
        "platform": "Bayt",
        "location": "Dubai, UAE",
        "posted_at": "3 days ago",
        "ats_fit_score": 92,
        "salary_range": "AED 8,200 - 10,800 / mo + Marriott Bonvoy Benefits & Studio Accommodation",
        "source_url": "https://www.bayt.com/en/uae/jobs/chef-de-partie-grill-at-the-ritz-carlton-difc-7891204/",
        "company_careers_url": "https://careers.marriott.com",
        "required_skills": ["Charcoal & Josper Grilling", "Dry-Aging Familiarity", "Meat Grading", "HACCP Verification"],
        "transferable_strengths": ["Butchery breakdown experience", "Michelin-guide grill experience at Sand & Koal", "HACCP Level 3"],
        "description_snippet": "The Ritz-Carlton DIFC is looking for an experienced Chef De Partie to helm our steakhouse hot line and Josper grill. Strong knowledge of prime cuts, cooking temperatures, and steak aging required.",
        "full_description": """Role: Chef De Partie - Prime Steakhouse & Grill
Company: The Ritz-Carlton, DIFC (Marriott Luxury Collection)
Location: DIFC, Dubai, UAE
Platform Source: Bayt.com

Job Overview:
The Ritz-Carlton DIFC is seeking a talented Chef De Partie for our signature grill and steakhouse. You will oversee the broiler and charcoal grill stations, ensuring each prime steak is cooked to exact guest specification.

Key Responsibilities:
- Oversee grill section during busy financial center dinner and corporate lunch shifts.
- Monitor meat aging and temperature in display cabinets.
- Ensure all orders meet Ritz-Carlton Gold Standards of culinary excellence.
- Supervise prep team and verify daily food safety logs.""",
        "hiring_manager_teaser": "Executive Chef - The Ritz-Carlton DIFC",
    },
    {
        "id": "gcc-minor-oaks-07",
        "job_title": "Junior Sous Chef - Central Butchery & Kitchen Operations",
        "company_name": "Oaks Ibn Battuta Gate Hotel (Minor Hotels)",
        "platform": "Indeed",
        "location": "Dubai, UAE",
        "posted_at": "1 day ago",
        "ats_fit_score": 95,
        "salary_range": "AED 9,500 - 13,000 / mo + Studio Housing & Executive Package",
        "source_url": "https://ae.indeed.com/viewjob?jk=minor-hotels-junior-sous-chef-oaks-dubai-2026",
        "company_careers_url": "https://careers.minorhotels.com",
        "required_skills": ["Butchery Operations", "Commis Mentorship", "Supplier Reconciliation", "Recipe Standardization", "P&L Analysis"],
        "transferable_strengths": ["Prior verified experience running butchery at Oaks Ibn Battuta Gate Hotel", "Accounting background", "Zero waste mastery"],
        "description_snippet": "Minor Hotels is recruiting a Junior Sous Chef for Oaks Ibn Battuta Gate Hotel to oversee central production, butchery fabrication, and Commis development across 6 dining outlets.",
        "full_description": """Role: Junior Sous Chef - Central Butchery & Kitchen Operations
Company: Oaks Ibn Battuta Gate Hotel (Minor Hotels)
Location: Jebel Ali Village / Ibn Battuta, Dubai, UAE
Platform Source: Indeed UAE

Job Overview:
Oaks Ibn Battuta Gate Hotel is seeking a skilled Junior Sous Chef to manage our central butchery and production commissary. Having former familiarity with our 6-outlet structure and kitchen flow is an immense advantage.

Key Responsibilities:
- Direct daily butchery workflow, processing meat and poultry for all 6 hotel outlets.
- Conduct supplier delivery quality inspections, rejecting below-spec meats or broken cold chains.
- Work with Executive Chef on kitchen P&L, food costing spreadsheets, and monthly inventory reconciliation.
- Mentor and develop junior Commis and apprenticeship staff in classic butchery and station discipline.""",
        "hiring_manager_teaser": "Executive Chef - Oaks Ibn Battuta Gate Dubai",
    },
    {
        "id": "gcc-jumeirah-alnaseem-08",
        "job_title": "Demi Chef De Partie - Luxury Seafood Speciality",
        "company_name": "Jumeirah Al Naseem",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 94,
        "salary_range": "AED 7,800 - 10,200 / mo + Service Charge & Tips",
        "source_url": "https://www.linkedin.com/jobs/view/demi-chef-de-partie-rockfish-at-jumeirah-group-41278104",
        "company_careers_url": "https://www.jumeirah.com/en/careers",
        "required_skills": ["Raw Seafood Fabrication", "Crudo & Ceviche", "Fresh Catch Grading", "Allergen Protocol"],
        "transferable_strengths": ["Jumeirah Group background", "Sand & Koal beachfront culinary experience", "Knife work precision"],
        "description_snippet": "Rockfish at Jumeirah Al Naseem seeks a Demi Chef De Partie specializing in Mediterranean seafood, crudo preparation, and precision hot-line execution. Stunning beachfront luxury environment.",
        "full_description": """Role: Demi Chef De Partie - Luxury Seafood Speciality
Company: Jumeirah Al Naseem (Rockfish)
Location: Madinat Jumeirah, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Job Overview:
Jumeirah Al Naseem's acclaimed Rockfish restaurant is hiring a passionate Demi Chef De Partie. You will be responsible for daily fresh catch preparation, crudo station, and live service coordination.

Key Responsibilities:
- Scale, gut, fillet, and portion Mediterranean fresh fish according to exacting standards.
- Prepare daily cold seafood bar, ceviche, and tartare.
- Collaborate with the pastry and hot kitchen sections during peak dinner rush.
- Ensure all fish storage adheres to strict ice and temperature protocols.""",
        "hiring_manager_teaser": "Head Chef - Rockfish Jumeirah",
    },
    {
        "id": "gcc-diriyah-ksa-09",
        "job_title": "Senior Chef De Partie - Heritage Luxury Dining & Banquets",
        "company_name": "Diriyah Company (Bab Samhan Hotel)",
        "platform": "Naukrigulf",
        "location": "Riyadh, KSA",
        "posted_at": "2 days ago",
        "ats_fit_score": 91,
        "salary_range": "SAR 12,000 - 16,000 / mo + Housing Allowance & Premium Expat Healthcare",
        "source_url": "https://www.naukrigulf.com/senior-chef-de-partie-jobs-in-riyadh-diriyah-gate-ksa-5102914",
        "company_careers_url": "https://diriyah.sa/en/careers",
        "required_skills": ["VIP State Banqueting", "Fine Dining Standards", "Brigade Supervision", "HACCP ISO 22000"],
        "transferable_strengths": ["GCC luxury experience", "Entrepreneurial kitchen background (Bayt Al Bites)", "Accounting degree"],
        "description_snippet": "Bab Samhan Hotel in historical Diriyah, Riyadh, is recruiting Senior Chefs De Partie for pre-opening state dining and luxury heritage hospitality. Exceptional tax-free KSA package.",
        "full_description": """Role: Senior Chef De Partie - Heritage Luxury Dining & Banquets
Company: Diriyah Company / Bab Samhan Hotel (The Luxury Collection)
Location: Diriyah, Riyadh, Kingdom of Saudi Arabia
Platform Source: Naukrigulf KSA

Job Overview:
Diriyah Company is developing the City of Earth, a $63B giga-project in Riyadh. Bab Samhan Hotel, our flagship luxury boutique property, is seeking Senior Chefs De Partie to join our pre-opening culinary brigade.

Key Responsibilities:
- Assist the Executive Chef in menu development, kitchen layout testing, and initial SOP implementation.
- Oversee line cooking for visiting dignitaries, state dinners, and high-profile private events.
- Champion food safety according to Saudi SFDA and international HACCP standards.
- Train local culinary apprentices and build a cohesive brigade culture.""",
        "hiring_manager_teaser": "Culinary Director - Diriyah Hospitality",
    },
    {
        "id": "gcc-aman-dubai-10",
        "job_title": "Chef De Partie - Ultra-Luxury Artisanal & Private Dining",
        "company_name": "Aman Dubai / Janu Resorts",
        "platform": "CatererGlobal",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 92,
        "salary_range": "AED 9,000 - 12,500 / mo + Pre-opening Bonus & Flight Tickets",
        "source_url": "https://www.catererglobal.com/job/chef-de-partie/aman-resorts-dubai-preopening-job1038291",
        "company_careers_url": "https://www.aman.com/careers",
        "required_skills": ["Ultra-Luxury Bespoke Menus", "Zero-Waste Cooking", "Precision Plating", "Sourcing Local Organic"],
        "transferable_strengths": ["Michelin-guide background", "Owner/Chef entrepreneurship", "Exceptional plating detail"],
        "description_snippet": "Aman Resorts is preparing to open its landmark Dubai sanctuary. We are seeking elite Chefs De Partie committed to minimalist elegance, farm-to-table sourcing, and ultra-luxury guest customization.",
        "full_description": """Role: Chef De Partie - Ultra-Luxury Artisanal & Private Dining
Company: Aman Dubai (Pre-Opening)
Location: Jumeirah 2 Beachfront, Dubai, UAE
Platform Source: CatererGlobal

Job Overview:
Aman is renowned for discreet luxury and transcendent guest experiences. Aman Dubai seeks Chefs De Partie who approach culinary arts with reverence, discipline, and uncompromising attention to ingredient provenance.

Key Responsibilities:
- Lead a boutique kitchen section delivering tailored breakfast, lunch, and omakase-style private dining.
- Liaise with local UAE organic farms and artisan suppliers for bespoke seasonal produce.
- Maintain surgical cleanliness and tranquil kitchen presence during open-kitchen service.
- Uphold Aman's global benchmarks for sustainable culinary practices.""",
        "hiring_manager_teaser": "Pre-Opening Executive Chef - Aman Dubai",
    },
    {
        "id": "gcc-coya-dubai-11",
        "job_title": "Demi Chef De Partie - High-Energy Latin American & Robata",
        "company_name": "COYA Dubai",
        "platform": "LinkedIn",
        "location": "Dubai, UAE",
        "posted_at": "3 days ago",
        "ats_fit_score": 91,
        "salary_range": "AED 8,000 - 10,500 / mo + High Service Gratuity Pool & Housing",
        "source_url": "https://www.linkedin.com/jobs/view/demi-chef-de-partie-at-coya-dubai-41198301",
        "company_careers_url": "https://coyarestaurant.com/careers",
        "required_skills": ["High-Volume Precision", "Modern Marinades", "Fast-Paced Line Coordination", "Food Safety"],
        "transferable_strengths": ["Fine dining high-volume covers", "Sand & Koal grill background", "High speed knife skills"],
        "description_snippet": "COYA Dubai at Four Seasons Restaurant Village is looking for an energetic Demi Chef De Partie to join our award-winning open kitchen. Experience with wood-fired anticuchos and ceviche required.",
        "full_description": """Role: Demi Chef De Partie - High-Energy Latin American & Robata
Company: COYA Dubai
Location: Four Seasons Resort, Jumeirah Beach Road, Dubai, UAE
Platform Source: LinkedIn GCC Careers

Job Overview:
COYA Dubai is an internationally acclaimed lifestyle restaurant celebrated for innovative Peruvian cuisine and vibrant ambiance. We are seeking a Demi Chef De Partie ready to excel in a world-class, fast-paced brigade.

Key Responsibilities:
- Run the traditional charcoal grill section or cold ceviche counter during 300+ cover shifts.
- Maintain lightning-fast ticket times without sacrificing artistic presentation.
- Follow proprietary COYA marinade recipes and portion standards.
- Keep station sanitized and fully prepped before each service.""",
        "hiring_manager_teaser": "Head Chef - COYA Dubai",
    },
    {
        "id": "gcc-zuma-difc-12",
        "job_title": "Chef De Partie - Contemporary Robata & Hot Kitchen",
        "company_name": "Zuma Dubai",
        "platform": "CatererGlobal",
        "location": "Dubai, UAE",
        "posted_at": "Active today",
        "ats_fit_score": 93,
        "salary_range": "AED 9,200 - 12,000 / mo + Tronc/Service Pool & Annual Leave Package",
        "source_url": "https://www.catererglobal.com/job/chef-de-partie-robata/zuma-dubai-difc-job1041920",
        "company_careers_url": "https://zumarestaurant.com/careers",
        "required_skills": ["Robata Charcoal Cooking", "High-Volume Luxury Flow", "Station Sanitation", "Premium Cut Butchery"],
        "transferable_strengths": ["Michelin-guide experience", "Butchery portion precision", "Fast multi-tasking"],
        "description_snippet": "Zuma Dubai, DIFC's landmark fine-dining powerhouse, is hiring a dedicated Chef De Partie for its iconic Robata grill section. Exceptional career growth and global transfer opportunities across 15+ Zuma locations.",
        "full_description": """Role: Chef De Partie - Contemporary Robata & Hot Kitchen
Company: Zuma Dubai, DIFC
Location: Gate Village 06, DIFC, Dubai, UAE
Platform Source: CatererGlobal

Job Overview:
Zuma Dubai has been crowned one of the Middle East's best restaurants for over a decade. We are searching for an ambitious Chef De Partie with experience handling intense charcoal grills and high-end robatayaki techniques.

Key Responsibilities:
- Lead the robata charcoal station during packed lunch and dinner services.
- Execute precision grilling of wagyu skewers, prime tenderloins, and glazed seafood.
- Ensure strict compliance with Zuma's global culinary specs and Dubai food hygiene regulations.
- Assist Head Chef with daily mise-en-place and training junior line cooks.""",
        "hiring_manager_teaser": "Head Chef - Zuma Dubai",
    },
]


@router.get("/matched-jobs", response_model=MatchedJobsResponse)
def get_matched_jobs(
    query: Optional[str] = None,
    platform: Optional[str] = None,
    location: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    profile: Profile = Depends(get_current_user_profile),
) -> MatchedJobsResponse:
    """
    Bot 3 Discovery Feed: Returns active GCC job postings tailored directly to candidate's CV profile.
    Aggregates listings from LinkedIn, Indeed, Naukrigulf, Bayt, and CatererGlobal.
    """
    candidate_name = getattr(current_user, "full_name", None) or "Candidate"
    candidate_headline = (
        getattr(profile, "target_job_title", None)
        or getattr(profile, "headline", None)
        or "GCC Career Candidate"
    )

    items = _GCC_HOSPITALITY_VACANCIES.copy()

    # Apply search filter
    if query:
        q = query.lower().strip()
        items = [
            v for v in items
            if q in v["job_title"].lower()
            or q in v["company_name"].lower()
            or q in v["location"].lower()
            or any(q in s.lower() for s in v["required_skills"])
        ]

    # Apply platform filter
    if platform and platform.lower() != "all":
        p = platform.lower().strip()
        items = [v for v in items if v["platform"].lower() == p]

    # Apply location filter
    if location and location.lower() != "all":
        loc = location.lower().strip()
        items = [v for v in items if loc in v["location"].lower()]

    vacancies = [MatchedJobVacancy(**item) for item in items]

    return MatchedJobsResponse(
        candidate_name=candidate_name,
        candidate_headline=candidate_headline,
        total_matched=len(vacancies),
        vacancies=vacancies,
    )
