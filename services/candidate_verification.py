"""
services/candidate_verification.py
----------------------------------
Verify stage of the FLEXIR.AI Parse -> Verify -> Generate pipeline.

Builds a single verified ``CandidateProfile`` (the SSOT) from parsed CV data so
both the CV and cover-letter generators consume identical normalized facts.

Guardrails:
  * Dates are normalized to ``Mon YYYY`` / ``Present``. Year-only or unparseable
    dates are never silently invented - they are kept and flagged ``needs_review``.
  * Split/rehire tenures for the same role are merged into one ``ExperienceItem``
    with the extra ranges stored in ``additional_date_ranges``.
  * Photos are only bound when they originate from the current user/session.
    Stock or AI-generated fallbacks are never used; the mode degrades to ``none``.
  * Cover-letter date ranges are checked against the verified CV tenures.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Iterable, Literal, Optional

from schemas import CandidateProfile, ExperienceItem, ParseCVResponse
from services.cv_normalizer import (
    _DATE_RANGE_SCAN_RE,
    is_internal_platform_email,
    normalize_date_token,
    normalize_duration_range,
    normalize_structured_cv,
)

PhotoMode = Literal["original", "uploaded", "none"]

_MONTH_YEAR_RE = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+((?:19|20)\d{2})$"
)
_YEAR_ONLY_RE = re.compile(r"^(?:19|20)\d{2}$")
_MONTH_INDEX = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

_STOCK_OR_AI_PHOTO_RE = re.compile(
    r"(unsplash|pexels|pixabay|thispersondoesnotexist|generated\.photos|randomuser\.me|"
    r"pravatar|ui-avatars|dicebear|placeholder\.com|placehold\.co|loremflickr|"
    r"dummyimage|avatars\.githubusercontent\.com|ai[-_ ]?generated|ai[-_ ]?avatar|"
    r"stock[-_ ]?photo)",
    re.IGNORECASE,
)
_DATA_IMAGE_RE = re.compile(r"^data:image\/[a-z0-9.+-]+;base64,", re.IGNORECASE)
_HTTP_URL_RE = re.compile(r"^https?://", re.IGNORECASE)

_EXPERIENCE_ID_NAMESPACE = uuid.UUID("6f2b1d1c-5c3e-4f4a-9d6d-2f7f3b8c9a10")


def normalize_month_year(raw: Any) -> tuple[str, bool, str]:
    """Return ``(token, needs_review, note)`` for one date value.

    ``token`` is normalized to ``Mon YYYY`` or ``Present``. Year-only values are
    preserved as ``YYYY`` and flagged because no month can be inferred.
    """
    token = normalize_date_token(raw)
    if not token:
        return "", True, "date missing"
    if token == "Present":
        return "Present", False, ""
    if _MONTH_YEAR_RE.match(token):
        return token, False, ""
    if _YEAR_ONLY_RE.match(token):
        return token, True, "month missing"
    return "", True, "unrecognized date format"


def _month_index(token: str) -> Optional[tuple[int, int]]:
    match = _MONTH_YEAR_RE.match(token)
    if match:
        return int(match.group(2)), _MONTH_INDEX[match.group(1)]
    if _YEAR_ONLY_RE.match(token):
        return int(token), 1
    return None


def _parse_entry_dates(entry: dict[str, Any]) -> tuple[str, str, bool, str]:
    """Resolve normalized start/end dates for one work-history entry."""
    start_raw = str(entry.get("start_date") or "").strip()
    end_raw = str(entry.get("end_date") or "").strip()
    is_current = bool(entry.get("is_current"))
    duration = str(entry.get("duration") or "").strip()

    if (not start_raw or not end_raw) and duration:
        ranged = normalize_duration_range(duration)
        if "–" in ranged:
            left, right = (part.strip() for part in ranged.split("–", 1))
            start_raw = start_raw or left
            end_raw = end_raw or right
        elif ranged and not start_raw:
            start_raw = ranged

    start, start_review, start_note = normalize_month_year(start_raw)
    if is_current or normalize_date_token(end_raw) == "Present":
        end, end_review, end_note = "Present", False, ""
    else:
        end, end_review, end_note = normalize_month_year(end_raw)

    notes: list[str] = []
    if start_review and start_note:
        notes.append(f"start {start_note}")
    if end_review and end_note:
        notes.append(f"end {end_note}")

    needs_review = bool(start_review or end_review or not start or not end)
    if not start:
        notes.append("start date missing")
    if not end:
        notes.append("end date missing")

    if start and end and end != "Present":
        start_idx, end_idx = _month_index(start), _month_index(end)
        if start_idx and end_idx and end_idx < start_idx:
            needs_review = True
            notes.append("end date precedes start date")

    return start, end, needs_review, "; ".join(dict.fromkeys(notes))


def _range_label(start: str, end: str) -> str:
    return f"{start} – {end}"


def _clean_bullets(raw: Any) -> list[str]:
    if isinstance(raw, str):
        candidates: Iterable[Any] = [
            line.strip(" -•*\t") for line in raw.splitlines() if line.strip()
        ]
    elif isinstance(raw, (list, tuple)):
        candidates = raw
    else:
        candidates = []
    bullets: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        text = str(item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        bullets.append(text)
    return bullets


def _make_experience_id(job_title: str, employer: str, outlet: str, start: str) -> str:
    seed = f"{job_title.strip().lower()}|{employer.strip().lower()}|{outlet.strip().lower()}|{start}"
    return str(uuid.uuid5(_EXPERIENCE_ID_NAMESPACE, seed))


def build_experience_items(work_history: Optional[Iterable[Any]]) -> list[ExperienceItem]:
    """Build verified experience items, merging split/rehire tenures."""
    items: list[ExperienceItem] = []
    index_by_key: dict[tuple[str, str, str], ExperienceItem] = {}
    bullets_by_key: dict[tuple[str, str, str], set[str]] = {}

    for entry in work_history or []:
        if not isinstance(entry, dict):
            continue
        job_title = str(
            entry.get("job_title") or entry.get("title") or entry.get("role") or ""
        ).strip()
        employer = str(
            entry.get("employer") or entry.get("company") or entry.get("organization") or ""
        ).strip()
        outlet = str(
            entry.get("outlet_or_department") or entry.get("outlet") or entry.get("department") or ""
        ).strip()
        location = str(
            entry.get("location") or entry.get("city") or entry.get("current_location") or ""
        ).strip()
        if not job_title and not employer:
            continue

        start, end, needs_review, note = _parse_entry_dates(entry)
        bullets = _clean_bullets(entry.get("bullets") or entry.get("highlights") or [])
        key = (job_title.lower(), employer.lower(), outlet.lower())

        if key in index_by_key:
            existing = index_by_key[key]
            if start and end:
                extra = _range_label(start, end)
                primary = _range_label(existing.start_date, existing.end_date)
                if extra != primary and extra not in existing.additional_date_ranges:
                    existing.additional_date_ranges.append(extra)
            seen_bullets = bullets_by_key[key]
            for bullet in bullets:
                if bullet.lower() not in seen_bullets:
                    seen_bullets.add(bullet.lower())
                    existing.bullets.append(bullet)
            if needs_review:
                existing.needs_review = True
                merged_note = f"{job_title}: {note}" if note else ""
                if merged_note and merged_note not in (existing.review_note or ""):
                    existing.review_note = "; ".join(
                        part for part in (existing.review_note, merged_note) if part
                    )
            continue

        review_note = f"{job_title}: {note}" if note else None
        item = ExperienceItem(
            id=_make_experience_id(job_title, employer, outlet, start),
            job_title=job_title or "Role",
            employer=employer or "Confidential",
            outlet_or_department=outlet or None,
            location=location or None,
            start_date=start,
            end_date=end,
            additional_date_ranges=[],
            bullets=bullets,
            needs_review=needs_review,
            review_note=review_note,
        )
        index_by_key[key] = item
        bullets_by_key[key] = {bullet.lower() for bullet in bullets}
        items.append(item)

    return items


def _format_education(raw: Any) -> list[str]:
    out: list[str] = []
    if isinstance(raw, (str, dict)):
        raw = [raw]
    for entry in raw or []:
        if isinstance(entry, str):
            line = entry.strip()
        elif isinstance(entry, dict):
            degree = str(
                entry.get("degree") or entry.get("qualification") or entry.get("field") or ""
            ).strip()
            institution = str(
                entry.get("institution") or entry.get("school") or entry.get("university") or ""
            ).strip()
            year = str(
                entry.get("year") or entry.get("graduation_year") or entry.get("end_date") or ""
            ).strip()
            base = ", ".join(part for part in (degree, institution) if part)
            line = f"{base} ({year})" if base and year else (base or year)
        else:
            line = ""
        if line and line not in out:
            out.append(line)
    return out


def resolve_photo_binding(
    profile: Any = None,
    uploaded_photo: Optional[str] = None,
    requested_mode: Optional[PhotoMode] = None,
) -> tuple[PhotoMode, Optional[str], list[str]]:
    """Resolve the verified photo mode/url without ever using stock or AI fallbacks."""
    warnings: list[str] = []
    mode_hint = (requested_mode or "").strip().lower()

    stored = str(getattr(profile, "photo_data", None) or "").strip() if profile is not None else ""
    uploaded = str(uploaded_photo or "").strip()

    if mode_hint == "none":
        return "none", None, warnings

    if uploaded:
        candidate, source = uploaded, "uploaded"
    elif stored:
        candidate, source = stored, "original"
    else:
        return "none", None, warnings

    if _STOCK_OR_AI_PHOTO_RE.search(candidate):
        warnings.append(
            "Photo rejected: stock or AI-generated images are never used as a candidate headshot."
        )
        return "none", None, warnings

    if _DATA_IMAGE_RE.match(candidate):
        return ("uploaded" if source == "uploaded" else "original"), candidate, warnings

    if _HTTP_URL_RE.match(candidate):
        if source == "original":
            return "original", candidate, warnings
        warnings.append(
            "Photo rejected: external photo URL is not bound to the current candidate session."
        )
        return "none", None, warnings

    warnings.append("Photo rejected: unrecognized photo format.")
    return "none", None, warnings


def build_candidate_profile_from_structured_cv(
    parsed: dict[str, Any],
    *,
    profile: Any = None,
    user: Any = None,
    uploaded_photo: Optional[str] = None,
    requested_photo_mode: Optional[PhotoMode] = None,
    session_id: Optional[str] = None,
) -> ParseCVResponse:
    """Verify parsed CV data into the SSOT ``CandidateProfile`` response."""
    data = normalize_structured_cv(parsed or {})
    warnings: list[str] = []

    first_name = str(data.get("first_name") or getattr(profile, "first_name", "") or "").strip()
    last_name = str(data.get("last_name") or getattr(profile, "last_name", "") or "").strip()
    full_name = " ".join(part for part in (first_name, last_name) if part).strip()

    raw_email = str(data.get("email") or getattr(user, "email", "") or "").strip()
    email = "" if is_internal_platform_email(raw_email) else raw_email
    phone = str(data.get("phone") or getattr(profile, "phone", "") or "").strip()
    location = str(
        data.get("current_location") or getattr(profile, "current_location", "") or ""
    ).strip()
    summary = str(data.get("summary") or "").strip()

    work_history = data.get("work_history")
    if not work_history and profile is not None:
        work_history = getattr(profile, "work_history", None) or getattr(profile, "experience", None)
    experience = build_experience_items(work_history)

    headline_role = str(data.get("target_job_title") or "").strip()
    if not headline_role:
        profile_title = str(getattr(profile, "target_job_title", "") or "").strip()
        headline_role = profile_title or (experience[0].job_title if experience else "")

    skills_raw = data.get("skills") or getattr(profile, "skills", None) or []
    skills = list(dict.fromkeys(str(s).strip() for s in skills_raw if str(s or "").strip()))

    education_raw = data.get("education_items")
    if not education_raw and profile is not None:
        education_raw = getattr(profile, "education_history", None) or getattr(
            profile, "education", None
        )
    education = _format_education(education_raw)

    languages_raw = data.get("languages") or getattr(profile, "languages", None) or []
    languages = list(
        dict.fromkeys(str(item).strip() for item in languages_raw if str(item or "").strip())
    )

    photo_mode, photo_url, photo_warnings = resolve_photo_binding(
        profile=profile,
        uploaded_photo=uploaded_photo,
        requested_mode=requested_photo_mode,
    )
    warnings.extend(photo_warnings)

    for item in experience:
        if item.needs_review:
            warnings.append(
                f"Review needed for '{item.job_title}' at {item.employer}: "
                f"{item.review_note or 'incomplete date information'}."
            )

    candidate = CandidateProfile(
        full_name=full_name or "Candidate",
        headline_role=headline_role,
        email=email,
        phone=phone,
        location=location,
        summary=summary,
        skills=skills,
        experience=experience,
        education=education,
        languages=languages,
        photo_mode=photo_mode,
        photo_url=photo_url,
    )
    return ParseCVResponse(
        session_id=session_id or str(uuid.uuid4()),
        profile=candidate,
        warnings=warnings,
    )


_SINGLE_TENURE_DATE_RE = re.compile(
    r"\b(?:from|since|until|in)\s+"
    r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+"
    r"(?:19|20)\d{2})\b",
    re.IGNORECASE,
)


def _experience_range_strings(experience: Iterable[ExperienceItem]) -> set[str]:
    ranges: set[str] = set()
    for item in experience:
        if item.start_date and item.end_date:
            ranges.add(_range_label(item.start_date, item.end_date))
        for extra in item.additional_date_ranges:
            normalized = normalize_duration_range(extra)
            if normalized:
                ranges.add(normalized)
    return ranges


def _experience_month_bounds(
    experience: Iterable[ExperienceItem],
) -> list[tuple[tuple[int, int], Optional[tuple[int, int]]]]:
    bounds: list[tuple[tuple[int, int], Optional[tuple[int, int]]]] = []
    for label in _experience_range_strings(experience):
        if "–" not in label:
            continue
        left, right = (part.strip() for part in label.split("–", 1))
        start_idx = _month_index(left)
        if not start_idx:
            continue
        if right == "Present":
            bounds.append((start_idx, None))
        else:
            end_idx = _month_index(right)
            if end_idx:
                bounds.append((start_idx, end_idx))
    return bounds


def _date_in_experience_bounds(
    token: str, bounds: list[tuple[tuple[int, int], Optional[tuple[int, int]]]]
) -> bool:
    idx = _month_index(token)
    if not idx:
        return False
    for start_idx, end_idx in bounds:
        if idx < start_idx:
            continue
        if end_idx is None or idx <= end_idx:
            return True
    return False


def detect_cv_cover_letter_conflicts(
    experience: Iterable[ExperienceItem], cover_letter_text: Optional[str]
) -> list[str]:
    """Return warnings for cover-letter date ranges absent from the verified CV."""
    text = str(cover_letter_text or "")
    if not text.strip():
        return []

    exp_list = list(experience)
    allowed = _experience_range_strings(exp_list)
    allowed_normalized = {normalize_duration_range(label) for label in allowed} | allowed

    warnings: list[str] = []
    range_spans: list[tuple[int, int]] = []
    for match in _DATE_RANGE_SCAN_RE.finditer(text):
        range_spans.append(match.span())
        normalized = normalize_duration_range(match.group(0))
        if not normalized:
            continue
        if normalized not in allowed_normalized:
            warnings.append(
                f"Cover letter references '{normalized}' which does not match any verified CV tenure."
            )

    bounds = _experience_month_bounds(exp_list)
    for match in _SINGLE_TENURE_DATE_RE.finditer(text):
        start_pos, end_pos = match.span(1)
        if any(r_start <= start_pos and end_pos <= r_end for r_start, r_end in range_spans):
            continue
        token = normalize_date_token(match.group(1))
        if not token or not _MONTH_YEAR_RE.match(token):
            continue
        if not _date_in_experience_bounds(token, bounds):
            warnings.append(
                f"Cover letter references '{token}' which does not match any verified CV tenure."
            )

    return list(dict.fromkeys(warnings))


def mark_conflict_review_flags(
    profile: CandidateProfile, cover_letter_text: Optional[str]
) -> list[str]:
    """Flag experience items whose employer is mentioned alongside a conflicting date."""
    conflicts = detect_cv_cover_letter_conflicts(profile.experience, cover_letter_text)
    if not conflicts:
        return []

    lowered_text = str(cover_letter_text or "").lower()
    note = "Cover letter date range conflicts with this role's verified dates."
    for item in profile.experience:
        employer = (item.employer or "").strip().lower()
        if not employer or employer not in lowered_text:
            continue
        item.needs_review = True
        if note not in (item.review_note or ""):
            item.review_note = "; ".join(part for part in (item.review_note, note) if part)
    return conflicts


def resolve_effective_photo_data(
    photo_mode: Optional[str],
    photo_data: Optional[str],
) -> Optional[str]:
    """Strictly enforce photo_mode and reject stock/AI or unbound photo URLs."""
    mode_hint = (photo_mode or "").strip().lower()
    if mode_hint == "none":
        return None
    raw = str(photo_data or "").strip()
    if not raw:
        return None
    if _STOCK_OR_AI_PHOTO_RE.search(raw):
        return None
    if _DATA_IMAGE_RE.match(raw):
        return raw
    if _HTTP_URL_RE.match(raw) and mode_hint == "original":
        return raw
    return None


def candidate_profile_to_work_history(profile: CandidateProfile) -> list[dict[str, Any]]:
    """Convert verified CandidateProfile experience items into canonical work_history dicts."""
    items: list[dict[str, Any]] = []
    for exp in profile.experience:
        primary = _range_label(exp.start_date, exp.end_date) if exp.start_date and exp.end_date else (exp.start_date or exp.end_date or "")
        all_ranges = [r for r in [primary, *(exp.additional_date_ranges or [])] if r]
        company_name = exp.employer
        if exp.outlet_or_department and exp.outlet_or_department.lower() not in (company_name or "").lower():
            company_label = f"{company_name} ({exp.outlet_or_department})" if company_name else exp.outlet_or_department
        else:
            company_label = company_name
        items.append(
            {
                "id": exp.id,
                "job_title": exp.job_title,
                "company": company_label,
                "employer": exp.employer,
                "outlet": exp.outlet_or_department,
                "city": exp.location,
                "start_date": exp.start_date,
                "end_date": exp.end_date,
                "additional_date_ranges": list(exp.additional_date_ranges or []),
                "duration": " ; ".join(all_ranges),
                "is_current": str(exp.end_date or "").strip().lower() == "present",
                "highlights": list(exp.bullets or []),
                "needs_review": bool(exp.needs_review),
                "review_note": exp.review_note,
            }
        )
    return items


def build_candidate_profile_from_profile(
    profile: Any,
    user: Any = None,
) -> CandidateProfile:
    """Resolve the verified CandidateProfile (SSOT) from a DB Profile or Proxy SimpleNamespace."""
    raw_intake = getattr(profile, "raw_intake_answers", None) if profile is not None else None
    stored_vp = getattr(profile, "verified_profile", None) if profile is not None else None
    if not isinstance(stored_vp, dict) and isinstance(raw_intake, dict):
        stored_vp = raw_intake.get("verified_profile")

    stored_mode = getattr(profile, "photo_mode", None) if profile is not None else None
    if not stored_mode and isinstance(raw_intake, dict):
        stored_mode = raw_intake.get("photo_mode")

    if isinstance(stored_vp, dict) and (stored_vp.get("full_name") or stored_vp.get("experience")):
        try:
            vp = CandidateProfile.model_validate(stored_vp)
            effective_mode = stored_mode or vp.photo_mode
            mode, url, _ = resolve_photo_binding(
                profile=profile,
                uploaded_photo=vp.photo_url if vp.photo_mode == "uploaded" else None,
                requested_mode=effective_mode if effective_mode in ("original", "uploaded", "none") else None,
            )
            vp.photo_mode = mode
            vp.photo_url = url
            # Ensure experience items always run through date normalization
            normalized_items: list[ExperienceItem] = []
            for item in vp.experience:
                start, start_rev, start_note = normalize_month_year(item.start_date)
                end = "Present" if str(item.end_date or "").strip().lower() == "present" else normalize_month_year(item.end_date)[0]
                end_rev = False if end == "Present" else normalize_month_year(item.end_date)[1]
                normalized_items.append(
                    item.model_copy(
                        update={
                            "start_date": start or item.start_date,
                            "end_date": end or item.end_date,
                            "needs_review": bool(item.needs_review or start_rev or end_rev),
                            "review_note": item.review_note or (start_note if start_rev else None),
                        }
                    )
                )
            vp.experience = normalized_items
            return vp
        except Exception:
            pass

    parsed_seed = {
        "first_name": getattr(profile, "first_name", "") or "",
        "last_name": getattr(profile, "last_name", "") or "",
        "email": getattr(getattr(profile, "user", None), "email", None) or getattr(user, "email", None) or "",
        "phone": getattr(profile, "phone", "") or "",
        "current_location": getattr(profile, "current_location", "") or "",
        "target_job_title": getattr(profile, "target_job_title", "") or "",
        "summary": getattr(profile, "summary", None) or (raw_intake.get("summary") if isinstance(raw_intake, dict) else None) or getattr(profile, "headline", "") or "",
        "skills": list(getattr(profile, "skills", None) or []),
        "work_history": list(getattr(profile, "work_history", None) or getattr(profile, "experience", None) or []),
        "education_items": list(getattr(profile, "education_history", None) or getattr(profile, "education", None) or []),
        "languages": list(getattr(profile, "languages", None) or (raw_intake.get("languages") if isinstance(raw_intake, dict) else []) or []),
        "target_country": getattr(profile, "target_country", None) or "AE",
    }
    requested_mode = stored_mode if stored_mode in ("original", "uploaded", "none") else None
    return build_candidate_profile_from_structured_cv(
        parsed_seed,
        profile=profile,
        user=user,
        requested_photo_mode=requested_mode,
    ).profile


def _match_experience_for_paragraph(
    paragraph: str, experience: list[ExperienceItem]
) -> Optional[ExperienceItem]:
    if not experience:
        return None
    low = paragraph.lower()
    for item in experience:
        emp = (item.employer or "").strip().lower()
        if emp and emp in low:
            return item
    for item in experience:
        outlet = (item.outlet_or_department or "").strip().lower()
        if outlet and outlet in low:
            return item
    for item in experience:
        title = (item.job_title or "").strip().lower()
        if title and title in low:
            return item
    if len(experience) == 1:
        return experience[0]
    return None


def _verified_primary_range(item: ExperienceItem) -> Optional[str]:
    if item.start_date and item.end_date:
        return _range_label(item.start_date, item.end_date)
    if item.additional_date_ranges:
        return item.additional_date_ranges[0]
    return None


def reconcile_cover_letter_dates(
    cover_letter_text: Optional[str],
    verified_profile: CandidateProfile,
) -> tuple[str, list[str], list[str]]:
    """
    Detect and automatically reconcile Cover Letter date conflicts against the
    verified CandidateProfile (SSOT).

    Returns ``(reconciled_text, detected_conflicts, remaining_conflicts)``.
    """
    text = str(cover_letter_text or "")
    detected = detect_cv_cover_letter_conflicts(verified_profile.experience, text)
    if not detected or not verified_profile.experience:
        return text, detected, detected

    allowed = _experience_range_strings(verified_profile.experience)
    allowed_normalized = {normalize_duration_range(label) for label in allowed} | allowed
    bounds = _experience_month_bounds(verified_profile.experience)

    paragraphs = text.split("\n\n")
    reconciled_paragraphs: list[str] = []

    for para in paragraphs:
        matched_item = _match_experience_for_paragraph(para, verified_profile.experience)
        updated = para

        if matched_item is not None:
            verified_range = _verified_primary_range(matched_item)

            def _replace_range(m: re.Match[str]) -> str:
                raw_span = m.group(0)
                norm = normalize_duration_range(raw_span)
                if not norm or norm in allowed_normalized:
                    return raw_span
                if not verified_range:
                    return raw_span
                if re.search(r"\bto\b", raw_span, re.IGNORECASE) and "–" in verified_range:
                    left, right = (p.strip() for p in verified_range.split("–", 1))
                    return f"{left} to {right}"
                return verified_range

            updated = _DATE_RANGE_SCAN_RE.sub(_replace_range, updated)

            range_spans = [m.span() for m in _DATE_RANGE_SCAN_RE.finditer(updated)]

            def _replace_single(m: re.Match[str]) -> str:
                s_pos, e_pos = m.span(1)
                if any(rs <= s_pos and e_pos <= re_ for rs, re_ in range_spans):
                    return m.group(0)
                token = normalize_date_token(m.group(1))
                if not token or not _MONTH_YEAR_RE.match(token) or _date_in_experience_bounds(token, bounds):
                    return m.group(0)
                full_phrase = m.group(0)
                is_until = bool(re.match(r"^\s*until\b", full_phrase, re.IGNORECASE))
                replacement_tok = (
                    matched_item.end_date if (is_until and matched_item.end_date) else matched_item.start_date
                )
                if not replacement_tok:
                    return full_phrase
                rel_start = m.start(1) - m.start(0)
                rel_end = m.end(1) - m.start(0)
                return full_phrase[:rel_start] + replacement_tok + full_phrase[rel_end:]

            updated = _SINGLE_TENURE_DATE_RE.sub(_replace_single, updated)

        reconciled_paragraphs.append(updated)

    reconciled_text = "\n\n".join(reconciled_paragraphs)
    remaining = detect_cv_cover_letter_conflicts(verified_profile.experience, reconciled_text)
    return reconciled_text, detected, remaining
