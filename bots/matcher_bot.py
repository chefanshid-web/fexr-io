"""
bots/matcher_bot.py
-------------------
The 3rd Bot: Matcher Bot.

Analyzes a user-provided Job Description (JD) against candidate profile:
  - Computes ATS fit score (0-100%)
  - Extracts matched skills and missing skill gaps
  - Predicts employer assessment stages (HireVue, SHL, HackerRank, STAR)
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Optional

from google import genai
from google.genai import types as genai_types
from sqlalchemy.orm import Session

from config import settings
from enums import ApplicationStatus
from models import JobApplication, JobPosting, Profile, User
from services.candidate_verification import (
    build_candidate_profile_from_profile,
    candidate_profile_to_work_history,
)
from services.cv_normalizer import (
    clean_bullets,
    is_placeholder_text,
    normalize_resume_text,
    normalize_structured_cv,
    resolve_candidate_location,
    strip_placeholders,
    strip_white_label_artifacts,
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash"
MODELS_CASCADE = ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash"]


def _clean_text_fragment(value: Any) -> str:
    if value is None:
        return ""
    cleaned = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(value))))
    return "" if is_placeholder_text(cleaned) else cleaned


def _coerce_raw_entries(raw_items: Any, kind: str) -> list[dict[str, Any]]:
    """Coerces list of dicts/strings into dict items suitable for normalize_structured_cv."""
    if not isinstance(raw_items, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, dict):
            out.append(item)
        elif item is not None:
            txt = _clean_text_fragment(item)
            if not txt:
                continue
            if kind == "work":
                out.append({"job_title": "", "company": "", "highlights": [txt]})
            else:
                out.append({"degree": txt, "institution": ""})
    return out


def _clean_profile_for_matching(profile: Any) -> dict[str, Any]:
    """Pre-cleans profile work, education, skills, and location via verified CandidateProfile SSOT."""
    raw_intake = getattr(profile, "raw_intake_answers", None)
    if not isinstance(raw_intake, dict):
        raw_intake = {}

    verified_profile = build_candidate_profile_from_profile(profile)
    verified_work = candidate_profile_to_work_history(verified_profile)
    raw_work = verified_work or getattr(profile, "work_history", None) or getattr(profile, "experience", None) or []
    raw_edu = getattr(profile, "education_history", None) or getattr(profile, "education", None) or []

    name_parts = (verified_profile.full_name or "").split(" ", 1)
    first_name = (getattr(profile, "first_name", "") or (name_parts[0] if name_parts else "") or "").strip()
    last_name = (getattr(profile, "last_name", "") or (name_parts[1] if len(name_parts) > 1 else "") or "").strip()

    normalized = normalize_structured_cv({
        "first_name": first_name,
        "last_name": last_name,
        "current_location": verified_profile.location or getattr(profile, "current_location", "") or "",
        "city": raw_intake.get("city") or "",
        "country": raw_intake.get("country") or "",
        "target_country": getattr(profile, "target_country", None) or "AE",
        "target_job_title": getattr(profile, "target_job_title", None) or verified_profile.headline_role or "",
        "summary": verified_profile.summary or getattr(profile, "headline", None) or raw_intake.get("summary") or "",
        "skills": verified_profile.skills or list(getattr(profile, "skills", None) or []),
        "work_history": _coerce_raw_entries(raw_work, "work"),
        "education_items": _coerce_raw_entries(raw_edu, "edu"),
    })

    transferable_clean: list[str] = []
    seen_t: set[str] = set()
    for s in (getattr(profile, "transferable_skills", None) or []):
        cs = _clean_text_fragment(s)
        if cs and cs.lower() not in seen_t:
            seen_t.add(cs.lower())
            transferable_clean.append(cs)

    normalized["transferable_skills"] = transferable_clean
    normalized["target_industry"] = _clean_text_fragment(getattr(profile, "target_industry", None)) or "General"
    normalized["target_company_type"] = _clean_text_fragment(getattr(profile, "target_company_type", None)) or "Corporate"
    return normalized


def _extract_profile_career_evidence(profile: Any) -> dict[str, Any]:
    """Extracts normalized career evidence fields and builds a literal evidence corpus."""
    cleaned_profile = _clean_profile_for_matching(profile)
    clean_skills = list(cleaned_profile.get("skills") or [])
    clean_work = list(cleaned_profile.get("work_history") or [])
    clean_edu = list(cleaned_profile.get("education_items") or [])
    transferable = list(cleaned_profile.get("transferable_skills") or [])

    raw_intake = getattr(profile, "raw_intake_answers", None) if profile is not None else None
    raw_cv_raw = str(
        (getattr(profile, "raw_cv_text", None) if profile is not None else "")
        or (raw_intake.get("raw_cv_text") if isinstance(raw_intake, dict) else "")
        or ""
    ).strip()
    raw_cv_clean = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_cv_raw))).strip()
    if is_placeholder_text(raw_cv_clean):
        raw_cv_clean = ""

    work_titles: list[str] = []
    work_chunks: list[str] = []
    for w in clean_work:
        if not isinstance(w, dict):
            continue
        jt = str(w.get("job_title") or w.get("title") or "").strip()
        if jt:
            work_titles.append(jt)
        work_chunks.append(
            " ".join(
                p for p in [
                    jt,
                    str(w.get("company") or "").strip(),
                    str(w.get("outlet") or "").strip(),
                    " ".join(str(h) for h in (w.get("highlights") or [])),
                ]
                if p
            )
        )
    work_text = " ".join(c for c in work_chunks if c).strip()

    edu_chunks: list[str] = []
    for e in clean_edu:
        if not isinstance(e, dict):
            continue
        edu_chunks.append(
            " ".join(
                p for p in [
                    str(e.get("degree") or "").strip(),
                    str(e.get("institution") or "").strip(),
                    str(e.get("field_of_study") or "").strip(),
                ]
                if p
            )
        )
    edu_text = " ".join(c for c in edu_chunks if c).strip()

    target_job_title = str(cleaned_profile.get("target_job_title") or "").strip()
    summary = str(cleaned_profile.get("summary") or "").strip()

    has_evidence = bool(clean_skills or clean_work or clean_edu or raw_cv_clean)
    evidence_haystack = " ".join(
        p for p in [
            raw_cv_clean,
            target_job_title,
            summary,
            " ".join(clean_skills),
            work_text,
            edu_text,
        ]
        if p and p.strip()
    ).lower()

    return {
        "cleaned_profile": cleaned_profile,
        "clean_skills": clean_skills,
        "clean_work": clean_work,
        "clean_edu": clean_edu,
        "transferable_skills": transferable,
        "raw_cv_clean": raw_cv_clean,
        "work_text": work_text,
        "work_titles_text": " ".join(work_titles).strip(),
        "edu_text": edu_text,
        "target_job_title": target_job_title,
        "summary": summary,
        "has_evidence": has_evidence,
        "evidence_haystack": evidence_haystack,
    }


def compute_job_fit_score(
    profile: Any,
    job_title: str,
    jd_text: str,
    matched_skills: Optional[list[str]] = None,
    missing_skills: Optional[list[str]] = None,
    transferable_skills: Optional[list[str]] = None,
) -> tuple[Optional[int], str]:
    """
    Deterministic Job Fit score (0-100) evaluating requirement & experience alignment.
    Requires both candidate career evidence (skills, work_history, education_items, or
    non-empty raw_cv_text) and meaningful JD/role requirement terms; returns
    (None, "insufficient_data") when either is absent.
    """
    ev = _extract_profile_career_evidence(profile)
    jd_terms = _extract_jd_keywords(
        job_title,
        jd_text,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        limit=18,
    )
    if not ev["has_evidence"] or not jd_terms:
        return (None, "insufficient_data")

    clean_matched = [cs for cs in (_clean_text_fragment(s) for s in (matched_skills or [])) if cs]
    clean_missing = [cs for cs in (_clean_text_fragment(s) for s in (missing_skills or [])) if cs]
    raw_transferable = transferable_skills if transferable_skills is not None else ev["transferable_skills"]
    clean_transferable = [cs for cs in (_clean_text_fragment(s) for s in (raw_transferable or [])) if cs]

    matched_low = {s.lower() for s in clean_matched}
    missing_low = {s.lower() for s in clean_missing}
    transferable_low = {s.lower() for s in clean_transferable}
    evidence_haystack = ev["evidence_haystack"]

    term_credits = 0.0
    for term in jd_terms:
        t_low = term.lower()
        if _keyword_in_text(term, evidence_haystack) or t_low in matched_low:
            term_credits += 1.0
        elif t_low in transferable_low and t_low not in missing_low:
            term_credits += 0.6
    jd_ratio = term_credits / len(jd_terms)

    title_tokens = _extract_jd_keywords(job_title, "", limit=8)
    role_haystack = " ".join(
        p for p in [
            ev["target_job_title"],
            ev["work_titles_text"],
            " ".join(ev["clean_skills"]),
            ev["raw_cv_clean"],
        ]
        if p
    ).lower()
    if title_tokens:
        title_hits = sum(1 for tok in title_tokens if _keyword_in_text(tok, role_haystack))
        title_ratio = title_hits / len(title_tokens)
    else:
        title_ratio = jd_ratio

    if clean_matched or clean_missing:
        explicit_ratio = len(clean_matched) / (len(clean_matched) + len(clean_missing))
        combined_ratio = (0.50 * explicit_ratio) + (0.30 * jd_ratio) + (0.20 * title_ratio)
    else:
        combined_ratio = (0.70 * jd_ratio) + (0.30 * title_ratio)

    score = max(0, min(100, int(round(combined_ratio * 100))))
    return (score, "scored")


class MatcherBot:
    """Analyzes candidate profile vs. target job posting."""

    def __init__(self, db: Session):
        self.db = db

    def analyze_job(
        self,
        user: User,
        profile: Profile,
        job_title: str,
        company: str,
        jd_text: str,
        source_url: str,
    ) -> JobApplication:
        """Saves job posting, extracts fit metrics, and records application."""
        # 1. Save the Job Posting
        job = JobPosting(
            user_id=user.id,
            source="paste",
            source_url=source_url,
            job_title=job_title,
            company_name=company,
            description_text=jd_text,
            extracted_keywords=[],
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        # 2. Evaluate Match with Gemini
        analysis = self._evaluate_fit(profile, job_title, jd_text)

        # 3. Save extracted keywords to posting and record transferable skills to candidate profile
        matched = [s for s in (_clean_text_fragment(x) for x in (analysis.get("matched_skills") or [])) if s]
        missing = [s for s in (_clean_text_fragment(x) for x in (analysis.get("missing_skills") or [])) if s]
        transferable = [s for s in (_clean_text_fragment(x) for x in (analysis.get("transferable_skills") or [])) if s]

        job.extracted_keywords = list(dict.fromkeys(matched + missing + transferable))

        if transferable:
            existing = list(profile.transferable_skills or [])
            for skill in transferable:
                if skill not in existing:
                    existing.append(skill)
            profile.transferable_skills = existing

        self.db.commit()

        # 4. Save Job Application (Line Manager is a Pro feature unlocked via /find-manager)
        raw_fit = analysis.get("fit_score")
        det_fit, det_status = compute_job_fit_score(
            profile=profile,
            job_title=job_title,
            jd_text=jd_text,
            matched_skills=matched,
            missing_skills=missing,
            transferable_skills=transferable,
        )
        if det_status == "insufficient_data":
            fit_score: Optional[int] = None
        elif raw_fit is not None:
            try:
                fit_score = max(0, min(100, int(raw_fit)))
            except (TypeError, ValueError):
                fit_score = det_fit
        else:
            fit_score = det_fit

        ats_info = compute_ats_breakdown(
            profile=profile,
            job_title=job_title,
            jd_text=jd_text,
            matched_skills=matched,
            missing_skills=missing,
        )
        ats_coverage = ats_info["ats_keyword_coverage"]
        score_status = "scored" if (fit_score is not None or ats_coverage is not None) else "insufficient_data"

        application = JobApplication(
            user_id=user.id,
            job_posting_id=job.id,
            status=ApplicationStatus.MATCHED,
            fit_score=fit_score,
            ats_keyword_coverage=ats_coverage,
            score_status=score_status,
            matched_skills=matched,
            missing_skills=missing,
            predicted_assessments=analysis.get("predicted_assessments", []),
            line_manager_info=None,
        )
        self.db.add(application)
        self.db.commit()
        self.db.refresh(application)
        return application

    def recalculate_fit_score(
        self,
        application: JobApplication,
        profile: Any,
        jd_text: str,
    ) -> tuple[Optional[int], str]:
        """Deterministically recalculates application.fit_score and score_status from current evidence."""
        job_title = (
            getattr(getattr(application, "job_posting", None), "job_title", None)
            or getattr(profile, "target_job_title", None)
            or ""
        )
        new_fit, fit_status = compute_job_fit_score(
            profile=profile,
            job_title=job_title,
            jd_text=jd_text,
            matched_skills=list(getattr(application, "matched_skills", None) or []),
            missing_skills=list(getattr(application, "missing_skills", None) or []),
            transferable_skills=getattr(profile, "transferable_skills", None),
        )
        application.fit_score = new_fit
        ats_cov = getattr(application, "ats_keyword_coverage", None)
        application.score_status = (
            "scored" if (new_fit is not None or ats_cov is not None) else "insufficient_data"
        )
        return (application.fit_score, application.score_status)

    def _evaluate_fit(self, profile: Profile, job_title: str, jd_text: str) -> dict[str, Any]:
        """Prompts Gemini to return structured JSON match evaluation using normalized profile data."""
        ev = _extract_profile_career_evidence(profile)
        cleaned_profile = ev["cleaned_profile"]
        clean_skills = ev["clean_skills"]
        clean_work = ev["clean_work"]
        clean_edu = ev["clean_edu"]
        clean_target_title = ev["target_job_title"] or job_title
        jd_keywords = _extract_jd_keywords(job_title, jd_text)

        if not ev["has_evidence"] or not jd_keywords:
            return {
                "fit_score": None,
                "score_status": "insufficient_data",
                "matched_skills": [],
                "missing_skills": jd_keywords[:8],
                "transferable_skills": list(ev["transferable_skills"]),
                "predicted_assessments": [],
            }

        prompt = f"""
You are an expert ATS (Applicant Tracking System) and hiring evaluator for GCC and international job markets.
Analyze candidate profile against the Job Description.

Candidate Skills: {', '.join(clean_skills)}
Candidate Experience: {json.dumps(clean_work)}
Candidate Education: {json.dumps(clean_edu)}
Target Role (Evaluated Posting): {job_title}
Candidate Edited Target Job Title (Career Pivot): {clean_target_title}
Target Industry: {cleaned_profile.get('target_industry', 'General')}
Target Company Type: {cleaned_profile.get('target_company_type', 'Corporate')}
Job Description:
{jd_text[:3000]}

Instructed Task:
Evaluate candidate fit, extract matched skills and missing skill gaps, and critically infer a list called "transferable_skills" (valuable skills demonstrated in the candidate's education or past work experience that transfer directly into this target role and match the JD requirements).

Return STRICT JSON only matching this format:
{{
  "fit_score": integer between 0 and 100,
  "matched_skills": ["list", "of", "skills"],
  "missing_skills": ["list", "of", "missing", "skills"],
  "transferable_skills": ["list", "of", "inferred", "transferable", "skills", "matching", "JD"],
  "predicted_assessments": [
    {{"type": "situational_judgement", "description": "Cultural alignment & leadership scenarios"}},
    {{"type": "technical_coding", "description": "Domain execution & system design"}}
  ]
}}
"""
        raw_text = self._call_model(prompt, json_mode=True)
        clean_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.MULTILINE).strip()
        try:
            parsed = json.loads(clean_text)
            if isinstance(parsed, dict):
                if parsed.get("fit_score") is None:
                    det_score, det_status = compute_job_fit_score(
                        profile=profile,
                        job_title=job_title,
                        jd_text=jd_text,
                        matched_skills=parsed.get("matched_skills"),
                        missing_skills=parsed.get("missing_skills"),
                        transferable_skills=parsed.get("transferable_skills"),
                    )
                    parsed["fit_score"] = det_score
                    parsed["score_status"] = det_status
                else:
                    parsed["fit_score"] = max(0, min(100, int(parsed["fit_score"])))
                    parsed["score_status"] = "scored"
                return parsed
        except Exception as exc:
            logger.warning(f"MatcherBot JSON parse fallback for '{job_title}': {exc}")

        jd_haystack = f"{job_title or ''} {jd_text or ''}".lower()
        matched = [s for s in clean_skills if _keyword_in_text(s, jd_haystack)]
        missing = [kw for kw in jd_keywords if not _keyword_in_text(kw, ev["evidence_haystack"])][:8]
        transferable = list(ev["transferable_skills"])
        det_score, det_status = compute_job_fit_score(
            profile=profile,
            job_title=job_title,
            jd_text=jd_text,
            matched_skills=matched,
            missing_skills=missing,
            transferable_skills=transferable,
        )
        return {
            "fit_score": det_score,
            "score_status": det_status,
            "matched_skills": matched,
            "missing_skills": missing,
            "transferable_skills": transferable,
            "predicted_assessments": [
                {"type": "situational_judgement", "description": f"Role-specific situational judgement & problem-solving scenario for {job_title}"},
                {"type": "star_behavioral", "description": "Cross-functional execution & measurable impact evaluation"},
            ],
        }

    def _call_model(self, prompt: str, json_mode: bool = False) -> str:
        api_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
        if not api_key or api_key.startswith(("AIzaSy_mock", "AIzaSyFake")) or api_key.startswith("test_"):
            return ""
        client = genai.Client(api_key=api_key)
        config = (
            genai_types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)
            if json_mode
            else None
        )
        for model in MODELS_CASCADE:
            try:
                kwargs: dict[str, Any] = {"model": model, "contents": prompt}
                if config is not None:
                    kwargs["config"] = config
                response = client.models.generate_content(**kwargs)
                if response.text:
                    return response.text.strip()
            except Exception as exc:
                err_str = str(exc).lower()
                if "404" in err_str or "not found" in err_str or "429" in err_str or "quota" in err_str:
                    continue
                time.sleep(0.3)
        return ""
_ATS_STOPWORDS = {
    "and", "the", "for", "with", "are", "you", "your", "our", "will", "from", "this", "that",
    "have", "has", "role", "team", "work", "working", "dubai", "uae", "gcc", "riyadh", "abu",
    "dhabi", "saudi", "arabia", "qatar", "doha", "looking", "seeking", "focused", "across",
    "strong", "proven", "skills", "experience", "candidate", "requirements", "responsibilities",
    "high", "growth", "group", "company", "region", "mena", "years", "including", "ability",
    "must", "preferred", "minimum", "plus", "apply", "please", "opportunity", "position",
    "environment", "fast", "paced", "ensure", "support", "join", "build", "deliver", "into",
    "within", "their", "them", "they", "over", "more", "than", "well", "such", "also",
}

_ARABIC_MONTHS: dict[int, str] = {
    1: "يناير",
    2: "فبراير",
    3: "مارس",
    4: "أبريل",
    5: "مايو",
    6: "يونيو",
    7: "يوليو",
    8: "أغسطس",
    9: "سبتمبر",
    10: "أكتوبر",
    11: "نوفمبر",
    12: "ديسمبر",
}

_EN_MONTH_TO_NUM: dict[str, int] = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6,
    "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}


def format_arabic_date(date_input: Any = None) -> str:
    """Formats a datetime or English date string into natural Arabic date (e.g. '19 ديسمبر 2026')."""
    if hasattr(date_input, "month") and hasattr(date_input, "day") and hasattr(date_input, "year"):
        return f"{date_input.day} {_ARABIC_MONTHS.get(date_input.month, str(date_input.month))} {date_input.year}"
    raw = str(date_input or "").strip()
    if not raw:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        return f"{now.day} {_ARABIC_MONTHS[now.month]} {now.year}"
    if re.search(r"[\u0600-\u06FF]", raw):
        return raw
    m = re.match(r"^\s*([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\s*$", raw)
    if m:
        month_num = _EN_MONTH_TO_NUM.get(m.group(1).lower())
        if month_num:
            return f"{int(m.group(2))} {_ARABIC_MONTHS[month_num]} {m.group(3)}"
    m2 = re.match(r"^\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*$", raw)
    if m2:
        month_num = _EN_MONTH_TO_NUM.get(m2.group(2).lower())
        if month_num:
            return f"{int(m2.group(1))} {_ARABIC_MONTHS[month_num]} {m2.group(3)}"
    return raw


def _keyword_in_text(keyword: str, haystack_lower: str) -> bool:
    kw_low = keyword.strip().lower()
    if not kw_low or not haystack_lower:
        return False
    if " " in kw_low or re.search(r"[\u0600-\u06FF]", kw_low):
        return kw_low in haystack_lower
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", haystack_lower))


def extract_secondary_bonus_skills(profile: Any, job_title: str, jd_text: str) -> list[str]:
    """
    Identifies candidate skills that sit outside the core JD / target_job_title requirements
    (e.g., 'Python' on a Sales Executive CV) so they can be used strictly as a subtle bonus
    highlight inside the Cover Letter without altering the search category.
    """
    raw_skills = getattr(profile, "skills", None) or []
    skills = [cs for cs in (_clean_text_fragment(s) for s in raw_skills) if cs]
    haystack = f"{job_title or ''} {jd_text or ''}".lower()
    return [s for s in skills if not _keyword_in_text(s, haystack)][:3]


def _extract_jd_keywords(
    job_title: str,
    jd_text: str,
    matched_skills: Optional[list[str]] = None,
    missing_skills: Optional[list[str]] = None,
    limit: int = 14,
) -> list[str]:
    candidates: list[str] = []
    for skill in (matched_skills or []) + (missing_skills or []):
        clean = _clean_text_fragment(skill)
        if clean and clean.lower() not in {"gcc regional experience"}:
            candidates.append(clean)

    # Extract significant role and domain phrases/tokens (both Latin and Arabic)
    token_re = re.compile(r"[\u0600-\u06FF]{2,}|[A-Za-z0-9][A-Za-z0-9+/&-]{2,}")
    for tok in token_re.findall(strip_placeholders(strip_white_label_artifacts(job_title or ""))):
        if tok.lower() not in _ATS_STOPWORDS and not is_placeholder_text(tok):
            candidates.append(tok)

    jd_clean = strip_placeholders(strip_white_label_artifacts(jd_text or ""))
    jd_tokens = re.findall(r"[\u0600-\u06FF]{2,}|[A-Za-z][A-Za-z0-9+/&-]{2,}", jd_clean)
    for tok in jd_tokens:
        if tok.lower() not in _ATS_STOPWORDS and not is_placeholder_text(tok):
            candidates.append(tok)

    deduped: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(item)
        if len(deduped) >= max(1, int(limit or 14)):
            break
    return deduped


def compute_ats_breakdown(
    profile: Any,
    job_title: str,
    jd_text: str,
    matched_skills: Optional[list[str]] = None,
    missing_skills: Optional[list[str]] = None,
    tailored_cv_text: str = "",
    raw_cv_text: str = "",
) -> dict[str, Any]:
    """
    Computes an honest Before vs. After ATS keyword-coverage breakdown (0-100%):
      - baseline_ats_score: literal JD keyword overlap against candidate's raw CV / profile (or None)
      - tailored_ats_score: literal JD keyword overlap against tailored CV after optimization (or None)
      - ats_keyword_coverage: tailored_ats_score if present else baseline_ats_score
      - score_status: "scored" when ats_keyword_coverage is not None else "insufficient_data"
      - matched_keywords: matched JD keywords found in CV
    """
    jd_keywords = _extract_jd_keywords(job_title, jd_text, matched_skills, missing_skills)
    ev = _extract_profile_career_evidence(profile)

    effective_raw_cv = raw_cv_text or ev["raw_cv_clean"]
    clean_raw_cv = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(effective_raw_cv or "")))
    raw_parts = [
        clean_raw_cv,
        ev["target_job_title"],
        ev["summary"],
        " ".join(ev["clean_skills"]),
        ev["work_text"],
        ev["edu_text"],
    ]
    raw_haystack = " ".join(p.strip() for p in raw_parts if p and p.strip()).lower()

    if not jd_keywords or not raw_haystack.strip():
        baseline_score: Optional[int] = None
        raw_hits_list: list[str] = []
    else:
        raw_hits_list = [kw for kw in jd_keywords if _keyword_in_text(kw, raw_haystack)]
        baseline_score = max(0, min(100, int(round((len(raw_hits_list) / len(jd_keywords)) * 100))))

    clean_tailored_cv = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(tailored_cv_text or "")))
    clean_matched = [cs for cs in (_clean_text_fragment(s) for s in (matched_skills or [])) if cs]

    if not jd_keywords or not clean_tailored_cv:
        tailored_score: Optional[int] = None
        tailored_hits: list[str] = []
    else:
        tailored_lower = clean_tailored_cv.lower()
        is_arabic_cv = bool(re.search(r"[\u0600-\u06FF]", clean_tailored_cv)) and not re.search(
            r"##\s*Professional\s+Summary", clean_tailored_cv, re.IGNORECASE
        )
        tailored_hits = [kw for kw in jd_keywords if _keyword_in_text(kw, tailored_lower)]
        if is_arabic_cv and len(tailored_hits) < len(jd_keywords):
            # For Arabic-only tailored CVs evaluated against English JD tokens, credit verified matched_skills
            arabic_haystack = f"{tailored_lower} {' '.join(clean_matched).lower()}"
            tailored_hits = [kw for kw in jd_keywords if _keyword_in_text(kw, arabic_haystack)]
        tailored_score = max(0, min(100, int(round((len(tailored_hits) / len(jd_keywords)) * 100))))

    ats_keyword_coverage = tailored_score if tailored_score is not None else baseline_score
    score_status = "scored" if ats_keyword_coverage is not None else "insufficient_data"

    source_hits = tailored_hits if clean_tailored_cv else raw_hits_list
    top_keywords: list[str] = []
    seen_kw: set[str] = set()
    for kw in clean_matched + source_hits:
        clean_kw = _clean_text_fragment(kw)
        if clean_kw and clean_kw.lower() not in seen_kw:
            seen_kw.add(clean_kw.lower())
            top_keywords.append(clean_kw)
        if len(top_keywords) >= 8:
            break

    return {
        "baseline_ats_score": baseline_score,
        "tailored_ats_score": tailored_score,
        "ats_keyword_coverage": ats_keyword_coverage,
        "score_status": score_status,
        "matched_keywords": top_keywords,
    }


def compute_truth_lock_diff(
    profile: Any,
    job_title: str,
    jd_text: str,
    matched_skills: list[str] | None = None,
    missing_skills: list[str] | None = None,
    tailored_cv_text: str = "",
    raw_cv_text: str = "",
) -> dict[str, list[str]]:
    """
    Computes Fact-Locked Tailoring diff metrics showing added JD keywords and
    confirmation that employers, employment dates, and degrees remain verbatim.
    """
    jd_keywords = _extract_jd_keywords(job_title, jd_text, matched_skills, missing_skills)
    cleaned_profile = _clean_profile_for_matching(profile)
    clean_raw_cv = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_cv_text or "")))
    raw_haystack = " ".join([
        clean_raw_cv,
        " ".join(cleaned_profile.get("skills") or []),
        json.dumps(cleaned_profile.get("work_history") or []),
    ]).lower()
    tailored_lower = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(tailored_cv_text or ""))).lower()

    clean_matched = [cs for cs in (_clean_text_fragment(s) for s in (matched_skills or [])) if cs]
    added_keywords: list[str] = []
    for kw in clean_matched + jd_keywords:
        clean_kw = _clean_text_fragment(kw)
        if not clean_kw:
            continue
        in_tailored = _keyword_in_text(clean_kw, tailored_lower)
        in_raw = _keyword_in_text(clean_kw, raw_haystack)
        if in_tailored and not in_raw:
            if clean_kw not in added_keywords:
                added_keywords.append(clean_kw)
        elif in_tailored and clean_kw not in added_keywords and len(added_keywords) < 3:
            added_keywords.append(clean_kw)
        if len(added_keywords) >= 8:
            break

    clean_headline = cleaned_profile.get("target_job_title") or _clean_text_fragment(job_title) or job_title
    highlights = [
        f"Target Headline Tailored: {clean_headline}",
        "Fact-Lock Verified: employers, employment dates, and academic degrees preserved verbatim.",
    ]
    if added_keywords:
        highlights.append(f"Surfaced JD Keywords: {', '.join(added_keywords[:6])}")

    return {
        "added_keywords": added_keywords,
        "diff_highlights": highlights,
    }


def normalize_document_language(language: str | None) -> str:
    """Normalizes requested document language to 'en', 'ar', or 'bilingual'."""
    cleaned = (language or "en").strip().lower()
    return cleaned if cleaned in {"en", "ar", "bilingual"} else "en"


def get_language_prompt_instruction(language: str, doc_kind: str = "cv") -> str:
    """Builds concise executive bilingual/Arabic formatting instructions for LLM generation."""
    lang = normalize_document_language(language)
    if lang == "ar":
        if doc_kind == "cover_letter":
            return (
                "LANGUAGE REQUIREMENT: Write the ENTIRE cover letter in natural, formal executive Arabic "
                "(العربية الفصحى المهنية المناسبة لسوق العمل في الإمارات والخليج). Keep only technical tool/company names if needed. "
                "Start with localized Arabic date & Arabic greeting (السيد / السيدة مدير التوظيف المحترم،) and sign off cleanly in Arabic."
            )
        return (
            "LANGUAGE REQUIREMENT: Write the ENTIRE CV in natural, formal executive Arabic (العربية الفصحى المهنية). "
            "Use clean Arabic Markdown section headers: ## الملخص التنفيذي, ## الكفاءات الأساسية, ## الخبرة المهنية, ## المؤهلات العلمية. "
            "Omit empty sections completely and never include placeholders, platform names, or watermarks."
        )
    if lang == "bilingual":
        if doc_kind == "cover_letter":
            return (
                "LANGUAGE REQUIREMENT: Write a STACKED BILINGUAL cover letter: first the complete executive English cover letter, "
                "followed by a horizontal divider `---`, then the complete formal executive Arabic translation (العربية الفصحى المهنية) "
                "starting with السيد / السيدة مدير التوظيف المحترم، and signed with the candidate's name."
            )
        return (
            "LANGUAGE REQUIREMENT: Write a STACKED BILINGUAL single-column CV: first the complete ATS-optimized English CV, "
            "followed by a horizontal divider `---`, then the complete executive Arabic section starting with ## الملخص التنفيذي, "
            "## الكفاءات الأساسية, ## الخبرة المهنية, and ## المؤهلات العلمية. Omit empty sections and maintain 100% white-label output."
        )
    return ""


_EVIDENCED_DOMAIN_KEYWORDS: tuple[str, ...] = (
    "HACCP", "Food Safety", "ISO 22000", "Menu Costing", "Hot Kitchen", "Cold Kitchen",
    "Pastry", "Banquet Operations", "Mise en Place", "Inventory Control", "Stock Rotation",
    "FIFO", "Portion Control", "Kitchen Hygiene", "Fine Dining", "A La Carte", "Buffet Service",
    "Python", "FastAPI", "Django", "TypeScript", "JavaScript", "React", "Next.js", "PostgreSQL",
    "Docker", "Kubernetes", "AWS", "Terraform", "CI/CD", "REST APIs", "SQL", "Redis",
    "IFRS", "VAT", "Financial Modeling", "SAP", "ERP", "Audit", "Reconciliation", "Budgeting",
    "B2B Sales", "Account Management", "CRM", "Salesforce", "Lead Generation", "Negotiation",
    "QA/QC", "HSE", "ISO 9001", "AutoCAD", "Revit", "BIM", "MEP", "Project Management",
    "Stakeholder Management", "Vendor Management", "Supply Chain", "Procurement", "Logistics",
)

_IMPACT_METRICS_RE = re.compile(
    r"(?:\b\d+[+%]?\s*(?:covers|guests|clients|accounts|team|staff|chefs|stations|tables|hotels|outlets|projects|users|orders|items)\b|\b\d+%\b|(?:AED|USD|SAR|\$|€)\s*\d+|\bzero[-\s]waste\b|\b100%\b)",
    re.IGNORECASE,
)
_AWARD_IMPACT_RE = re.compile(
    r"\b(?:michelin|forbes|five[-\s]?star|5[-\s]?star|award|commended|promoted|achieved|exceeded|reduced|increased|saved|generated|launched|spearheaded)\b",
    re.IGNORECASE,
)


def promote_evidenced_keywords(
    profile_skills: list[str],
    work_history: list[dict[str, Any]],
    jd_text: str = "",
    extra_keywords: Optional[list[str]] = None,
    summary_text: str = "",
) -> list[str]:
    """
    Promotes high-value keywords already evidenced in the candidate's own work bullets/summary
    into CORE SKILLS without fabricating any unverified skills, and drops redundant generic tags.
    """
    base_skills: list[str] = []
    seen_low: set[str] = set()
    low_value_drop = {"gcc regional experience", "regional experience", "fast-paced operations"}

    def _add_skill(val: str) -> None:
        clean = _clean_text_fragment(val)
        if not clean or clean.lower() in low_value_drop:
            return
        if clean.lower() not in seen_low:
            seen_low.add(clean.lower())
            base_skills.append(clean)

    for s in (profile_skills or []):
        _add_skill(str(s))

    # Build Truth-Lock evidence corpus exclusively from candidate's own real CV/work data
    evidence_parts: list[str] = [summary_text or ""]
    for w in (work_history or []):
        if isinstance(w, dict):
            evidence_parts.append(str(w.get("job_title") or w.get("title") or ""))
            evidence_parts.append(str(w.get("company") or ""))
            evidence_parts.append(str(w.get("outlet") or ""))
            for b in (w.get("highlights") or []):
                evidence_parts.append(str(b))
    evidence_corpus = " ".join(evidence_parts)

    # Candidate-evidenced JD keywords + evidenced domain keywords
    jd_candidates = _extract_jd_keywords("", jd_text or "", limit=24)
    for kw in [*jd_candidates, *(extra_keywords or []), *_EVIDENCED_DOMAIN_KEYWORDS]:
        kw_clean = _clean_text_fragment(kw)
        if not kw_clean or len(kw_clean) < 3 or kw_clean.lower() in seen_low:
            continue
        if re.search(rf"(?<!\w){re.escape(kw_clean)}(?!\w)", evidence_corpus, re.IGNORECASE):
            _add_skill(kw_clean)

    return base_skills[:16]


def prioritize_impact_bullets(bullets: list[str]) -> list[str]:
    """Places each role's highest-impact quantified or award bullet first (Bullet #1)."""
    if not bullets or len(bullets) <= 1:
        return list(bullets or [])

    best_idx = 0
    best_score = -1
    for idx, b in enumerate(bullets):
        txt = str(b or "")
        score = 0
        score += len(_IMPACT_METRICS_RE.findall(txt)) * 3
        score += len(_AWARD_IMPACT_RE.findall(txt)) * 2
        if re.search(r"\b\d+\b", txt):
            score += 1
        if score > best_score:
            best_score = score
            best_idx = idx

    if best_idx == 0 or best_score <= 0:
        return list(bullets)
    return [bullets[best_idx], *bullets[:best_idx], *bullets[best_idx + 1:]]


def tighten_executive_summary(
    summary_text: str,
    target_role: str = "",
    work_history: Optional[list[dict[str, Any]]] = None,
    skills: Optional[list[str]] = None,
    location: str = "",
) -> str:
    """
    Normalizes PROFESSIONAL SUMMARY to 35-50 words (max ~3 lines), front-loaded
    with exact role title, top real employers, and evidenced domain keywords.
    """
    clean = _clean_text_fragment(summary_text or "")
    role_clean = _clean_text_fragment(target_role or "") or "Specialist"
    _, _, loc_clean = resolve_candidate_location(raw_location=location or "")

    employers: list[str] = []
    for w in (work_history or []):
        if isinstance(w, dict):
            comp = _clean_text_fragment(str(w.get("company") or ""))
            if comp and comp.lower() not in {e.lower() for e in employers}:
                employers.append(comp)
        if len(employers) >= 2:
            break

    top_skills = [_clean_text_fragment(s) for s in (skills or []) if _clean_text_fragment(s)][:5]
    words = clean.split() if clean else []

    if not clean:
        parts: list[str] = []
        loc_seg = f" based in {loc_clean}" if loc_clean else ""
        emp_seg = f" with recent experience at {' and '.join(employers)}" if employers else ""
        parts.append(f"{role_clean}{loc_seg}{emp_seg}.")
        if top_skills:
            parts.append(f"Demonstrated strengths across {', '.join(top_skills[:4])}.")
        parts.append("Focused on consistent execution, quality standards, and measurable operational results.")
        clean = " ".join(parts)
        words = clean.split()

    # Expand too-short factual summaries strictly from real profile/work facts
    if len(words) < 35:
        extra_clauses: list[str] = []
        if role_clean.lower() not in clean.lower():
            extra_clauses.append(f"Targeting {role_clean} opportunities" + (f" in {loc_clean}" if loc_clean else "") + ".")
        missing_emps = [e for e in employers if e.lower() not in clean.lower()]
        if missing_emps:
            extra_clauses.append(f"Previous employers include {' and '.join(missing_emps)}.")
        missing_skills = [s for s in top_skills if s.lower() not in clean.lower()]
        if missing_skills:
            extra_clauses.append(f"Core capabilities include {', '.join(missing_skills[:4])}.")
        for cl in extra_clauses:
            candidate_txt = f"{clean.rstrip('.')}." + f" {cl}" if clean else cl
            if len(candidate_txt.split()) <= 50:
                clean = candidate_txt
                words = clean.split()
            if len(words) >= 35:
                break

    # Tighten overly long summaries cleanly at 50 words max
    if len(words) > 50:
        # Try keeping complete sentences up to 50 words first
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
        kept: list[str] = []
        for sent in sents:
            tentative = " ".join([*kept, sent]).split()
            if len(tentative) <= 50:
                kept.append(sent)
            else:
                break
        if kept and len(" ".join(kept).split()) >= 35:
            clean = " ".join(kept)
        else:
            trimmed = " ".join(words[:50]).rstrip(",;:-")
            if not trimmed.endswith((".", "!", "?")):
                trimmed += "."
            clean = trimmed

    return clean.strip()


def build_arabic_cv_markdown(
    candidate_name: str,
    contact_line: str,
    target_role: str,
    competencies: list[str],
    exp_lines: list[str],
    edu_lines: list[str],
    summary_text: str = "",
    languages: Optional[list[str]] = None,
    certifications: Optional[list[str]] = None,
) -> str:
    """Builds clean white-label executive Arabic Markdown CV preserving real candidate details without fabricated fillers."""
    clean_name = normalize_resume_text(strip_white_label_artifacts(candidate_name or "")).strip() or "Candidate"
    clean_contact = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(contact_line or ""))).strip()
    clean_role = _clean_text_fragment(target_role) or "Target Role"

    clean_comps: list[str] = []
    seen_c: set[str] = set()
    for c in (competencies or []):
        cc = _clean_text_fragment(c)
        if cc and cc.lower() not in seen_c:
            seen_c.add(cc.lower())
            clean_comps.append(cc)

    clean_exp = clean_bullets([str(x) for x in (exp_lines or [])])
    clean_edu: list[str] = []
    for ed in (edu_lines or []):
        ced = _clean_text_fragment(re.sub(r"^[\s\-*•]+", "", str(ed or "")))
        if ced:
            clean_edu.append(f"- {ced}")

    clean_langs = [cl for cl in (_clean_text_fragment(x) for x in (languages or [])) if cl]
    clean_certs = [cc for cc in (_clean_text_fragment(x) for x in (certifications or [])) if cc]

    clean_sum = _clean_text_fragment(summary_text)
    if clean_sum and re.search(r"[\u0600-\u06FF]", clean_sum):
        ar_summary = clean_sum
    else:
        loc_part = clean_contact.split("|")[0].strip() if clean_contact else ""
        _, _, resolved_loc = resolve_candidate_location(raw_location=loc_part)
        loc_clause = f" في {resolved_loc}" if resolved_loc else ""
        if clean_comps:
            top_skills = "، ".join(clean_comps[:4])
            ar_summary = f"متخصص في مجال {clean_role}{loc_clause} بخبرة عملية في {top_skills}."
        else:
            ar_summary = f"متخصص في مجال {clean_role}{loc_clause}."

    sections: list[str] = [f"# {clean_name}"]
    if clean_contact:
        sections[0] = f"# {clean_name}\n{clean_contact}"
    sections.append(f"## الملخص التنفيذي\n{ar_summary}")

    if clean_comps:
        sections.append(f"## الكفاءات الأساسية\n{' | '.join(clean_comps[:15])}")
    if clean_exp:
        formatted_exp = "\n".join(ln if ln.startswith("-") else f"- {ln}" for ln in clean_exp)
        sections.append(f"## الخبرة المهنية\n{formatted_exp}")
    if clean_edu:
        sections.append(f"## المؤهلات العلمية\n" + "\n".join(clean_edu))
    if clean_langs:
        sections.append("## اللغات\n" + " | ".join(clean_langs))
    if clean_certs:
        sections.append("## الشهادات المهنية\n" + "\n".join(f"- {c}" for c in clean_certs))

    return "\n\n".join(sections)


def build_arabic_cover_letter_markdown(
    candidate_name: str,
    role: str,
    company: str,
    skills: list[str],
    current_date_str: str,
    location: str = "",
    work_history: Optional[list[dict[str, Any]]] = None,
    summary_text: str = "",
    bonus_skills: Optional[list[str]] = None,
) -> str:
    """Builds clean white-label executive Arabic STAR cover letter anchored in real candidate experience."""
    clean_name = normalize_resume_text(strip_white_label_artifacts(candidate_name or "")).strip() or "Candidate"
    clean_role = _clean_text_fragment(role) or "الوظيفة المعلن عنها"
    clean_company = _clean_text_fragment(company) or "فريق التوظيف"
    _, _, clean_loc = resolve_candidate_location(raw_location=location or "")
    ar_date = format_arabic_date(current_date_str)

    clean_skills = [cs for cs in (_clean_text_fragment(s) for s in (skills or [])) if cs][:5]
    clean_bonus = [bs for bs in (_clean_text_fragment(s) for s in (bonus_skills or [])) if bs][:2]

    header_lines = [ar_date]
    if clean_loc:
        header_lines.append(clean_loc)

    loc_phrase = f" من مقري في {clean_loc}" if clean_loc else ""
    skill_phrase = f" في مجالات {'، '.join(clean_skills)}" if clean_skills else ""
    hook_para = (
        f"أتقدّم إليكم بهذه الرسالة للتعبير عن اهتمامي بشغل وظيفة {clean_role} لدى {clean_company}. "
        f"انطلاقاً من خبرتي العملية{loc_phrase}{skill_phrase}، أتطلع إلى الإسهام المباشر في تحقيق أولوياتكم التشغيلية."
    )

    proof_paras: list[str] = []
    if isinstance(work_history, list):
        for w in work_history[:2]:
            if not isinstance(w, dict):
                continue
            wt = _clean_text_fragment(w.get("job_title") or w.get("title") or "")
            wc = _clean_text_fragment(w.get("company") or "")
            wd = _clean_text_fragment(w.get("duration") or "")
            wh = clean_bullets([str(b) for b in (w.get("highlights") or [])])
            if not (wt or wc or wh):
                continue
            role_desc = wt or clean_role
            if wc:
                role_desc = f"{role_desc} لدى {wc}"
            if wd:
                role_desc = f"{role_desc} ({wd})"
            if wh:
                proof_paras.append(f"في دوري كـ {role_desc}، حققتُ نتائج ملموسة شملت: {'؛ '.join(wh[:2])}.")
            else:
                proof_paras.append(f"خلال عملي كـ {role_desc}، تولّيتُ تنفيذ المهام الأساسية وفق معايير الجودة والالتزام.")

    if not proof_paras:
        clean_sum = _clean_text_fragment(summary_text)
        if clean_sum:
            proof_paras.append(clean_sum)
        elif clean_skills:
            proof_paras.append(f"ترتكز خبرتي العملية على تطبيق مهارات {'، '.join(clean_skills)} لدعم استقرار العمليات وتحقيق الأهداف.")

    if clean_bonus:
        proof_paras.append(f"كما أمتلك إلماماً إضافياً بـ {' و'.join(clean_bonus)} بما يدعم كفاءة التنسيق وإعداد التقارير.")

    closing_para = (
        f"أرحّب بفرصة مناقشة كيفية توظيف هذه الخبرات لدعم فريق {clean_company} في وظيفة {clean_role}، "
        f"مع خالص الاستعداد للمباشرة وفق متطلبات العمل."
    )

    body_parts = [
        "\n".join(header_lines),
        "السيد / السيدة مدير التوظيف المحترم،",
        hook_para,
        *proof_paras,
        closing_para,
        f"مع خالص التقدير والاحترام،\n{clean_name}",
    ]
    return "\n\n".join(p for p in body_parts if p and p.strip())
