"""Persistence helpers for privacy-bounded platform activity events."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from models import ActivityEvent

ANONYMOUS_PAGE_VIEW_RETENTION = timedelta(days=90)


def record_activity_event(
    db: Session,
    event_type: str,
    *,
    user_id: Optional[UUID] = None,
    actor_user_id: Optional[UUID] = None,
    page_path: Optional[str] = None,
    country: Optional[str] = None,
    city: Optional[str] = None,
    now: Optional[datetime] = None,
) -> ActivityEvent:
    occurred_at = now or datetime.now(timezone.utc)
    expires_at = (
        occurred_at + ANONYMOUS_PAGE_VIEW_RETENTION
        if event_type == "page_view" and user_id is None
        else None
    )
    event = ActivityEvent(
        event_type=event_type,
        user_id=user_id,
        actor_user_id=actor_user_id,
        page_path=page_path,
        country=country,
        city=city,
        created_at=occurred_at,
        expires_at=expires_at,
    )
    db.add(event)
    return event


def purge_expired_anonymous_page_views(
    db: Session, *, now: Optional[datetime] = None
) -> int:
    cutoff = now or datetime.now(timezone.utc)
    deleted = (
        db.query(ActivityEvent)
        .filter(
            ActivityEvent.event_type == "page_view",
            ActivityEvent.user_id.is_(None),
            ActivityEvent.expires_at.is_not(None),
            ActivityEvent.expires_at <= cutoff,
        )
        .delete(synchronize_session=False)
    )
    return int(deleted)
