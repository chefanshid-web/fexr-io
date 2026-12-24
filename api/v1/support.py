"""
api/v1/support.py
------------------
Feedback & Dispute Support Ticket System.
Allows candidates to report issues (e.g. incorrect contact info on $1 unlock)
and allows administrators to review, resolve, and refund credits directly.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api.deps import get_current_user
from database import get_db
from models import JobApplication, SupportTicket, UnlockTransaction, User
from schemas import (
    SupportTicketCreate,
    SupportTicketResolveRequest,
    SupportTicketResponse,
)
from services import credit_service

router = APIRouter(tags=["Support & Disputes"])


@router.post("/support/ticket", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """
    Creates a new candidate support / dispute ticket.
    Optionally links to an application or unlock transaction.
    """
    tx_id = payload.transaction_id

    # Verify ownership if linking an application_id
    if payload.application_id:
        is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
        app_row = db.query(JobApplication).filter(JobApplication.id == payload.application_id).first()
        if not app_row or (app_row.user_id != current_user.id and not is_admin):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked application not found.",
            )

    # If transaction_id not explicitly provided, try to resolve from application_id
    if not tx_id and payload.application_id:
        latest_tx = (
            db.query(UnlockTransaction)
            .filter(
                UnlockTransaction.application_id == payload.application_id,
                UnlockTransaction.user_id == current_user.id,
            )
            .order_by(UnlockTransaction.created_at.desc())
            .first()
        )
        if latest_tx:
            tx_id = latest_tx.id

    ticket = SupportTicket(
        user_id=current_user.id,
        application_id=payload.application_id,
        unlock_transaction_id=tx_id,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    return SupportTicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        user_email=current_user.email,
        application_id=ticket.application_id,
        unlock_transaction_id=ticket.unlock_transaction_id,
        subject=ticket.subject,
        message=ticket.message,
        status=ticket.status,
        admin_notes=ticket.admin_notes,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


@router.get("/support/tickets", response_model=List[SupportTicketResponse])
def list_user_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SupportTicketResponse]:
    """
    Lists support tickets submitted by the authenticated user.
    """
    tickets = (
        db.query(SupportTicket)
        .filter(SupportTicket.user_id == current_user.id)
        .order_by(SupportTicket.created_at.desc())
        .all()
    )

    return [
        SupportTicketResponse(
            id=t.id,
            user_id=t.user_id,
            user_email=current_user.email,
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


# Admin ticket listing is registered canonically on admin_router (/admin/support/tickets)
from api.v1.admin import admin_get_support_tickets as list_all_admin_tickets


@router.post("/admin/support/tickets/{ticket_id}/resolve", response_model=SupportTicketResponse)
def resolve_support_ticket(
    ticket_id: UUID,
    payload: SupportTicketResolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """
    ADMIN GATE: Resolves a support ticket, adds notes, and optionally refunds 1 credit
    if linked to an UnlockTransaction.
    """
    is_admin = getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False)
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required."
        )

    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found."
        )

    # Execute refund if requested
    if payload.refund:
        target_user = ticket.user or db.query(User).filter(User.id == ticket.user_id).first()
        if target_user:
            is_manager_dispute = bool(
                ticket.unlock_transaction_id
                or ticket.application_id
                or "manager" in (ticket.subject or "").lower()
            )
            if is_manager_dispute:
                credit_service.grant_credits_package(
                    db=db,
                    user=target_user,
                    vacancy_amount=0,
                    contact_amount=1,
                    reason="admin_support_refund",
                    reference_id=str(ticket.id),
                )
            else:
                credit_service.grant_credits(
                    db=db,
                    user=target_user,
                    amount=1,
                    reason="admin_support_refund",
                    reference_id=str(ticket.id),
                )

        if ticket.unlock_transaction:
            ticket.unlock_transaction.status = "refunded"

        if ticket.application:
            ticket.application.has_unlocked_manager = False

    ticket.status = "resolved"
    if payload.admin_notes:
        ticket.admin_notes = payload.admin_notes.strip()

    db.commit()
    db.refresh(ticket)

    return SupportTicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        user_email=ticket.user.email if ticket.user else None,
        application_id=ticket.application_id,
        unlock_transaction_id=ticket.unlock_transaction_id,
        subject=ticket.subject,
        message=ticket.message,
        status=ticket.status,
        admin_notes=ticket.admin_notes,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )

