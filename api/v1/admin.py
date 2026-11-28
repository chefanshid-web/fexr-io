"""
api/v1/admin.py
---------------
Administrative and Deep Research endpoints for FLEXIR.AI.
Provides manual company and department organizational hierarchy mapping.
"""

import logging
from typing import Any, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.deps import get_current_admin_user, get_super_admin_user, guarantee_superuser_if_admin_email
from bots.network_bot import find_line_manager
from database import get_db
from enums import PlanType
from models import SupportTicket, User
from schemas import (
    AdminRoleEmailRequest,
    AdminUserItem,
    AdminUserUpdate,
    DeepResearchRequest,
    DeepResearchResponse,
    SupportTicketResponse,
)
from services import credit_service
from services.hierarchy_service import get_department_hierarchy_map, get_target_manager_titles

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin Intelligence & Deep Research"])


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
            target_user.credits = max(0, target_user.credits + payload.credits_to_add)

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
    query = db.query(SupportTicket).order_by(SupportTicket.created_at.desc())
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

