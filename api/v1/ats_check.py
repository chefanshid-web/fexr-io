"""
api/v1/ats_check.py
-------------------
8-Rule ATS CV Builder, /ats-check Engine, HITL Clarification State Machine,
6-Dimension Genuine Score Breakdown, FINAL_QA Highlight Test, and Watermark-Free
PDF/DOCX Exporters.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from api.deps import get_optional_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import CVSession, User
from schemas import (
    CVClarifyRequest,
    CVRegenerateRequest,
    CVSessionResponse,
)
from services.ats_final_qa import (
    apply_hitl_to_locked_facts,
    assemble_final_cv,
    render_and_verify_cv,
)
from services.ats_preflight import (
    MAX_UPLOAD_BYTES,
    extract_and_guard_document,
    run_preflight_audit,
)
from services.ats_scoring import compute_six_dimension_score
from services.cv_normalizer import format_white_label_filename, normalize_structured_cv
from services.rate_limiter import enforce_rate_limit, read_upload_with_limit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ats-check", tags=["ATS Check & CV Builder"])


def _get_session_or_404(
    db: Session,
    session_id: uuid.UUID,
    current_user: Optional[User],
) -> CVSession:
    session = db.query(CVSession).filter(CVSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV session not found.")
    if session.user_id is not None:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to access this CV session.",
            )
        is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
        if session.user_id != current_user.id and not is_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this CV session.")
    return session


def _serialize_session(session: CVSession) -> CVSessionResponse:
    return CVSessionResponse(
        session_id=session.id,
        status=session.status,
        target_role=session.target_role,
        target_market=session.target_market or "UAE/GCC",
        page_mode="2-page" if session.page_mode == "2-page" else "1-page",
        original_filename=session.original_filename,
        ocr_rescued=bool(session.ocr_rescued),
        page_count=int(session.page_count or 1),
        words_per_page=int(session.words_per_page or 0),
        locked_facts=session.locked_facts or {},
        raw_cv=session.raw_cv or {},
        audit_issues=session.audit_issues or [],
        hitl_questions=session.hitl_questions or [],
        user_answers=session.user_answers or {},
        final_cv=session.final_cv or {},
        score_breakdown=session.score_breakdown or {
            "before_total": 0,
            "after_total": 0,
            "dimensions": [],
            "deductions": [],
        },
        highlight_test_passed=bool(session.highlight_test_passed),
        highlight_test_details=session.highlight_test_details or {},
        ats_extracted_text=session.ats_extracted_text,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _refresh_hitl_resolved_state(
    questions: list[dict[str, Any]],
    user_answers: dict[str, Any],
) -> list[dict[str, Any]]:
    updated: list[dict[str, Any]] = []
    for q in questions or []:
        q_copy = dict(q)
        qid = q_copy.get("id")
        if qid and qid in user_answers:
            q_copy["current_value"] = user_answers[qid]
        updated.append(q_copy)
    return updated


@router.post("/sessions", response_model=CVSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_ats_session(
    request: Request,
    file: UploadFile = File(...),
    target_role: Optional[str] = Form(None),
    target_market: str = Form("UAE/GCC"),
    page_mode: str = Form("1-page"),
    job_description: Optional[str] = Form(None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> CVSessionResponse:
    """
    Uploads a CV (<= 10MB, <= 10 pages), runs column-aware extraction + Rule 3 OCR rescue,
    performs deterministic 8-rule pre-flight audit + Entity Lock, and initializes the HITL session.
    """
    enforce_rate_limit(
        request,
        scope="ats_create",
        limit=12,
        window_seconds=600,
        user_id=current_user.id if current_user else None,
        detail="Too many CV scan requests. Please wait a few minutes before uploading another CV.",
    )
    filename = (file.filename or "cv.pdf").strip()
    content_bytes = await read_upload_with_limit(file, MAX_UPLOAD_BYTES)

    safe_page_mode = "2-page" if (page_mode or "").strip().lower() == "2-page" else "1-page"

    # 1. UPLOADED -> PARSING
    session = CVSession(
        user_id=current_user.id if current_user else None,
        status="UPLOADED",
        target_role=target_role.strip() if target_role and target_role.strip() else None,
        target_market=(target_market or "UAE/GCC").strip() or "UAE/GCC",
        page_mode=safe_page_mode,
        job_description=job_description.strip() if job_description and job_description.strip() else None,
        original_filename=filename,
    )
    db.add(session)
    db.flush()

    session.status = "PARSING"
    try:
        extraction_meta = extract_and_guard_document(content_bytes, filename=filename)
    finally:
        # Release uploaded file bytes promptly to protect Render 512MB RAM
        del content_bytes
    raw_text = extraction_meta["raw_text"]
    session.raw_text = raw_text
    session.ocr_rescued = bool(extraction_meta["ocr_rescued"])
    session.page_count = int(extraction_meta["page_count"])
    session.words_per_page = int(extraction_meta["words_per_page"])

    # Parse extracted text cleanly without inventing unverified fields
    bot = QuestionnaireBot(db)
    parsed_raw = bot._heuristic_parse_cv(raw_text, filename=filename)
    normalized_raw = normalize_structured_cv(parsed_raw if isinstance(parsed_raw, dict) else {})
    if not normalized_raw.get("portfolio_url") and parsed_raw.get("portfolio_url"):
        normalized_raw["portfolio_url"] = parsed_raw.get("portfolio_url")

    # 2. VALIDATING
    session.status = "VALIDATING"
    preflight = run_preflight_audit(
        normalized_raw,
        raw_text=raw_text,
        extraction_meta=extraction_meta,
        target_role=session.target_role or normalized_raw.get("target_job_title"),
        target_market=session.target_market,
        job_description=session.job_description,
    )

    locked_facts = preflight["locked_facts"]
    hitl_questions = preflight["hitl_questions"]
    session.locked_facts = locked_facts
    session.raw_cv = normalized_raw
    session.audit_issues = preflight["audit_issues"]
    session.hitl_questions = hitl_questions
    session.user_answers = {}

    if not session.target_role:
        session.target_role = normalized_raw.get("target_job_title") or "Operations Specialist"

    # Generate initial preview CV & run genuine Before -> After baseline + FINAL_QA check
    final_cv, effective_facts = assemble_final_cv(
        normalized_raw,
        locked_facts,
        user_answers={},
        target_role=session.target_role,
        target_market=session.target_market,
        job_description=session.job_description,
    )
    qa_result = render_and_verify_cv(final_cv, effective_facts, page_mode=safe_page_mode)

    score_breakdown = compute_six_dimension_score(
        raw_cv=normalized_raw,
        final_cv=final_cv,
        raw_locked_facts=locked_facts,
        final_locked_facts=effective_facts,
        target_role=session.target_role or "",
        target_market=session.target_market,
        job_description=session.job_description or "",
        raw_text=raw_text,
        ats_invisible_initial=bool(extraction_meta.get("ats_invisible_initial")),
        highlight_test_passed=qa_result["highlight_test_passed"],
        user_answers={},
    )

    session.final_cv = final_cv
    session.score_breakdown = score_breakdown
    session.highlight_test_passed = bool(qa_result["highlight_test_passed"])
    session.highlight_test_details = qa_result["highlight_test_details"]
    session.ats_extracted_text = qa_result["ats_extracted_text"]

    if hitl_questions:
        # Transition VALIDATING -> NEEDS_CLARIFICATION -> AWAITING_USER_INPUT
        session.status = "NEEDS_CLARIFICATION"
        session.status = "AWAITING_USER_INPUT"
    else:
        session.status = "GENERATING"
        session.status = "FINAL_QA"
        session.status = "READY"

    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@router.get("/sessions/{session_id}", response_model=CVSessionResponse)
def get_ats_session(
    session_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> CVSessionResponse:
    """Resumes an existing /ats-check session cleanly from PostgreSQL."""
    session = _get_session_or_404(db, session_id, current_user)
    return _serialize_session(session)


@router.post("/sessions/{session_id}/clarify", response_model=CVSessionResponse)
def clarify_ats_session(
    session_id: uuid.UUID,
    payload: CVClarifyRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> CVSessionResponse:
    """
    Applies HITL clarification answers (updating locked_facts ONLY from explicit user input),
    transitions RE_EVALUATING -> GENERATING -> FINAL_QA -> READY, and runs Highlight Test.
    """
    enforce_rate_limit(
        request,
        scope="ats_clarify",
        limit=40,
        window_seconds=600,
        user_id=current_user.id if current_user else None,
    )
    session = _get_session_or_404(db, session_id, current_user)

    session.status = "RE_EVALUATING"
    merged_answers = dict(session.user_answers or {})
    for k, v in (payload.answers or {}).items():
        merged_answers[k] = v

    if payload.target_role is not None and payload.target_role.strip():
        session.target_role = payload.target_role.strip()
    if payload.target_market is not None and payload.target_market.strip():
        session.target_market = payload.target_market.strip()
    if payload.job_description is not None:
        session.job_description = payload.job_description.strip() or None
    if payload.page_mode is not None:
        session.page_mode = payload.page_mode

    session.user_answers = merged_answers
    flag_modified(session, "user_answers")

    # Rule 7: Update locked_facts ONLY from explicit user HITL submissions
    updated_facts = apply_hitl_to_locked_facts(session.locked_facts or {}, merged_answers)
    session.locked_facts = updated_facts
    flag_modified(session, "locked_facts")

    session.hitl_questions = _refresh_hitl_resolved_state(session.hitl_questions or [], merged_answers)
    flag_modified(session, "hitl_questions")

    session.status = "GENERATING"
    final_cv, effective_facts = assemble_final_cv(
        session.raw_cv or {},
        updated_facts,
        user_answers=merged_answers,
        target_role=session.target_role,
        target_market=session.target_market,
        job_description=session.job_description,
    )

    session.status = "FINAL_QA"
    qa_result = render_and_verify_cv(
        final_cv,
        effective_facts,
        page_mode="2-page" if session.page_mode == "2-page" else "1-page",
    )

    score_breakdown = compute_six_dimension_score(
        raw_cv=session.raw_cv or {},
        final_cv=final_cv,
        raw_locked_facts=session.locked_facts or {},
        final_locked_facts=effective_facts,
        target_role=session.target_role or "",
        target_market=session.target_market,
        job_description=session.job_description or "",
        raw_text=session.raw_text or "",
        ats_invisible_initial=bool((session.score_breakdown or {}).get("ats_invisible_initial")),
        highlight_test_passed=qa_result["highlight_test_passed"],
        user_answers=merged_answers,
    )

    session.final_cv = final_cv
    flag_modified(session, "final_cv")
    session.score_breakdown = score_breakdown
    flag_modified(session, "score_breakdown")
    session.highlight_test_passed = bool(qa_result["highlight_test_passed"])
    session.highlight_test_details = qa_result["highlight_test_details"]
    flag_modified(session, "highlight_test_details")
    session.ats_extracted_text = qa_result["ats_extracted_text"]
    session.status = "READY"

    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@router.post("/sessions/{session_id}/regenerate", response_model=CVSessionResponse)
def regenerate_ats_session(
    session_id: uuid.UUID,
    payload: CVRegenerateRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> CVSessionResponse:
    """Regenerates CV & re-runs FINAL_QA Highlight Test (e.g. toggling 1-Page vs 2-Page)."""
    clarify_req = CVClarifyRequest(
        answers={},
        target_role=payload.target_role,
        target_market=payload.target_market,
        job_description=payload.job_description,
        page_mode=payload.page_mode,
    )
    return clarify_ats_session(
        session_id=session_id,
        payload=clarify_req,
        request=request,
        current_user=current_user,
        db=db,
    )


@router.get("/sessions/{session_id}/export.pdf")
def export_ats_cv_pdf(
    session_id: uuid.UUID,
    request: Request,
    page_mode: Optional[str] = Query(None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Exports the 100% watermark-free single-column ATS PDF."""
    enforce_rate_limit(
        request,
        scope="ats_export",
        limit=30,
        window_seconds=600,
        user_id=current_user.id if current_user else None,
    )
    session = _get_session_or_404(db, session_id, current_user)
    effective_mode = "2-page" if (page_mode or session.page_mode) == "2-page" else "1-page"

    final_cv, effective_facts = assemble_final_cv(
        session.raw_cv or {},
        session.locked_facts or {},
        user_answers=session.user_answers or {},
        target_role=session.target_role,
        target_market=session.target_market,
        job_description=session.job_description,
    )
    qa = render_and_verify_cv(final_cv, effective_facts, page_mode=effective_mode)
    pdf_bytes = qa["pdf_bytes"]

    candidate_name = str(effective_facts.get("full_name") or "Candidate")
    role_title = str(final_cv.get("target_job_title") or session.target_role or "CV")
    filename = format_white_label_filename(candidate_name, role_title, doc_kind="cv", ext="pdf")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
            "X-Highlight-Test-Passed": "true" if qa["highlight_test_passed"] else "false",
        },
    )


@router.get("/sessions/{session_id}/export.docx")
def export_ats_cv_docx(
    session_id: uuid.UUID,
    request: Request,
    page_mode: Optional[str] = Query(None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Exports the 100% watermark-free single-column ATS DOCX with native Word XML styles."""
    enforce_rate_limit(
        request,
        scope="ats_export",
        limit=30,
        window_seconds=600,
        user_id=current_user.id if current_user else None,
    )
    session = _get_session_or_404(db, session_id, current_user)
    effective_mode = "2-page" if (page_mode or session.page_mode) == "2-page" else "1-page"

    final_cv, effective_facts = assemble_final_cv(
        session.raw_cv or {},
        session.locked_facts or {},
        user_answers=session.user_answers or {},
        target_role=session.target_role,
        target_market=session.target_market,
        job_description=session.job_description,
    )
    qa = render_and_verify_cv(final_cv, effective_facts, page_mode=effective_mode)
    docx_bytes = qa["docx_bytes"]

    candidate_name = str(effective_facts.get("full_name") or "Candidate")
    role_title = str(final_cv.get("target_job_title") or session.target_role or "CV")
    filename = format_white_label_filename(candidate_name, role_title, doc_kind="cv", ext="docx")

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(docx_bytes)),
        },
    )
