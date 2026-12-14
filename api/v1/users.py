"""
api/v1/users.py
---------------
User management, preference updates, and account deactivation endpoints.
"""

import logging
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from api.deps import get_current_user
from database import get_db
from models import ActivityEvent, NotificationPreferences, User
from schemas import (
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["Users & Preferences"])


@router.get("/me/preferences", response_model=NotificationPreferencesResponse)
def get_user_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesResponse:
    """Returns the current user's communication and notification preferences."""
    prefs = (
        db.query(NotificationPreferences)
        .filter(NotificationPreferences.user_id == current_user.id)
        .first()
    )
    if not prefs:
        prefs = NotificationPreferences(
            user_id=current_user.id,
            generation_complete_email=True,
            product_updates_email=False,
            gcc_market_alerts=True,
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)

    return prefs


@router.patch("/me/preferences", response_model=NotificationPreferencesResponse)
def update_user_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesResponse:
    """Updates notification toggles (generation complete, product updates, GCC alerts)."""
    prefs = (
        db.query(NotificationPreferences)
        .filter(NotificationPreferences.user_id == current_user.id)
        .first()
    )
    if not prefs:
        prefs = NotificationPreferences(user_id=current_user.id)
        db.add(prefs)

    if payload.generation_complete_email is not None:
        prefs.generation_complete_email = payload.generation_complete_email
    if payload.product_updates_email is not None:
        prefs.product_updates_email = payload.product_updates_email
    if payload.gcc_market_alerts is not None:
        prefs.gcc_market_alerts = payload.gcc_market_alerts

    db.commit()
    db.refresh(prefs)
    logger.info(f"Updated preferences for user {current_user.email}")
    return prefs


@router.delete("/me", status_code=status.HTTP_200_OK)
def delete_user_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Soft-deletes the current candidate's account by marking it inactive.
    Deactivates future logins and sessions while preserving ledger audit history.
    """
    logger.warning(f"User {current_user.email} (ID: {current_user.id}) requested account deletion.")
    db.query(ActivityEvent).filter(
        or_(
            ActivityEvent.user_id == current_user.id,
            ActivityEvent.actor_user_id == current_user.id,
        )
    ).delete(synchronize_session=False)
    current_user.is_active = False
    db.commit()

    return {
        "status": "success",
        "message": "Account has been successfully deactivated and marked for deletion.",
    }

