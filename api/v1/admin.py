"""
api/v1/admin.py
---------------
Administrative and Deep Research endpoints for FLEXIR.AI.
Provides manual company and department organizational hierarchy mapping.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi import Body
from sqlalchemy import func
from sqlalchemy.orm import Session, aliased, selectinload

from api.deps import get_current_admin_user, get_super_admin_user, guarantee_superuser_if_admin_email
from bots.hunter_bot import search_jobs, search_jobs_for_user
from bots.network_bot import find_line_manager
from bots.questionnaire_bot import QuestionnaireBot
from services.candidate_verification import build_candidate_profile_from_structured_cv
from database import get_db
from enums import PlanType
from models import ActivityEvent, CreditLedger, JobApplication, SupportTicket, User, UserReview
from schemas import (
    AdminActivityEventResponse,
    AdminCandidateProfileResponse,
    AdminFeatureReviewRequest,
    AdminFunnelSummaryResponse,
    AdminProxyGenerateRequest,
    AdminProxyParseResponse,
    AdminProxySearchRequest,
    AdminRoleEmailRequest,
    AdminUserItem,
    AdminUserUpdate,
    DeepResearchRequest,
    DeepResearchResponse,
    DiscoveryGenerateRequest,
    DiscoveryGenerateResponse,
    FUNNEL_EVENT_TYPES,
    HunterJobItem,
    SupportTicketResponse,
    UserReviewResponse,
    ApplicationDetailResponse,
    ProfileResponse,
)
from services import credit_service
from services.activity_service import (
    purge_expired_anonymous_page_views,
    record_activity_event,
)
from services.hierarchy_service import get_department_hierarchy_map, get_target_manager_titles
from services.system_monitor import (
    clear_resolved_errors,
    get_errors_snapshot,
    get_system_monitor_snapshot,
    mark_error_resolved,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin Intelligence & Deep Research"])


@router.get("/activity", response_model=List[AdminActivityEventResponse])
def admin_get_activity(
    limit: int = Query(default=100, ge=1, le=500),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> List[AdminActivityEventResponse]:
    """Returns recent account and page activity without raw IP addresses."""
    purge_expired_anonymous_page_views(db)
    db.commit()
    actor = aliased(User)
    rows = (
        db.query(ActivityEvent, User.email, actor.email)
        .outerjoin(User, ActivityEvent.user_id == User.id)
        .outerjoin(actor, ActivityEvent.actor_user_id == actor.id)
        .filter(
            (ActivityEvent.expires_at.is_(None))
            | (ActivityEvent.expires_at > func.now())
        )
        .order_by(ActivityEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        AdminActivityEventResponse(
            id=event.id,
            event_type=event.event_type,
            user_id=event.user_id,
            user_email=user_email,
            actor_user_id=event.actor_user_id,
            actor_email=actor_email,
            page_path=event.page_path,
            country=event.country,
            city=event.city,
            created_at=event.created_at,
            expires_at=event.expires_at,
        )
        for event, user_email, actor_email in rows
    ]


@router.get("/funnel-summary", response_model=AdminFunnelSummaryResponse)
def admin_get_funnel_summary(
    window_days: int = Query(default=30, ge=1, le=365),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> AdminFunnelSummaryResponse:
    """Returns 30-day (or custom window) conversion funnel counts and step rates."""
    since = datetime.now(timezone.utc) - timedelta(days=window_days)
    rows = (
        db.query(ActivityEvent.event_type, func.count(ActivityEvent.id))
        .filter(
            ActivityEvent.event_type.in_(FUNNEL_EVENT_TYPES),
            ActivityEvent.created_at >= since,
        )
        .group_by(ActivityEvent.event_type)
        .all()
    )
    counts = {etype: 0 for etype in FUNNEL_EVENT_TYPES}
    for etype, total in rows:
        if etype in counts:
            counts[etype] = int(total or 0)

    def _pct(num: int, den: int) -> float:
        if den <= 0:
            return 0.0
        return round((num / den) * 100.0, 1)

    return AdminFunnelSummaryResponse(
        window_days=window_days,
        match_completed=counts["match_completed"],
        signup_completed=counts["signup_completed"],
        first_pack_generated=counts["first_pack_generated"],
        checkout_started=counts["checkout_started"],
        payment_succeeded=counts["payment_succeeded"],
        pack_downloaded=counts["pack_downloaded"],
        match_to_signup_pct=_pct(counts["signup_completed"], counts["match_completed"]),
        signup_to_first_pack_pct=_pct(counts["first_pack_generated"], counts["signup_completed"]),
        checkout_to_payment_pct=_pct(counts["payment_succeeded"], counts["checkout_started"]),
    )


@router.get("/users", response_model=List[AdminUserItem])
def admin_get_users(
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> List[AdminUserItem]:
    """
    ADMIN GATE: Returns a list of all candidate accounts on the platform
    including credits, role permissions, and subscription status.
    """
    users = db.query(User).order_by(User.created_at.desc()).all()
    return users


@router.get(
    "/users/{user_id}/profile",
    response_model=AdminCandidateProfileResponse,
)
def admin_get_candidate_profile(
    user_id: uuid.UUID,
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> AdminCandidateProfileResponse:
    """Reads one candidate's private career data; this endpoint never impersonates them."""
    target_user = (
        db.query(User)
        .options(
            selectinload(User.profile),
            selectinload(User.job_applications).selectinload(JobApplication.job_posting),
            selectinload(User.job_applications).selectinload(JobApplication.assets),
        )
        .filter(User.id == user_id)
        .first()
    )
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    record_activity_event(
        db,
        "admin_profile_view",
        user_id=target_user.id,
        actor_user_id=admin_user.id,
    )
    db.commit()

    return AdminCandidateProfileResponse(
        id=target_user.id,
        email=target_user.email,
        created_at=target_user.created_at,
        profile=(
            ProfileResponse.model_validate(target_user.profile)
            if target_user.profile
            else None
        ),
        applications=[
            ApplicationDetailResponse.model_validate(application)
            for application in target_user.job_applications
        ],
    )


@router.patch("/users/{user_id}", response_model=AdminUserItem)
def admin_update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> AdminUserItem:
    """
    ADMIN GATE: Adjusts credit balance and/or updates administrative permissions.
    Secondary admins cannot modify the Super-Admin or grant/revoke admin roles.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    is_actor_super = getattr(admin_user, "is_super_admin", False)
    if getattr(target_user, "is_super_admin", False) and not is_actor_super:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secondary admins cannot modify the Super-Admin.",
        )

    if payload.is_admin is not None:
        if not is_actor_super:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the Super-Admin can grant or revoke Admin roles.",
            )
        if getattr(target_user, "is_super_admin", False) and not payload.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Super-Admin cannot be demoted.",
            )
        target_user.is_admin = payload.is_admin

    if payload.credits_to_add:
        if payload.credits_to_add > 0:
            credit_service.grant_credits(
                db=db,
                user=target_user,
                amount=payload.credits_to_add,
                reason="admin_grant",
                reference_id=str(admin_user.id),
            )
        else:
            current_vac = (
                target_user.vacancy_credits
                if target_user.vacancy_credits is not None
                else (target_user.credits or 0)
            )
            new_vac = max(0, current_vac + payload.credits_to_add)
            delta = new_vac - current_vac
            target_user.vacancy_credits = new_vac
            target_user.credits = new_vac
            if delta != 0:
                db.add(
                    CreditLedger(
                        user_id=target_user.id,
                        amount=delta,
                        balance_after=new_vac,
                        wallet_type="vacancy",
                        reason="admin_adjustment",
                        reference_id=str(admin_user.id),
                    )
                )

    db.commit()
    db.refresh(target_user)
    logger.info(
        f"Admin {admin_user.email} updated user {target_user.email}: "
        f"credits_to_add={payload.credits_to_add}, is_admin={payload.is_admin}"
    )
    return target_user


@router.post("/users/promote", response_model=AdminUserItem)
def god_mode_promote_admin(
    payload: AdminRoleEmailRequest,
    super_admin: User = Depends(get_super_admin_user),
    db: Session = Depends(get_db),
) -> AdminUserItem:
    """
    SUPER-ADMIN (GOD MODE) ONLY:
    Grants role='admin' to any email address, pre-registering the account if they have not logged in yet.
    """
    normalized_email = payload.email.strip().lower()
    target_user = db.query(User).filter(func.lower(User.email) == func.lower(normalized_email)).first()

    if not target_user:
        target_user = User(
            email=normalized_email,
            auth_provider="otp",
            email_verified=False,
            role="admin",
            is_superuser=True,
            is_active=True,
            credits=9999,
            vacancy_credits=9999,
            contact_credits=9999,
            subscription_tier=PlanType.PRO_MONTHLY,
        )
        db.add(target_user)
        db.commit()
        db.refresh(target_user)
    else:
        target_user.role = "admin"
        target_user.is_superuser = True
        db.commit()
        db.refresh(target_user)

    target_user = guarantee_superuser_if_admin_email(target_user, db)
    logger.info(f"Super-Admin {super_admin.email} granted admin role to {normalized_email}")
    return target_user


def _revoke_admin_role(target_user: User, super_admin: User, db: Session) -> User:
    if getattr(target_user, "is_super_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The sole Super-Admin owner cannot be demoted or removed.",
        )
    target_user.role = "user"
    target_user.is_superuser = False
    target_user.subscription_tier = PlanType.FREE
    target_user.subscription_expires_at = None
    target_user.credits = 1
    target_user.vacancy_credits = 1
    target_user.contact_credits = 0
    db.commit()
    db.refresh(target_user)
    logger.info(f"Super-Admin {super_admin.email} revoked admin role from {target_user.email}")
    return target_user


@router.post("/users/demote", response_model=AdminUserItem)
def god_mode_demote_admin(
    payload: AdminRoleEmailRequest,
    super_admin: User = Depends(get_super_admin_user),
    db: Session = Depends(get_db),
) -> AdminUserItem:
    """
    SUPER-ADMIN (GOD MODE) ONLY:
    Revokes role='admin' from any secondary admin by email back to role='user'.
    """
    normalized_email = payload.email.strip().lower()
    target_user = db.query(User).filter(func.lower(User.email) == func.lower(normalized_email)).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _revoke_admin_role(target_user, super_admin, db)


@router.delete("/admins/{user_id}", response_model=AdminUserItem)
def god_mode_remove_admin(
    user_id: uuid.UUID,
    super_admin: User = Depends(get_super_admin_user),
    db: Session = Depends(get_db),
) -> AdminUserItem:
    """
    SUPER-ADMIN (GOD MODE) ONLY:
    Removes admin privileges from a secondary admin by user_id back to role='user'.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin user not found.")
    return _revoke_admin_role(target_user, super_admin, db)


@router.get("/support/tickets", response_model=List[SupportTicketResponse])
def admin_get_support_tickets(
    status_filter: Optional[str] = Query(None, description="Optional status filter: open, resolved"),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> List[SupportTicketResponse]:
    """
    ADMIN GATE: Lists all support tickets across the platform.
    """
    query = (
        db.query(SupportTicket)
        .options(selectinload(SupportTicket.user))
        .order_by(SupportTicket.created_at.desc())
    )
    if status_filter:
        query = query.filter(SupportTicket.status == status_filter)

    tickets = query.all()

    return [
        SupportTicketResponse(
            id=t.id,
            user_id=t.user_id,
            user_email=t.user.email if t.user else None,
            application_id=t.application_id,
            unlock_transaction_id=t.unlock_transaction_id,
            subject=t.subject,
            message=t.message,
            status=t.status,
            admin_notes=t.admin_notes,
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in tickets
    ]


@router.post(
    "/deep-research",
    response_model=DeepResearchResponse,
    status_code=status.HTTP_200_OK,
)
def deep_research_hierarchy(
    payload: DeepResearchRequest,
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> DeepResearchResponse:
    """
    Admin-only endpoint:
    Searches any company and department to manually construct the organizational
    hierarchy map and identify direct decision-makers.
    """
    logger.info(
        f"Admin {admin_user.email} running deep research for {payload.company_name} / {payload.department}"
    )

    # 1. Organizational hierarchy breakdown for the department
    hierarchy_map = get_department_hierarchy_map(payload.department)

    # 2. Derive direct decision maker titles
    sample_role = payload.job_title or f"{payload.department} Executive"
    target_titles = get_target_manager_titles(sample_role, payload.department)

    # 3. Discover decision-makers for the company
    identified_managers = []
    # Primary line manager
    primary_mgr = find_line_manager(
        company_name=payload.company_name,
        job_title=sample_role,
        department=payload.department,
    )
    if primary_mgr:
        identified_managers.append(primary_mgr)

    # If multiple target titles exist, search next level up
    if len(target_titles) > 1 and primary_mgr.get("title") != target_titles[1]:
        secondary_mgr = find_line_manager(
            company_name=payload.company_name,
            job_title=target_titles[1],
            department=payload.department,
        )
        if secondary_mgr and secondary_mgr.get("email") != primary_mgr.get("email"):
            identified_managers.append(secondary_mgr)

    return DeepResearchResponse(
        company_name=payload.company_name,
        department=payload.department,
        seniority_map=hierarchy_map,
        target_manager_titles=target_titles,
        identified_managers=identified_managers,
    )


# ==============================================================================
# ADMIN CANDIDATE PROXY MODE (Upload & Apply Behalf of Someone at 0 AED)
# ==============================================================================

def _map_location_to_country_code(location: Optional[str]) -> str:
    loc = (location or "").lower()
    if "saudi" in loc or "riyadh" in loc or "jeddah" in loc or "ksa" in loc:
        return "sa"
    if "qatar" in loc or "doha" in loc:
        return "qa"
    if "kuwait" in loc:
        return "kw"
    if "bahrain" in loc:
        return "bh"
    if "oman" in loc or "muscat" in loc:
        return "om"
    if "uk" in loc or "united kingdom" in loc or "london" in loc:
        return "gb"
    if "us" in loc or "united states" in loc or "america" in loc:
        return "us"
    return "ae"


@router.post("/proxy/parse-cv", response_model=AdminProxyParseResponse)
async def admin_proxy_parse_cv(
    file: UploadFile = File(...),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> AdminProxyParseResponse:
    """
    ADMIN GATE: Parses any third-party candidate's PDF/DOCX/TXT resume for Proxy Mode
    without touching the Admin's own Profile row.
    """
    filename = (file.filename or "").strip()
    if not filename.lower().endswith((".pdf", ".docx", ".doc", ".txt")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a valid PDF, DOCX, or TXT resume.",
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CV file is empty.")

    bot = QuestionnaireBot(db)
    raw_text = bot._extract_text_from_bytes(file_bytes, filename)
    parsed = bot.parse_uploaded_cv(file_bytes, filename)

    first = (parsed.get("first_name") or "").strip()
    last = (parsed.get("last_name") or "").strip()
    full_name = f"{first} {last}".strip() or "Candidate"
    inferred_title = (
        (parsed.get("target_job_title") or "").strip()
        or ((parsed.get("experience_json") or [{}])[0].get("title") if isinstance(parsed.get("experience_json"), list) and parsed.get("experience_json") else "")
        or ""
    )

    verified_result = build_candidate_profile_from_structured_cv(
        parsed if isinstance(parsed, dict) else {},
        profile=None,
        user=None,
    )

    return AdminProxyParseResponse(
        full_name=full_name,
        email=parsed.get("email") or None,
        phone=parsed.get("phone") or None,
        location=parsed.get("current_location") or "Dubai, UAE",
        linkedin_url=parsed.get("linkedin_url") or None,
        target_job_title=inferred_title,
        raw_cv_text=raw_text or parsed.get("experience") or "",
        skills=list(parsed.get("skills") or []),
        experience_summary=parsed.get("experience") or "",
        verified_profile=verified_result.profile,
        warnings=verified_result.warnings,
    )


@router.post("/proxy/search-jobs", response_model=List[HunterJobItem])
@router.post("/proxy/search", response_model=List[HunterJobItem], include_in_schema=False)
def admin_proxy_search_jobs(
    payload: AdminProxySearchRequest,
    admin_user: User = Depends(get_current_admin_user),
) -> List[HunterJobItem]:
    """
    ADMIN GATE: Searches matching jobs on behalf of a proxy candidate (GCC or Worldwide)
    with direct unmasked application links.
    """
    country_code = "us" if payload.worldwide else _map_location_to_country_code(payload.location)
    effective_location = "Worldwide" if payload.worldwide else payload.location
    jobs = search_jobs_for_user(
        target_job_title=payload.target_job_title,
        location=effective_location,
        country=country_code,
        skills=payload.skills,
        is_admin=True,
        mask_links=False,
        search_fn=search_jobs,
    )
    return [HunterJobItem(**j) for j in jobs[: payload.limit]]


@router.post("/proxy/generate-bundle", response_model=DiscoveryGenerateResponse)
@router.post("/proxy/generate", response_model=DiscoveryGenerateResponse, include_in_schema=False)
def admin_proxy_generate_application(
    payload: AdminProxyGenerateRequest,
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> DiscoveryGenerateResponse:
    """
    ADMIN GATE: Generates a 100% white-labeled application bundle (+ optional Line Manager outreach)
    for any proxy candidate at 0 AED and dispatches to the chosen delivery_email without altering
    the Admin's own database Profile.
    """
    from api.v1.applications import _execute_discovery_generation

    discovery_payload = DiscoveryGenerateRequest(
        job_title=payload.job_title,
        company_name=payload.company_name,
        job_description=payload.job_description or "",
        source_url=payload.apply_url or None,
        publisher=payload.source or "Direct",
        location=payload.location,
        add_manager=payload.include_manager_addon,
        language=payload.language,
        delivery_email=payload.delivery_email,
        candidate_override=payload.candidate_override,
    )
    return _execute_discovery_generation(
        payload=discovery_payload,
        current_user=admin_user,
        db=db,
    )
# ==============================================================================
# ADMIN REVIEWS & COMMENTS MODERATION
# ==============================================================================

@router.get("/reviews", response_model=List[UserReviewResponse])
def admin_list_reviews(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> List[UserReview]:
    """ADMIN GATE: Lists candidate reviews with nested replies for moderation."""
    return (
        db.query(UserReview)
        .options(selectinload(UserReview.comments))
        .order_by(UserReview.is_featured.desc(), UserReview.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.patch("/reviews/{review_id}/feature", response_model=UserReviewResponse)
def admin_feature_review(
    review_id: uuid.UUID,
    payload: Optional[AdminFeatureReviewRequest] = Body(default=None),
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> UserReview:
    """ADMIN GATE: Marks or unmarks a review as featured on public /match & /login."""
    review = (
        db.query(UserReview)
        .options(selectinload(UserReview.comments))
        .filter(UserReview.id == review_id)
        .first()
    )
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    if payload is not None and payload.is_featured is not None:
        review.is_featured = bool(payload.is_featured)
    else:
        review.is_featured = not bool(review.is_featured)

    db.commit()
    db.refresh(review)
    return review


@router.delete("/reviews/{review_id}")
def admin_delete_review(
    review_id: uuid.UUID,
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """ADMIN GATE: Deletes a review and all nested comments."""
    review = db.query(UserReview).filter(UserReview.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    db.delete(review)
    db.commit()
    return {"deleted": True, "review_id": str(review_id)}


@router.get("/system-monitor")
def admin_get_system_monitor(
    admin_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """ADMIN GATE: Live system health, connector status, traffic spikes and error log."""
    return get_system_monitor_snapshot(db)


@router.get("/system-monitor/errors")
def admin_get_system_monitor_errors(
    status_filter: str = Query(default="all", alias="status", pattern="^(all|open|resolved)$"),
    admin_user: User = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """ADMIN GATE: Returns buffered monitor errors filtered by resolution state."""
    items = get_errors_snapshot()
    if status_filter == "open":
        items = [item for item in items if not item.get("resolved")]
    elif status_filter == "resolved":
        items = [item for item in items if item.get("resolved")]
    return {
        "status": status_filter,
        "count": len(items),
        "items": items,
    }


@router.patch("/system-monitor/errors/{error_id}/resolve")
def admin_resolve_system_monitor_error(
    error_id: str,
    resolved: bool = Query(default=True),
    admin_user: User = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """ADMIN GATE: One-click mark a monitored error as fixed (or reopen it)."""
    updated = mark_error_resolved(error_id, resolved=resolved)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Monitored error not found.")
    return {"updated": True, "error": updated}


@router.post("/system-monitor/clear-resolved")
def admin_clear_resolved_system_monitor_errors(
    admin_user: User = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """ADMIN GATE: Remove all resolved error entries from the monitor buffer."""
    cleared = clear_resolved_errors()
    return {"cleared": cleared}
