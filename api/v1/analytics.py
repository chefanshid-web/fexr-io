"""Privacy-bounded first-party page-visit collection."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from api.deps import get_db, get_optional_current_user
from models import User
from schemas import FunnelEventRequest, PageVisitRequest
from services.activity_service import (
    purge_expired_anonymous_page_views,
    record_activity_event,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.post("/page-view", status_code=status.HTTP_202_ACCEPTED)
def record_page_view(
    payload: PageVisitRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    purge_expired_anonymous_page_views(db)
    record_activity_event(
        db,
        "page_view",
        user_id=current_user.id if current_user else None,
        page_path=payload.page_path,
    )
    db.commit()
    return {"status": "recorded"}


@router.post("/event", status_code=status.HTTP_202_ACCEPTED)
def record_funnel_event(
    payload: FunnelEventRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Records a privacy-bounded conversion funnel milestone with zero PII or CV text."""
    purge_expired_anonymous_page_views(db)
    record_activity_event(
        db,
        payload.event_type,
        user_id=current_user.id if current_user else None,
        page_path=payload.page_path,
        country=payload.country,
    )
    db.commit()
    return {"status": "recorded", "event_type": payload.event_type}
