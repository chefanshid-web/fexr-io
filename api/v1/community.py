"""
api/v1/community.py
--------------------
Community Job Board endpoints.
Allows candidates to share job opportunities and instantly analyze community-shared jobs
with Bot 3 (MatcherBot) without re-pasting the JD.
"""

import re
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session, selectinload

from api.deps import get_current_user, get_current_user_profile
from bots.matcher_bot import MatcherBot
from database import get_db
from enums import ApplicationStatus
from models import CommunityPost, JobApplication, JobPosting, Profile, ReviewComment, User, UserReview
from schemas import (
    CommunityPostCreate,
    CommunityPostResponse,
    JobApplicationResponse,
    ReviewCommentCreate,
    ReviewCommentResponse,
    UserReviewCreate,
    UserReviewResponse,
)
from services import credit_service
from services.rate_limiter import enforce_rate_limit

router = APIRouter(prefix="/community", tags=["Community Job Board"])


@router.post("/posts", response_model=CommunityPostResponse, status_code=status.HTTP_201_CREATED)
def create_community_post(
    payload: CommunityPostCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommunityPostResponse:
    """
    Creates a new community job post.
    Requires authentication.
    """
    enforce_rate_limit(
        request,
        scope="community_post_create",
        limit=10,
        window_seconds=600,
        user_id=current_user.id,
        detail="Too many community posts created recently. Please wait a few minutes.",
    )
    post = CommunityPost(
        user_id=current_user.id,
        title=payload.title.strip(),
        company=payload.company.strip(),
        description=payload.description.strip(),
        location=payload.location.strip() if payload.location else None,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@router.get("/posts", response_model=List[CommunityPostResponse])
def list_community_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[CommunityPostResponse]:
    """
    Lists community job posts ordered newest first, with pagination.
    """
    posts = (
        db.query(CommunityPost)
        .order_by(CommunityPost.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return posts


@router.get("/posts/{post_id}", response_model=CommunityPostResponse)
def get_community_post(
    post_id: UUID,
    db: Session = Depends(get_db),
) -> CommunityPostResponse:
    """Retrieves a single community post by ID."""
    post = db.query(CommunityPost).filter(CommunityPost.id == post_id).first()
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Community post not found."
        )
    return post


@router.post("/posts/{post_id}/analyze", response_model=JobApplicationResponse, status_code=status.HTTP_201_CREATED)
def analyze_community_post(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    profile: Profile = Depends(get_current_user_profile),
    db: Session = Depends(get_db),
) -> JobApplicationResponse:
    """
    Instantly feeds the community post's description directly into MatcherBot (Bot 3).
    Deducts 1 credit upfront, creates JobPosting and JobApplication, and runs fit analysis.
    """
    post = db.query(CommunityPost).filter(CommunityPost.id == post_id).first()
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Community post not found."
        )

    # 1. Deduct 1 credit upfront (skip for active PRO_MONTHLY subscribers so failure doesn't mint free credits)
    has_sub = credit_service.has_active_subscription(current_user)
    credit_deducted = False
    if not has_sub:
        credit_deducted = credit_service.deduct_credits(
            db=db, user=current_user, amount=1, reason="community_job_analyze"
        )
        if not credit_deducted:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient credits to analyze job posting. Please purchase credits or upgrade to Pro.",
            )

    # 2. Matcher Bot Analysis (Bot 3)
    try:
        matcher = MatcherBot(db)
        application = matcher.analyze_job(
            user=current_user,
            profile=profile,
            job_title=post.title,
            company=post.company,
            jd_text=post.description,
            source_url=f"/community/{post.id}",
        )
        return application

    except Exception as exc:
        db.rollback()
        if credit_deducted:
            credit_service.grant_credits(
                db=db,
                user=current_user,
                amount=1,
                reason="refund_failed_analysis",
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to analyze community job posting. Deducted credit has been refunded.",
        )
def _sanitize_review_text(raw: str, min_len: int, field_label: str) -> str:
    """Strips HTML/script markup and normalizes whitespace safely."""
    no_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw or "", flags=re.IGNORECASE | re.DOTALL)
    no_tags = re.sub(r"<[^>]+>", " ", no_scripts)
    cleaned = re.sub(r"\s+", " ", no_tags).strip()
    if len(cleaned) < min_len:
        raise HTTPException(
            status_code=422,
            detail=f"{field_label} must be at least {min_len} plain-text characters.",
        )
    return cleaned


def _resolve_reviewer_identity(current_user: User, db: Session, requested_name: Optional[str]) -> tuple[str, Optional[str]]:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    profile_name = ""
    role_badge = None
    if profile:
        profile_name = f"{profile.first_name or ''} {profile.last_name or ''}".strip()
        role_badge = (profile.target_job_title or "").strip() or None

    if getattr(current_user, "is_super_admin", False):
        role_badge = "Super-Admin"
    elif getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin":
        role_badge = "Admin"

    if requested_name and requested_name.strip():
        display = _sanitize_review_text(requested_name, 2, "Display name")[:120]
    elif profile_name:
        display = profile_name[:120]
    else:
        display = (current_user.email.split("@")[0].replace(".", " ").title() or "Candidate")[:120]

    return display, role_badge


@router.get("/reviews", response_model=List[UserReviewResponse])
def list_community_reviews(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[UserReview]:
    """Lists verified user reviews and their nested comment threads, newest first."""
    return (
        db.query(UserReview)
        .options(selectinload(UserReview.comments))
        .order_by(UserReview.is_featured.desc(), UserReview.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.post("/reviews", response_model=UserReviewResponse, status_code=status.HTTP_201_CREATED)
def create_community_review(
    payload: UserReviewCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserReview:
    """Allows an authenticated candidate to publish a 1-5 star review."""
    display_name, _ = _resolve_reviewer_identity(current_user, db, payload.display_name)
    target_role = _sanitize_review_text(payload.target_role, 2, "Target role")[:150]
    city = _sanitize_review_text(payload.city, 2, "City")[:100]
    comment_text = _sanitize_review_text(payload.comment_text, 10, "Review comment")[:2000]

    review = UserReview(
        user_id=current_user.id,
        display_name=display_name,
        target_role=target_role,
        city=city,
        rating=payload.rating,
        comment_text=comment_text,
        is_featured=False,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


@router.post("/reviews/{review_id}/comments", response_model=ReviewCommentResponse, status_code=status.HTTP_201_CREATED)
def add_review_comment(
    review_id: UUID,
    payload: ReviewCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewComment:
    """Allows an authenticated user to reply to an existing review."""
    review = db.query(UserReview).filter(UserReview.id == review_id).first()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found.",
        )

    display_name, role_badge = _resolve_reviewer_identity(current_user, db, payload.display_name)
    comment_text = _sanitize_review_text(payload.comment_text, 2, "Reply")[:1000]

    comment = ReviewComment(
        review_id=review.id,
        user_id=current_user.id,
        display_name=display_name,
        role_badge=role_badge,
        comment_text=comment_text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment
