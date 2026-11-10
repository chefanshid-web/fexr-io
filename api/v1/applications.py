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
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from google import genai
from sqlalchemy.orm import Session

from api.deps import get_current_user, get_current_user_profile
from bots.head_bot import HeadBot
from bots.matcher_bot import MatcherBot
from bots.prep_bot import PrepBot
from bots.network_bot import NetworkBot, draft_manager_intro, find_line_manager
from config import settings
from database import SessionLocal, get_db
from enums import ApplicationStatus, PlanType
from models import JobApplication, Profile, UnlockTransaction, User
from schemas import (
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
    is_subscribed = credit_service.has_active_subscription(current_user)
    credit_deducted = False

    # 1. Atomic credit deduction upfront to prevent concurrent request exploits
    if not is_subscribed:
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

    return ManagerMessageResponse(
        message=message,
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
    candidate_name = f"{profile.first_name} {profile.last_name}".strip() if profile else current_user.email.split("@")[0]
    ats_score = target_asset.ats_score or 92

    pdf_bytes = generate_asset_pdf(
        asset_type=asset_type_clean,
        content_text=target_asset.content_text,
        target_role=job_title,
        target_company=company_name,
        candidate_name=candidate_name,
        ats_score=ats_score,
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



