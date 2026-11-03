"""
api/v1/community.py
--------------------
Community Job Board endpoints.
Allows candidates to share job opportunities and instantly analyze community-shared jobs
with Bot 3 (MatcherBot) without re-pasting the JD.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api.deps import get_current_user, get_current_user_profile
from bots.matcher_bot import MatcherBot
from database import get_db
from enums import ApplicationStatus
from models import CommunityPost, JobApplication, JobPosting, Profile, User
from schemas import (
    CommunityPostCreate,
    CommunityPostResponse,
    JobApplicationResponse,
)
from services import credit_service

router = APIRouter(prefix="/community", tags=["Community Job Board"])


@router.post("/posts", response_model=CommunityPostResponse, status_code=status.HTTP_201_CREATED)
def create_community_post(
    payload: CommunityPostCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommunityPostResponse:
    """
    Creates a new community job post.
    Requires authentication.
    """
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

    # 1. Deduct 1 credit upfront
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
