"""
api/v1/recruiter.py
-------------------
Recruiter / employer portal: company profile, job postings, and the candidate
pipeline.

Monetization mirrors the candidate side: posting jobs and viewing candidates
in-app is free, while revealing a candidate's contact details is a paid
per-contact action settled from the recruiter's contact-credit wallet (the same
wallet used by the candidate-side "Line Manager add-on").

Endpoints:
  - POST   /recruiter/onboard                     -> create/update company profile
  - GET    /recruiter/me                          -> profile + pipeline stats
  - GET    /recruiter/jobs                        -> list own jobs
  - POST   /recruiter/jobs                        -> create a job posting
  - GET    /recruiter/jobs/{job_id}               -> job detail + candidates
  - PATCH  /recruiter/jobs/{job_id}               -> update a job posting
  - DELETE /recruiter/jobs/{job_id}               -> delete a job posting
  - POST   /recruiter/jobs/{job_id}/candidates    -> invite a candidate by email
  - POST   /recruiter/jobs/{job_id}/apply         -> candidate self-applies to a job
  - PATCH  /recruiter/candidates/{link_id}        -> move a candidate between stages
  - POST   /recruiter/candidates/{link_id}/unlock -> reveal candidate contact (1 credit)
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.deps import get_current_recruiter, get_current_user
from database import get_db
from enums import CandidateStage, RecruiterJobStatus
from models import Profile, RecruiterCandidate, RecruiterJob, RecruiterProfile, User
from schemas import (
    RecruiterCandidateAdd,
    RecruiterCandidateContact,
    RecruiterCandidateResponse,
    RecruiterCandidateStageUpdate,
    RecruiterJobCreate,
    RecruiterJobDetailResponse,
    RecruiterJobResponse,
    RecruiterJobUpdate,
    RecruiterMeResponse,
    RecruiterProfileResponse,
    RecruiterProfileUpsert,
    RecruiterStats,
)
from services import credit_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recruiter", tags=["Recruiter Portal"])

# Cost, in contact credits, to reveal a single candidate's contact details.
CANDIDATE_UNLOCK_COST = 1


def _is_admin(user: User) -> bool:
    return bool(getattr(user, "is_admin", False) or getattr(user, "is_superuser", False))


def _match_score(job: RecruiterJob, profile: Optional[Profile]) -> int:
    """Naive requirement/skill overlap percentage (0-100)."""
    if not profile or not job.requirements:
        return 0
    req = {r.strip().lower() for r in job.requirements if r and r.strip()}
    if not req:
        return 0
    skills = {s.strip().lower() for s in (profile.skills or []) if s}
    return int(round(100 * len(req & skills) / len(req)))


def _build_contact(profile: Optional[Profile], user: User) -> RecruiterCandidateContact:
    first = (getattr(profile, "first_name", None) or "").strip()
    last = (getattr(profile, "last_name", None) or "").strip()
    full = (f"{first} {last}").strip() or None
    return RecruiterCandidateContact(
        full_name=full,
        email=user.email if user else None,
        phone=getattr(profile, "phone", None),
        location=getattr(profile, "current_location", None),
        linkedin_url=getattr(profile, "linkedin_url", None),
        headline=getattr(profile, "headline", None),
        target_job_title=getattr(profile, "target_job_title", None),
        skills=list(getattr(profile, "skills", None) or []),
    )


def _candidate_response(
    link: RecruiterCandidate,
    db: Session,
    reveal: bool,
) -> RecruiterCandidateResponse:
    """Serialize a pipeline entry, masking contact details unless revealed."""
    is_unlocked = bool(link.unlocked) or reveal
    contact = None
    if is_unlocked:
        candidate_user = db.query(User).filter(User.id == link.candidate_user_id).first()
        candidate_profile = (
            db.query(Profile).filter(Profile.user_id == link.candidate_user_id).first()
        )
        if candidate_user:
            contact = _build_contact(candidate_profile, candidate_user)
    return RecruiterCandidateResponse(
        id=link.id,
        job_id=link.job_id,
        stage=link.stage,
        source=link.source,
        match_score=link.match_score,
        note=link.note,
        is_unlocked=is_unlocked,
        applied_at=link.applied_at,
        created_at=link.created_at,
        contact=contact,
        contact_locked=not is_unlocked,
    )


def _job_response(job: RecruiterJob, candidate_count: int) -> RecruiterJobResponse:
    return RecruiterJobResponse(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        seniority=job.seniority,
        salary_min_aed=job.salary_min_aed,
        salary_max_aed=job.salary_max_aed,
        description=job.description,
        requirements=list(job.requirements or []),
        status=job.status,
        candidate_count=candidate_count,
        created_at=job.created_at,
    )


def _load_owned_job(db: Session, job_id: UUID, recruiter: User) -> RecruiterJob:
    job = db.query(RecruiterJob).filter(RecruiterJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job posting not found.")
    if job.recruiter_id != recruiter.id and not getattr(recruiter, "is_admin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this job posting.")
    return job


# ------------------------------------------------------------------ profile

@router.post("/onboard", response_model=RecruiterProfileResponse, status_code=status.HTTP_200_OK)
def onboard_recruiter(
    payload: RecruiterProfileUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecruiterProfileResponse:
    """Creates or updates the company profile and grants the recruiter role."""
    profile = (
        db.query(RecruiterProfile).filter(RecruiterProfile.user_id == current_user.id).first()
    )
    if not profile:
        profile = RecruiterProfile(user_id=current_user.id, company_name=payload.company_name)
        db.add(profile)

    profile.company_name = payload.company_name
    profile.company_website = payload.company_website
    profile.industry = payload.industry
    profile.company_size = payload.company_size
    profile.location = payload.location
    profile.about = payload.about
    profile.logo_url = payload.logo_url
    profile.contact_email = payload.contact_email
    profile.contact_phone = payload.contact_phone

    if getattr(current_user, "role", "") != "admin":
        current_user.role = "recruiter"

    db.commit()
    db.refresh(profile)
    db.refresh(current_user)
    logger.info(f"Recruiter profile upserted for user {current_user.email}")
    return profile


@router.get("/me", response_model=RecruiterMeResponse)
def get_recruiter_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecruiterMeResponse:
    """Returns the company profile plus high-level pipeline statistics."""
    profile = (
        db.query(RecruiterProfile).filter(RecruiterProfile.user_id == current_user.id).first()
    )

    jobs = db.query(RecruiterJob).filter(RecruiterJob.recruiter_id == current_user.id).all()
    links = (
        db.query(RecruiterCandidate)
        .filter(RecruiterCandidate.recruiter_id == current_user.id)
        .all()
    )

    stats = RecruiterStats(
        total_jobs=len(jobs),
        open_jobs=sum(1 for j in jobs if j.status == RecruiterJobStatus.OPEN),
        total_candidates=len(links),
        new_candidates=sum(1 for l in links if l.stage == CandidateStage.NEW),
        shortlisted=sum(1 for l in links if l.stage == CandidateStage.SHORTLISTED),
        in_interview=sum(1 for l in links if l.stage == CandidateStage.INTERVIEW),
        hired=sum(1 for l in links if l.stage == CandidateStage.HIRED),
    )

    return RecruiterMeResponse(
        has_profile=profile is not None,
        role=getattr(current_user, "role", "user"),
        profile=RecruiterProfileResponse.model_validate(profile) if profile else None,
        stats=stats,
    )


# --------------------------------------------------------------------- jobs

@router.get("/jobs", response_model=list[RecruiterJobResponse])
def list_recruiter_jobs(
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> list[RecruiterJobResponse]:
    """Lists all job postings owned by the current recruiter, newest first."""
    jobs = (
        db.query(RecruiterJob)
        .filter(RecruiterJob.recruiter_id == current_user.id)
        .order_by(RecruiterJob.created_at.desc())
        .all()
    )
    result = []
    for job in jobs:
        count = db.query(RecruiterCandidate).filter(RecruiterCandidate.job_id == job.id).count()
        result.append(_job_response(job, count))
    return result


@router.post("/jobs", response_model=RecruiterJobResponse, status_code=status.HTTP_201_CREATED)
def create_recruiter_job(
    payload: RecruiterJobCreate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterJobResponse:
    """Creates a job posting owned by the current recruiter."""
    profile = (
        db.query(RecruiterProfile).filter(RecruiterProfile.user_id == current_user.id).first()
    )

    company_name = profile.company_name if profile else "Confidential"
    job = RecruiterJob(
        recruiter_id=current_user.id,
        title=payload.title,
        company_name=company_name,
        location=payload.location,
        work_mode=payload.work_mode,
        employment_type=payload.employment_type,
        seniority=payload.seniority,
        salary_min_aed=payload.salary_min_aed,
        salary_max_aed=payload.salary_max_aed,
        description=payload.description,
        requirements=list(payload.requirements or []),
        status=payload.status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    logger.info(f"Recruiter {current_user.email} created job '{job.title}' ({job.id})")
    return _job_response(job, 0)


@router.get("/jobs/{job_id}", response_model=RecruiterJobDetailResponse)
def get_recruiter_job(
    job_id: UUID,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterJobDetailResponse:
    """Returns a job posting and its candidate pipeline (contacts may be masked)."""
    job = _load_owned_job(db, job_id, current_user)
    reveal = _is_admin(current_user)

    links = (
        db.query(RecruiterCandidate)
        .filter(RecruiterCandidate.job_id == job.id)
        .order_by(RecruiterCandidate.created_at.desc())
        .all()
    )
    candidates = [_candidate_response(link, db, reveal) for link in links]
    return RecruiterJobDetailResponse(
        job=_job_response(job, len(candidates)),
        candidates=candidates,
    )


@router.patch("/jobs/{job_id}", response_model=RecruiterJobResponse)
def update_recruiter_job(
    job_id: UUID,
    payload: RecruiterJobUpdate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterJobResponse:
    """Updates a job posting's fields and/or status."""
    job = _load_owned_job(db, job_id, current_user)

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(job, field, value)

    db.commit()
    db.refresh(job)
    count = db.query(RecruiterCandidate).filter(RecruiterCandidate.job_id == job.id).count()
    return _job_response(job, count)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_200_OK)
def delete_recruiter_job(
    job_id: UUID,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> dict:
    """Deletes a job posting and its pipeline entries."""
    job = _load_owned_job(db, job_id, current_user)
    db.delete(job)
    db.commit()
    return {"status": "success", "message": "Job posting deleted."}


# --------------------------------------------------------------- candidates

def _add_candidate_to_job(
    db: Session,
    job: RecruiterJob,
    candidate_user: User,
    source: str,
    note: Optional[str] = None,
) -> RecruiterCandidate:
    existing = (
        db.query(RecruiterCandidate)
        .filter(
            RecruiterCandidate.job_id == job.id,
            RecruiterCandidate.candidate_user_id == candidate_user.id,
        )
        .first()
    )
    if existing:
        return existing

    candidate_profile = db.query(Profile).filter(Profile.user_id == candidate_user.id).first()
    link = RecruiterCandidate(
        job_id=job.id,
        recruiter_id=job.recruiter_id,
        candidate_user_id=candidate_user.id,
        source=source,
        stage=CandidateStage.NEW,
        match_score=_match_score(job, candidate_profile),
        note=note,
        applied_at=datetime.now(timezone.utc),
    )
    db.add(link)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_race = (
            db.query(RecruiterCandidate)
            .filter(
                RecruiterCandidate.job_id == job.id,
                RecruiterCandidate.candidate_user_id == candidate_user.id,
            )
            .first()
        )
        if existing_race:
            return existing_race
        raise
    db.refresh(link)
    return link


@router.post(
    "/jobs/{job_id}/candidates",
    response_model=RecruiterCandidateResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_candidate(
    job_id: UUID,
    payload: RecruiterCandidateAdd,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterCandidateResponse:
    """Invites an existing FLEXIR user (by email) into a job's pipeline."""
    job = _load_owned_job(db, job_id, current_user)

    candidate_user = (
        db.query(User).filter(func.lower(User.email) == payload.email.strip().lower()).first()
    )
    if not candidate_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No FLEXIR user found with that email.",
        )
    if candidate_user.id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot add yourself.")

    link = _add_candidate_to_job(db, job, candidate_user, source="invited", note=payload.note)
    return _candidate_response(link, db, _is_admin(current_user))


@router.patch("/candidates/{link_id}", response_model=RecruiterCandidateResponse)
def update_candidate_stage(
    link_id: UUID,
    payload: RecruiterCandidateStageUpdate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterCandidateResponse:
    """Moves a candidate to a new pipeline stage and/or records a note."""
    link = db.query(RecruiterCandidate).filter(RecruiterCandidate.id == link_id).first()
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
    if link.recruiter_id != current_user.id and not getattr(current_user, "is_admin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this candidate.")

    link.stage = payload.stage
    if payload.note is not None:
        link.note = payload.note
    db.commit()
    db.refresh(link)

    return _candidate_response(link, db, _is_admin(current_user))


@router.post("/candidates/{link_id}/unlock", response_model=RecruiterCandidateResponse)
def unlock_candidate_contact(
    link_id: UUID,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db),
) -> RecruiterCandidateResponse:
    """
    Reveals a candidate's contact details.

    This is a paid per-contact action: one contact credit is deducted from the
    recruiter's wallet (the same wallet used by the candidate-side "Line Manager
    add-on"). Recruiters without credits receive a 402 so the UI can route them
    to purchase contact credits. Admins unlock for free.
    """
    link = db.query(RecruiterCandidate).filter(RecruiterCandidate.id == link_id).first()
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
    if link.recruiter_id != current_user.id and not _is_admin(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this candidate.")

    # Already unlocked: return the revealed contact without charging again.
    if link.unlocked:
        return _candidate_response(link, db, reveal=True)

    if not _is_admin(current_user):
        deducted = credit_service.deduct_contact_credits(
            db=db,
            user=current_user,
            amount=CANDIDATE_UNLOCK_COST,
            reason="unlock_recruiter_candidate",
            reference_id=str(link.id),
        )
        if not deducted:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Unlocking a candidate contact costs {CANDIDATE_UNLOCK_COST} contact "
                    "credit. Please top up your contact credits to continue."
                ),
            )

    link.unlocked = True
    link.unlocked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(link)
    return _candidate_response(link, db, reveal=True)


@router.post(
    "/jobs/{job_id}/apply",
    response_model=RecruiterCandidateResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply_to_recruiter_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecruiterCandidateResponse:
    """Candidate-side: applies the authenticated user to an open recruiter job."""
    job = db.query(RecruiterJob).filter(RecruiterJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job posting not found.")
    if job.status != RecruiterJobStatus.OPEN:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This job is not open.")
    if job.recruiter_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot apply to your own job.")

    link = _add_candidate_to_job(db, job, current_user, source="applied")
    return _candidate_response(link, db, reveal=False)
