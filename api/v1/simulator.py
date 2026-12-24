"""
api/v1/simulator.py
-------------------
Voice-Interactive AI Mock Interview Simulator endpoints:
  - POST /api/v1/simulator/start              -> Creates 5-question UAE/GCC interview session
  - POST /api/v1/simulator/{session_id}/answer -> Evaluates spoken transcript & returns STAR feedback + next question
  - GET  /api/v1/simulator/{session_id}        -> Retrieves persisted session & final scorecard
"""

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from api.deps import get_current_user
from bots.prep_bot import PrepBot
from database import get_db
from models import InterviewSession, JobApplication, Profile, User
from services.rate_limiter import enforce_rate_limit
from schemas import (
    SimulatorAnswerRequest,
    SimulatorAnswerResponse,
    SimulatorEvaluationItem,
    SimulatorQuestionItem,
    SimulatorSessionResponse,
    SimulatorStartRequest,
    SimulatorStartResponse,
    SimulatorSummary,
)

router = APIRouter(prefix="/simulator", tags=["Voice Interview Simulator"])


def _build_summary(session: InterviewSession) -> SimulatorSummary:
    evals = [SimulatorEvaluationItem(**e) for e in (session.evaluations or [])]
    if evals:
        avg = round(sum(e.score for e in evals) / len(evals))
    else:
        avg = session.overall_score or 0

    if avg >= 85:
        readiness = "Executive Ready"
    elif avg >= 70:
        readiness = "Strong Contender"
    else:
        readiness = "Needs Refinement"

    clarity = round(min(10.0, max(4.0, avg / 10.0)), 1)
    confidence = round(min(10.0, max(4.2, (avg + 3) / 10.0)), 1)
    exec_summary = (
        f"Across {len(evals)} spoken responses for {session.target_role} at {session.company_name}, "
        f"your overall interview readiness is {avg}% ({readiness}). "
        f"Focus on pairing every STAR answer with quantified UAE/GCC business outcomes in your opening two sentences."
    )

    return SimulatorSummary(
        overall_score=avg,
        readiness_label=readiness,
        clarity_score=clarity,
        confidence_score=confidence,
        executive_summary=exec_summary,
        evaluations=evals,
    )


def _get_owned_session(session_id: UUID, current_user: User, db: Session) -> InterviewSession:
    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin")
    query = db.query(InterviewSession).filter(InterviewSession.id == session_id)
    if not is_admin:
        query = query.filter(InterviewSession.user_id == current_user.id)
    session = query.first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview simulator session not found.",
        )
    return session


@router.post("/start", response_model=SimulatorStartResponse)
def start_voice_simulator(
    payload: SimulatorStartRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatorStartResponse:
    """
    Starts a 5-question UAE/GCC voice-interactive mock interview session.
    Accepts either an unlocked/analyzed `application_id` or standalone `target_role`.
    """
    enforce_rate_limit(
        request,
        scope="simulator_start",
        limit=15,
        window_seconds=600,
        user_id=current_user.id,
    )
    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "role", "") == "admin")
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()

    target_role = (payload.target_role or "").strip()
    company_name = (payload.company_name or "").strip()
    jd_text = (payload.job_description or "").strip()
    cv_summary = ""
    skills: list[str] = list(getattr(profile, "skills", None) or []) if profile else []
    linked_app_id: Optional[UUID] = None

    if payload.application_id is not None:
        app_query = db.query(JobApplication).filter(JobApplication.id == payload.application_id)
        if not is_admin:
            app_query = app_query.filter(JobApplication.user_id == current_user.id)
        application = app_query.first()
        if not application:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job application not found.",
            )
        linked_app_id = application.id
        job = application.job_posting
        if job:
            target_role = target_role or (job.job_title or "").strip()
            company_name = company_name or (job.company_name or "").strip()
            jd_text = jd_text or (job.description_text or "").strip()
        skills = list(dict.fromkeys((application.matched_skills or []) + skills))
        cv_asset = next(
            (a for a in (application.assets or []) if a.asset_type == "cv" and getattr(a, "is_current", True)),
            None,
        )
        if cv_asset and cv_asset.content_text:
            cv_summary = cv_asset.content_text[:1500]

    if not target_role and profile:
        target_role = (getattr(profile, "target_job_title", None) or "").strip()
    target_role = target_role or "Operations & Commercial Specialist"
    company_name = company_name or "Leading GCC Enterprise"

    if not cv_summary and profile:
        exp_items = getattr(profile, "experience", None) or []
        cv_summary = f"Target Role: {target_role}. Experience: {exp_items}"[:1200]

    prep_bot = PrepBot(db)
    questions = prep_bot.generate_voice_interview_questions(
        role=target_role,
        company=company_name,
        jd_text=jd_text,
        cv_summary=cv_summary,
        skills=skills,
        difficulty=payload.difficulty or "executive",
    )

    session = InterviewSession(
        user_id=current_user.id,
        application_id=linked_app_id,
        target_role=target_role,
        company_name=company_name,
        difficulty=(payload.difficulty or "executive").strip().lower(),
        questions=questions,
        evaluations=[],
        current_index=0,
        overall_score=None,
        status="in_progress",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    q_items = [SimulatorQuestionItem(**q) for q in questions]
    return SimulatorStartResponse(
        session_id=str(session.id),
        application_id=str(linked_app_id) if linked_app_id else None,
        target_role=session.target_role,
        company_name=session.company_name,
        difficulty=session.difficulty,
        total_questions=len(q_items),
        current_question_number=1,
        current_question=q_items[0],
        questions=q_items,
        status=session.status,
    )


@router.post("/{session_id}/answer", response_model=SimulatorAnswerResponse)
def submit_voice_simulator_answer(
    session_id: UUID,
    payload: SimulatorAnswerRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatorAnswerResponse:
    """
    Evaluates the candidate's spoken answer transcript via STAR rubric / Gemini,
    persists coaching feedback & STAR rewrite, and advances to the next question or final summary.
    """
    enforce_rate_limit(
        request,
        scope="simulator_answer",
        limit=45,
        window_seconds=600,
        user_id=current_user.id,
    )
    session = _get_owned_session(session_id, current_user, db)
    questions = list(session.questions or [])
    if session.status == "completed" or session.current_index >= len(questions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This interview session is already completed.",
        )

    active_q = questions[session.current_index]
    jd_text = ""
    cv_summary = ""
    if session.application_id:
        app = db.query(JobApplication).filter(JobApplication.id == session.application_id).first()
        if app and app.job_posting:
            jd_text = app.job_posting.description_text or ""
        if app:
            cv_asset = next((a for a in (app.assets or []) if a.asset_type == "cv" and getattr(a, "is_current", True)), None)
            if cv_asset and cv_asset.content_text:
                cv_summary = cv_asset.content_text[:1000]

    prep_bot = PrepBot(db)
    eval_result = prep_bot.evaluate_voice_interview_answer(
        role=session.target_role,
        company=session.company_name,
        question=active_q["question"],
        answer_text=payload.answer_text,
        jd_text=jd_text,
        cv_summary=cv_summary,
    )

    eval_entry: dict[str, Any] = {
        "question_index": int(active_q.get("index", session.current_index + 1)),
        "question": active_q["question"],
        "answer_text": payload.answer_text.strip(),
        "audio_duration_seconds": payload.audio_duration_seconds,
        "score": int(eval_result["score"]),
        "strengths": list(eval_result["strengths"]),
        "improvement_tip": eval_result["improvement_tip"],
        "star_rewrite": eval_result["star_rewrite"],
    }

    updated_evals = list(session.evaluations or [])
    updated_evals.append(eval_entry)
    session.evaluations = updated_evals
    flag_modified(session, "evaluations")

    session.current_index += 1
    is_completed = session.current_index >= len(questions)
    summary_obj: Optional[SimulatorSummary] = None
    next_q_obj: Optional[SimulatorQuestionItem] = None

    if is_completed:
        session.status = "completed"
        summary_obj = _build_summary(session)
        session.overall_score = summary_obj.overall_score
    else:
        next_q_obj = SimulatorQuestionItem(**questions[session.current_index])

    db.commit()
    db.refresh(session)

    return SimulatorAnswerResponse(
        session_id=str(session.id),
        question_index=eval_entry["question_index"],
        evaluation=SimulatorEvaluationItem(**eval_entry),
        is_completed=is_completed,
        total_questions=len(questions),
        current_question_number=len(questions) if is_completed else session.current_index + 1,
        next_question=next_q_obj,
        overall_score=session.overall_score,
        summary=summary_obj,
    )


@router.get("/{session_id}", response_model=SimulatorSessionResponse)
def get_voice_simulator_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatorSessionResponse:
    """Returns full state, questions, evaluations, and final scorecard for an interview session."""
    session = _get_owned_session(session_id, current_user, db)
    questions = [SimulatorQuestionItem(**q) for q in (session.questions or [])]
    evals = [SimulatorEvaluationItem(**e) for e in (session.evaluations or [])]
    is_done = session.status == "completed" or session.current_index >= len(questions)
    current_q = None if (is_done or not questions) else questions[session.current_index]
    summary = _build_summary(session) if evals else None

    return SimulatorSessionResponse(
        session_id=str(session.id),
        application_id=str(session.application_id) if session.application_id else None,
        target_role=session.target_role,
        company_name=session.company_name,
        difficulty=session.difficulty,
        status=session.status,
        total_questions=len(questions),
        current_question_number=len(questions) if is_done else min(len(questions), session.current_index + 1),
        current_question=current_q,
        questions=questions,
        evaluations=evals,
        overall_score=session.overall_score,
        summary=summary,
    )
