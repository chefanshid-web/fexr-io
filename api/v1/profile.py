"""
api/v1/profile.py
-----------------
Lifelong Career Profile endpoints:
  - GET  /profile/me           -> Current user's full lifelong profile
  - PATCH /profile/me          -> Update profile fields (photo, headline, visa, availability, work_history, etc.)
  - POST /profile/merge-cv     -> Merge newly parsed CV data into existing profile
  - GET  /profile/public/{slug} -> White-label Executive Candidate Card (public)
  - POST /profile/public       -> Toggle public card visibility
"""

import inspect
import logging
import re
import unicodedata
import uuid as uuid_lib
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from api.deps import get_current_user
from bots.questionnaire_bot import QuestionnaireBot
from database import get_db
from models import Profile, User
from schemas import (
    CandidateProfile,
    DefaultCVDocumentResponse,
    DefaultCVEducationItem,
    DefaultCVExperienceItem,
    MergeCVResponse,
    ProfileResponse,
    ProfileUpdate,
    PublicProfileCardResponse,
)
from services.candidate_verification import (
    candidate_profile_to_work_history,
    resolve_effective_photo_data,
    resolve_photo_binding,
)
from services.pdf_service import generate_asset_pdf
from services.rate_limiter import enforce_rate_limit, read_upload_with_limit
from services.activity_service import record_activity_event
from services.cv_normalizer import (
    clean_bullets,
    format_white_label_filename,
    is_internal_platform_email,
    is_placeholder_text,
    normalize_resume_text,
    normalize_structured_cv,
    resolve_candidate_location,
    strip_placeholders,
    strip_white_label_artifacts,
)
from services.email_service import send_pdf_attachment_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["Lifelong Career Profile"])

CV_DOWNLOAD_PRICE_AED = 10.0
CV_DOWNLOAD_TIER = "tier_cv_download_10"

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


_NON_WORK_HEADINGS = {
    "summary",
    "professional summary",
    "career summary",
    "executive summary",
    "profile",
    "about",
    "about me",
    "core skills",
    "key skills",
    "skills",
    "technical skills",
    "personal details",
    "contact details",
    "languages",
    "language",
    "references",
    "reference",
    "education",
    "academic background",
    "certifications",
    "additional details",
}

_MONTH_NAME_TO_NUM = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}


def _clean_person_name(name: str, fallback: str = "Candidate") -> str:
    cleaned = normalize_resume_text(strip_white_label_artifacts(str(name or ""))).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
    return cleaned or fallback


def _safe_ascii_filename_part(value: str, fallback: str = "Candidate") -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_only)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_-")
    return cleaned or fallback


def _call_with_supported_kwargs(func, **kwargs):
    sig_params = inspect.signature(func).parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
    if accepts_var_kw:
        return func(**kwargs)
    supported = {k: v for k, v in kwargs.items() if k in sig_params}
    return func(**supported)


def _clean_str_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in items:
        val = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(raw or "")))).strip()
        val = re.sub(r"^[\s\-*•]+", "", val).strip()
        if not val or is_placeholder_text(val):
            continue
        k = val.lower()
        if k not in seen:
            seen.add(k)
            out.append(val)
    return out


def _get_profile_vault_extras(profile: Profile) -> dict[str, Any]:
    raw = profile.raw_intake_answers if isinstance(profile.raw_intake_answers, dict) else {}
    summary = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(raw.get("summary") or "")))
    ).strip()
    if is_placeholder_text(summary):
        summary = ""
    city, country, resolved_loc = resolve_candidate_location(
        raw_location=str(profile.current_location or ""),
        city=str(raw.get("city") or ""),
        country=str(raw.get("country") or ""),
        target_country=str(profile.target_country or "AE"),
    )
    return {
        "summary": summary,
        "city": city,
        "country": country,
        "current_location": resolved_loc,
        "languages": _clean_str_list(raw.get("languages") or []),
        "certifications": _clean_str_list(raw.get("certifications") or []),
        "references": _clean_str_list(raw.get("references") or []),
    }


def _parse_duration_dates(
    start_raw: Any,
    end_raw: Any,
    duration_raw: Any,
    is_current_raw: Any,
) -> tuple[str, Optional[str], Optional[str], bool]:
    start_val = normalize_resume_text(str(start_raw or "")).strip()
    end_val = normalize_resume_text(str(end_raw or "")).strip() or None
    duration_val = normalize_resume_text(str(duration_raw or "")).strip() or None
    is_current = bool(is_current_raw)

    if not is_current and (
        (end_val and any(tok in end_val.lower() for tok in ("present", "current", "now")))
        or (duration_val and any(tok in duration_val.lower() for tok in ("present", "current", "now")))
    ):
        is_current = True
    if is_current:
        end_val = None

    if not start_val and duration_val:
        token_matches = re.findall(
            r"(?:(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+)?((?:19|20)\d{2})",
            duration_val,
            flags=re.IGNORECASE,
        )
        if token_matches:
            m1, y1 = token_matches[0]
            start_val = f"{y1}-{_MONTH_NAME_TO_NUM[m1.lower()]}" if m1 and m1.lower() in _MONTH_NAME_TO_NUM else y1
            if len(token_matches) >= 2 and not is_current and not end_val:
                m2, y2 = token_matches[1]
                end_val = f"{y2}-{_MONTH_NAME_TO_NUM[m2.lower()]}" if m2 and m2.lower() in _MONTH_NAME_TO_NUM else y2

    return start_val, end_val, duration_val, is_current


def _format_cv_date(value: object) -> str:
    """Renders '2021-03' / '2021-03-01' as 'Mar 2021'; passes other text through."""
    raw = normalize_resume_text(str(value or "")).strip()
    if not raw:
        return ""
    match = re.match(r"^(\d{4})-(\d{2})", raw)
    if not match:
        return raw
    month_index = int(match.group(2)) - 1
    month_label = _MONTHS[month_index] if 0 <= month_index < 12 else match.group(2)
    return f"{month_label} {match.group(1)}"


def _format_cv_period(role: dict) -> str:
    start_raw = normalize_resume_text(str(role.get("start_date") or "")).strip()
    duration_raw = normalize_resume_text(str(role.get("duration") or "")).strip()
    end_raw = "" if role.get("is_current") else normalize_resume_text(str(role.get("end_date") or "")).strip()

    if duration_raw and (not start_raw or (not re.match(r"^\d{4}-\d{2}", start_raw) and not end_raw)):
        if end_raw and end_raw.lower() not in duration_raw.lower():
            return f"{duration_raw} – {end_raw}"
        return duration_raw

    if start_raw and not re.match(r"^\d{4}-\d{2}", start_raw):
        if end_raw and end_raw.lower() not in start_raw.lower():
            return f"{start_raw} – {end_raw}"
        if role.get("is_current") and "present" not in start_raw.lower():
            return f"{start_raw} – Present"
        return start_raw

    start = _format_cv_date(start_raw)
    end = "Present" if role.get("is_current") else _format_cv_date(end_raw)
    if start and end:
        return f"{start} – {end}"
    return start or end or duration_raw or ""


def _split_raw_bullets(raw_details: Any) -> list[str]:
    if isinstance(raw_details, list):
        return [str(x) for x in raw_details if str(x or "").strip()]
    text = str(raw_details or "").strip()
    if not text:
        return []
    parts: list[str] = []
    for line in text.splitlines():
        for sp in re.split(r"\s*[•▪◦]\s*", line):
            sp = sp.strip()
            if sp:
                parts.append(sp)
    return parts


def _normalise_work_for_cv(entries: list[dict], summary_text: str = "") -> list[dict]:
    """Accepts both the editor's work_history shape and raw intake experience without dropping single-line roles."""
    normalised: list[dict] = []
    for entry in entries or []:
        if isinstance(entry, str):
            raw_text = entry.strip()
            if raw_text:
                parsed_roles = QuestionnaireBot._parse_work_history_lines(
                    raw_text.splitlines(),
                    summary_text=summary_text,
                )
                for pr in parsed_roles:
                    normalised.append(pr)
            continue

        if not isinstance(entry, dict):
            continue

        raw_title = str(entry.get("job_title") or entry.get("title") or entry.get("role") or "").strip()
        raw_company = str(entry.get("company") or entry.get("employer") or "").strip()
        title = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_title))).strip()
        company = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_company))).strip()

        if title.lower() in _NON_WORK_HEADINGS:
            continue
        if is_placeholder_text(title):
            title = ""
        if is_placeholder_text(company):
            company = ""

        raw_highlights = entry.get("highlights")
        raw_details = str(entry.get("details") or entry.get("description") or "").strip()

        # Raw intake blob without title/company: parse lines so job titles remain paired with bullets
        if not title and not company and raw_details and not isinstance(raw_highlights, list):
            parsed_roles = QuestionnaireBot._parse_work_history_lines(
                raw_details.splitlines(),
                summary_text=summary_text,
            )
            if parsed_roles:
                for pr in parsed_roles:
                    start_val, end_val, dur_val, is_curr = _parse_duration_dates(
                        pr.get("start_date"),
                        pr.get("end_date"),
                        pr.get("duration"),
                        pr.get("is_current"),
                    )
                    pr_city = normalize_resume_text(strip_white_label_artifacts(str(pr.get("city") or ""))).strip()
                    if pr_city.lower().endswith(", gcc"):
                        _, _, pr_city = resolve_candidate_location(raw_location=pr_city)
                    normalised.append(
                        {
                            "id": pr.get("id") or str(uuid_lib.uuid4()),
                            "job_title": pr.get("job_title") or "",
                            "company": pr.get("company") or "",
                            "city": pr_city or None,
                            "start_date": start_val,
                            "end_date": end_val,
                            "duration": dur_val,
                            "is_current": is_curr,
                            "highlights": clean_bullets(pr.get("highlights") or [], summary_text=summary_text),
                        }
                    )
                continue

        bullet_inputs = (
            [str(x) for x in raw_highlights]
            if isinstance(raw_highlights, list) and raw_highlights
            else _split_raw_bullets(raw_details)
        )
        highlights = clean_bullets(bullet_inputs, summary_text=summary_text)
        if not title and not company and not highlights:
            continue

        entry_city = normalize_resume_text(
            strip_white_label_artifacts(str(entry.get("city") or entry.get("location") or ""))
        ).strip()
        if entry_city.lower().endswith(", gcc"):
            _, _, entry_city = resolve_candidate_location(raw_location=entry_city)
        if is_placeholder_text(entry_city):
            entry_city = ""

        start_val, end_val, dur_val, is_curr = _parse_duration_dates(
            entry.get("start_date"),
            entry.get("end_date"),
            entry.get("duration"),
            entry.get("is_current"),
        )
        row = {
            "job_title": title,
            "company": company,
            "city": entry_city or None,
            "start_date": start_val,
            "end_date": end_val,
            "duration": dur_val,
            "is_current": is_curr,
            "highlights": highlights,
        }
        if entry.get("id"):
            row["id"] = str(entry["id"])
        normalised.append(row)
    return normalised


def _normalise_education_for_cv(entries: list[dict]) -> list[dict]:
    """Accepts both the editor's education_history shape and raw intake education without fake placeholders."""
    normalised: list[dict] = []
    for entry in entries or []:
        if isinstance(entry, str):
            for parsed in QuestionnaireBot._parse_education_lines(entry.splitlines()):
                normalised.append(parsed)
            continue
        if not isinstance(entry, dict):
            continue

        degree = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(entry.get("degree") or entry.get("qualification") or "")))
        ).strip()
        institution = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(entry.get("institution") or entry.get("school") or "")))
        ).strip()
        field_of_study = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(entry.get("field_of_study") or "")))
        ).strip()
        year = normalize_resume_text(str(entry.get("year") or entry.get("graduation_year") or "")).strip()

        if not degree and not institution and not field_of_study:
            raw_details = str(entry.get("details") or "").strip()
            if raw_details:
                for parsed in QuestionnaireBot._parse_education_lines(raw_details.splitlines()):
                    normalised.append(parsed)
            continue

        if is_placeholder_text(degree):
            degree = ""
        if is_placeholder_text(institution):
            institution = ""
        if is_placeholder_text(field_of_study):
            field_of_study = ""
        if is_placeholder_text(year):
            year = ""
        if not degree and not institution and not field_of_study:
            continue

        row = {
            "degree": degree,
            "institution": institution,
            "year": year or None,
            "field_of_study": field_of_study or None,
        }
        if entry.get("id"):
            row["id"] = str(entry["id"])
        normalised.append(row)
    return normalised


def _cv_summary(profile: Profile, full_name: str) -> str:
    extras = _get_profile_vault_extras(profile)
    if extras["summary"]:
        return extras["summary"]

    role = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(profile.headline or profile.target_job_title or "")))
    ).strip()
    if is_placeholder_text(role):
        role = ""
    target = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(profile.target_job_title or "")))
    ).strip()
    if is_placeholder_text(target):
        target = ""

    location = extras["current_location"]
    country = (profile.target_country or "").strip()

    if not role:
        return ""

    sentence = f"{full_name} is a {role}"
    if location:
        sentence += f" based in {location}"
    sentence += "."
    if target and target.lower() != role.lower():
        sentence += f" Targeting {target} roles"
        sentence += " across the GCC." if country else "."
    elif country:
        sentence += " Open to roles across the GCC."
    return sentence


def _build_default_cv(profile: Profile, current_user: User) -> DefaultCVDocumentResponse:
    """Composes the free, read-only CV shown on the profile page."""
    raw_name = " ".join(part for part in (profile.first_name, profile.last_name) if part).strip()
    email_fallback = _clean_person_name((current_user.email or "").split("@")[0], fallback="Candidate")
    full_name = _clean_person_name(raw_name, fallback=email_fallback)

    extras = _get_profile_vault_extras(profile)
    summary_text = _cv_summary(profile, full_name)
    raw_answers = profile.raw_intake_answers if isinstance(profile.raw_intake_answers, dict) else {}

    work = _normalise_work_for_cv(profile.work_history or [], summary_text=summary_text)
    if not work:
        work = _normalise_work_for_cv(profile.experience or [], summary_text=summary_text)
    if not work and raw_answers.get("experience_json"):
        work = _extract_structured_work_history(
            profile.experience or [],
            raw_answers.get("experience_json", []),
            summary_text=summary_text,
        )

    education = _normalise_education_for_cv(profile.education_history or [])
    if not education:
        education = _normalise_education_for_cv(profile.education or [])
    if not education and raw_answers.get("education_json"):
        education = _extract_structured_education(
            profile.education or [],
            raw_answers.get("education_json", []),
        )

    experience_items = [
        DefaultCVExperienceItem(
            job_title=str(role.get("job_title") or role.get("title") or "").strip(),
            company=str(role.get("company") or "").strip(),
            city=str(role.get("city") or "").strip() or None,
            period=_format_cv_period(role),
            highlights=clean_bullets(
                [str(item).strip() for item in (role.get("highlights") or []) if str(item).strip()],
                summary_text=summary_text,
            ),
        )
        for role in work
        if isinstance(role, dict)
        and (
            str(role.get("job_title") or role.get("title") or "").strip()
            or str(role.get("company") or "").strip()
            or any(str(h).strip() for h in (role.get("highlights") or []))
        )
    ]

    education_items = []
    for entry in education:
        if not isinstance(entry, dict):
            continue
        degree = str(entry.get("degree") or "").strip()
        institution = str(entry.get("institution") or "").strip()
        field_of_study = str(entry.get("field_of_study") or "").strip()
        year = str(entry.get("year") or "").strip()
        if not degree and not institution and not field_of_study:
            continue
        detail = " · ".join(part for part in (field_of_study, year) if part)
        education_items.append(
            DefaultCVEducationItem(
                degree=degree or field_of_study,
                institution=institution,
                detail=detail or None,
            )
        )

    clean_skills = _clean_str_list(profile.skills or [])
    raw_phone = str(profile.phone or "").strip()
    if raw_phone == "+971 50 123 4567":
        raw_phone = ""

    return DefaultCVDocumentResponse(
        full_name=full_name,
        headline=normalize_resume_text(strip_white_label_artifacts(profile.headline or "")).strip() or None,
        email=current_user.email,
        phone=raw_phone or None,
        location=extras["current_location"] or None,
        linkedin_url=profile.linkedin_url,
        portfolio_url=profile.portfolio_url,
        nationality=profile.nationality,
        target_job_title=normalize_resume_text(strip_white_label_artifacts(profile.target_job_title or "")).strip() or None,
        target_industry=profile.target_industry,
        visa_status=profile.visa_status,
        availability=profile.availability,
        summary=summary_text,
        skills=clean_skills,
        experience=experience_items,
        education=education_items,
        photo_mode=profile.photo_mode if profile.photo_mode in ("original", "uploaded", "none") else "none",
        photo_data=resolve_effective_photo_data(profile.photo_mode, profile.photo_data),
        completion_percentage=profile.completion_percentage or 0,
        has_content=bool(experience_items or education_items or clean_skills or summary_text),
        cv_download_unlocked=bool(profile.cv_download_unlocked),
        download_price_aed=CV_DOWNLOAD_PRICE_AED,
    )


def _build_default_cv_data(profile: Profile, current_user: User, cv: DefaultCVDocumentResponse) -> dict[str, Any]:
    extras = _get_profile_vault_extras(profile)
    name_parts = cv.full_name.split(None, 1)
    first_name = (profile.first_name or (name_parts[0] if name_parts else "Candidate")).strip()
    last_name = (profile.last_name or (name_parts[1] if len(name_parts) > 1 else "")).strip()

    raw_answers = profile.raw_intake_answers if isinstance(profile.raw_intake_answers, dict) else {}
    work_items = _normalise_work_for_cv(profile.work_history or [], summary_text=cv.summary)
    if not work_items:
        work_items = _normalise_work_for_cv(profile.experience or [], summary_text=cv.summary)
    if not work_items and raw_answers.get("experience_json"):
        work_items = _extract_structured_work_history(
            profile.experience or [],
            raw_answers.get("experience_json", []),
            summary_text=cv.summary,
        )

    edu_items = _normalise_education_for_cv(profile.education_history or [])
    if not edu_items:
        edu_items = _normalise_education_for_cv(profile.education or [])
    if not edu_items and raw_answers.get("education_json"):
        edu_items = _extract_structured_education(
            profile.education or [],
            raw_answers.get("education_json", []),
        )

    return normalize_structured_cv(
        {
            "first_name": first_name,
            "last_name": last_name,
            "email": cv.email,
            "phone": cv.phone,
            "city": extras["city"] or None,
            "country": extras["country"] or None,
            "current_location": cv.location,
            "linkedin_url": cv.linkedin_url,
            "portfolio_url": cv.portfolio_url,
            "nationality": cv.nationality,
            "visa_status": cv.visa_status,
            "target_country": profile.target_country or "AE",
            "target_job_title": cv.target_job_title,
            "summary": cv.summary or None,
            "skills": cv.skills,
            "languages": extras["languages"],
            "certifications": extras["certifications"],
            "references": extras["references"],
            "work_history": work_items,
            "education_items": edu_items,
        }
    )


def _default_cv_markdown(cv: DefaultCVDocumentResponse, extras: Optional[dict[str, Any]] = None) -> str:
    """Renders the same content as the PDF that gets downloaded."""
    safe_email = "" if is_internal_platform_email(cv.email) else (cv.email or "")
    contact = " | ".join(
        part
        for part in (cv.location, cv.phone, safe_email, cv.linkedin_url, cv.portfolio_url)
        if part
    )
    lines = [f"# {cv.full_name}"]
    if cv.headline:
        lines.append(f"**{cv.headline}**")
    if contact:
        lines.append(contact)

    if cv.summary:
        lines.extend(["", "## Professional Summary", cv.summary])

    if cv.skills:
        lines.extend(["", "## Core Skills", " · ".join(cv.skills)])

    if cv.experience:
        lines.extend(["", "## Professional Experience"])
        for role in cv.experience:
            header = " — ".join(part for part in (role.job_title, role.company) if part)
            if header:
                lines.extend(["", f"### {header}"])
            else:
                lines.append("")
            meta = " · ".join(part for part in (role.city, role.period) if part)
            if meta:
                lines.append(meta)
            for highlight in role.highlights:
                lines.append(f"- {highlight}")

    if cv.education:
        lines.extend(["", "## Education"])
        for entry in cv.education:
            edu_title = entry.degree or entry.institution
            if edu_title:
                lines.extend(["", f"### {edu_title}"])
            meta_parts = [part for part in (entry.institution if entry.degree else "", entry.detail) if part]
            meta = " · ".join(meta_parts)
            if meta:
                lines.append(meta)

    if extras and extras.get("languages"):
        lines.extend(["", "## Languages", " · ".join(extras["languages"])])

    if extras and extras.get("certifications"):
        lines.extend(["", "## Certifications", *[f"- {cert}" for cert in extras["certifications"]]])

    details = []
    if cv.nationality:
        details.append(f"Nationality: {cv.nationality}")
    if cv.visa_status:
        details.append(f"Visa status: {cv.visa_status.replace('_', ' ')}")
    if cv.availability:
        details.append(f"Availability: {cv.availability.replace('_', ' ')}")
    if details:
        lines.extend(["", "## Additional Details", *[f"- {item}" for item in details]])

    return "\n".join(lines).strip()



def _generate_public_slug() -> str:
    return f"fx-{uuid_lib.uuid4().hex[:10]}"


def _normalize_visa_status(raw: str) -> str:
    val = str(raw or "").strip().lower()
    if any(k in val for k in ("visit", "tourist", "inside_uae_visit", "on visit", "grace period")):
        return "inside_uae_visit"
    if any(k in val for k in ("outside", "needs_sponsorship", "need sponsorship", "relocat", "overseas", "offshore")):
        return "outside_gcc_needs_sponsorship"
    if any(k in val for k in ("transferable", "residence", "employment visa", "golden visa", "iqama", "noc", "sponsored")):
        return "transferable_residence"
    return str(raw).strip() if raw and str(raw).strip() else "transferable_residence"


def _extract_structured_work_history(
    experience: list[dict],
    experience_json: list[dict],
    summary_text: str = "",
) -> list[dict]:
    work_history: list[dict] = []
    for exp in experience_json or []:
        if not isinstance(exp, dict):
            continue
        raw_title = str(exp.get("job_title") or exp.get("title") or exp.get("role") or "").strip()
        raw_company = str(exp.get("company") or exp.get("employer") or "").strip()
        title = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_title))).strip()
        company = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_company))).strip()

        if title.lower() in _NON_WORK_HEADINGS:
            continue
        if is_placeholder_text(title):
            title = ""
        if is_placeholder_text(company):
            company = ""

        raw_highlights = exp.get("highlights")
        raw_details = str(exp.get("details") or exp.get("description") or "").strip()
        bullet_inputs = (
            [str(x) for x in raw_highlights]
            if isinstance(raw_highlights, list) and raw_highlights
            else _split_raw_bullets(raw_details)
        )
        highlights = clean_bullets(bullet_inputs, summary_text=summary_text)
        if not title and not company and not highlights:
            continue

        start_val, end_val, dur_val, is_current = _parse_duration_dates(
            exp.get("start_date"),
            exp.get("end_date"),
            exp.get("duration"),
            exp.get("is_current"),
        )
        city_val = normalize_resume_text(
            strip_white_label_artifacts(str(exp.get("location") or exp.get("city") or ""))
        ).strip()
        if city_val.lower().endswith(", gcc"):
            _, _, city_val = resolve_candidate_location(raw_location=city_val)
        if is_placeholder_text(city_val):
            city_val = ""

        work_history.append({
            "id": str(exp.get("id") or uuid_lib.uuid4()),
            "job_title": title,
            "company": company,
            "city": city_val or None,
            "start_date": start_val,
            "end_date": end_val,
            "duration": dur_val,
            "is_current": is_current,
            "highlights": highlights,
        })

    if not work_history and experience:
        for norm_role in _normalise_work_for_cv(experience, summary_text=summary_text):
            role_copy = dict(norm_role)
            if not role_copy.get("id"):
                role_copy["id"] = str(uuid_lib.uuid4())
            work_history.append(role_copy)

    return work_history


def _extract_structured_education(education: list[dict], education_json: list[dict]) -> list[dict]:
    education_history: list[dict] = []
    for edu in education_json or []:
        if not isinstance(edu, dict):
            continue
        degree = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(edu.get("degree") or edu.get("qualification") or "")))
        ).strip()
        institution = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(edu.get("institution") or edu.get("school") or "")))
        ).strip()
        field_of_study = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(edu.get("field_of_study") or "")))
        ).strip()
        year = normalize_resume_text(str(edu.get("year") or edu.get("graduation_year") or "")).strip()

        if is_placeholder_text(degree):
            degree = ""
        if is_placeholder_text(institution):
            institution = ""
        if is_placeholder_text(field_of_study):
            field_of_study = ""
        if is_placeholder_text(year):
            year = ""

        if not degree and not institution and not field_of_study:
            continue

        education_history.append({
            "id": str(edu.get("id") or uuid_lib.uuid4()),
            "degree": degree,
            "institution": institution,
            "year": year,
            "field_of_study": field_of_study or None,
        })

    if not education_history and education:
        for norm_edu in _normalise_education_for_cv(education):
            edu_copy = dict(norm_edu)
            if not edu_copy.get("id"):
                edu_copy["id"] = str(uuid_lib.uuid4())
            education_history.append(edu_copy)

    return education_history

@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    
    mutated = False
    raw_answers = profile.raw_intake_answers if isinstance(profile.raw_intake_answers, dict) else {}
    extras = _get_profile_vault_extras(profile)
    if not profile.work_history and (profile.experience or raw_answers.get("experience_json")):
        exp_json = raw_answers.get("experience_json", [])
        profile.work_history = _extract_structured_work_history(
            profile.experience or [], exp_json, summary_text=extras["summary"]
        )
        flag_modified(profile, "work_history")
        mutated = True

    if not profile.education_history and (profile.education or raw_answers.get("education_json")):
        edu_json = raw_answers.get("education_json", [])
        profile.education_history = _extract_structured_education(profile.education or [], edu_json)
        flag_modified(profile, "education_history")
        mutated = True

    if not profile.headline and profile.target_job_title:
        top_skills = ", ".join(profile.skills[:3]) if profile.skills else ""
        profile.headline = f"{profile.target_job_title}" + (f" | {top_skills}" if top_skills else "")
        mutated = True

    if mutated:
        db.commit()
        db.refresh(profile)
    return profile

@router.get("/me/cv", response_model=DefaultCVDocumentResponse)
def get_default_cv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DefaultCVDocumentResponse:
    """Free, lifelong read-only CV composed from the saved profile."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    return _build_default_cv(profile, current_user)


@router.get("/me/cv.pdf")
def download_default_cv(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Exports the default CV. Requires the one-time 10 AED entitlement."""
    enforce_rate_limit(
        request,
        scope="profile_cv_export",
        limit=25,
        window_seconds=600,
        user_id=current_user.id,
    )
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )

    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
    if not profile.cv_download_unlocked and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "payment_required": True,
                "tier": CV_DOWNLOAD_TIER,
                "amount": CV_DOWNLOAD_PRICE_AED,
                "message": "Unlock CV download once to export it as PDF. Viewing stays free.",
            },
        )

    cv = _build_default_cv(profile, current_user)
    extras = _get_profile_vault_extras(profile)
    cv_data = _build_default_cv_data(profile, current_user, cv)
    pdf_bytes = _call_with_supported_kwargs(
        generate_asset_pdf,
        asset_type="cv",
        content_text=_default_cv_markdown(cv, extras=extras),
        target_role=cv.target_job_title or "",
        candidate_name=cv.full_name,
        cv_data=cv_data,
        candidate_location=cv.location or "",
        candidate_phone=cv.phone or "",
        candidate_email=cv_data.get("email") or "",
        candidate_linkedin=cv.linkedin_url or "",
    )
    record_activity_event(
        db,
        "pack_downloaded",
        user_id=current_user.id,
        page_path="/profile",
    )
    db.commit()

    filename = format_white_label_filename(cv.full_name, cv.target_job_title or "", doc_kind="cv", ext="pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.post("/me/cv/email")
def email_default_cv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Emails the purchased default CV PDF to the account email address."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )

    is_admin = bool(getattr(current_user, "is_admin", False) or getattr(current_user, "is_superuser", False))
    if not profile.cv_download_unlocked and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Unlock CV download before requesting email delivery.",
        )

    cv = _build_default_cv(profile, current_user)
    extras = _get_profile_vault_extras(profile)
    cv_data = _build_default_cv_data(profile, current_user, cv)
    pdf_bytes = _call_with_supported_kwargs(
        generate_asset_pdf,
        asset_type="cv",
        content_text=_default_cv_markdown(cv, extras=extras),
        target_role=cv.target_job_title or "",
        candidate_name=cv.full_name,
        cv_data=cv_data,
        candidate_location=cv.location or "",
        candidate_phone=cv.phone or "",
        candidate_email=cv_data.get("email") or "",
        candidate_linkedin=cv.linkedin_url or "",
    )
    filename = format_white_label_filename(cv.full_name, cv.target_job_title or "", doc_kind="cv", ext="pdf")
    if not send_pdf_attachment_email(current_user.email, filename, pdf_bytes):
        logger.error("Unable to deliver purchased CV PDF to account email.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is currently unavailable. You can still download your CV.",
        )
    return {"status": "sent", "message": "Your CV PDF was emailed to your account address."}


@router.patch("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    
    update_data = payload.model_dump(exclude_unset=True)

    raw_answers = dict(profile.raw_intake_answers or {})
    raw_answers_dirty = False

    if "photo_mode" in update_data or "photo_data" in update_data:
        req_mode = update_data.get("photo_mode")
        if req_mode not in ("original", "uploaded", "none"):
            req_mode = None
        incoming_photo = update_data.get("photo_data")
        if req_mode == "none":
            profile.photo_data = None
            raw_answers["photo_mode"] = "none"
            raw_answers.pop("photo_data", None)
            raw_answers_dirty = True
        else:
            mode_out, url_out, _ = resolve_photo_binding(
                profile=profile,
                uploaded_photo=incoming_photo if req_mode != "original" else None,
                requested_mode=req_mode,
            )
            profile.photo_data = url_out
            raw_answers["photo_mode"] = mode_out
            if url_out:
                raw_answers["photo_data"] = url_out
            else:
                raw_answers.pop("photo_data", None)
            raw_answers_dirty = True

    if "verified_profile" in update_data and update_data["verified_profile"] is not None:
        try:
            vp_model = CandidateProfile.model_validate(update_data["verified_profile"])
            mode_out, url_out, _ = resolve_photo_binding(
                profile=profile,
                uploaded_photo=vp_model.photo_url if vp_model.photo_mode == "uploaded" else None,
                requested_mode=vp_model.photo_mode,
            )
            vp_model.photo_mode = mode_out
            vp_model.photo_url = url_out
            profile.photo_data = url_out
            raw_answers["photo_mode"] = mode_out
            raw_answers["verified_profile"] = vp_model.model_dump()
            raw_answers_dirty = True
            if vp_model.experience and "work_history" not in update_data:
                profile.work_history = candidate_profile_to_work_history(vp_model)
                flag_modified(profile, "work_history")
            if vp_model.skills and "skills" not in update_data:
                profile.skills = _clean_str_list(vp_model.skills)
        except Exception:
            pass

    if raw_answers_dirty:
        profile.raw_intake_answers = raw_answers
        flag_modified(profile, "raw_intake_answers")
    
    if "headline" in update_data:
        raw_hl = update_data["headline"]
        profile.headline = normalize_resume_text(strip_white_label_artifacts(raw_hl)).strip() if raw_hl else None

    if "current_location" in update_data:
        raw_loc = str(update_data["current_location"] or "").strip()
        if raw_loc:
            city, country, resolved_loc = resolve_candidate_location(
                raw_location=raw_loc,
                target_country=str(update_data.get("target_country") or profile.target_country or "AE"),
            )
            profile.current_location = resolved_loc or raw_loc
            raw_answers = dict(profile.raw_intake_answers or {})
            if city:
                raw_answers["city"] = city
            if country:
                raw_answers["country"] = country
            profile.raw_intake_answers = raw_answers
            flag_modified(profile, "raw_intake_answers")
        else:
            profile.current_location = None
    
    if "visa_status" in update_data and update_data["visa_status"]:
        profile.visa_status = _normalize_visa_status(update_data["visa_status"])
    
    if "availability" in update_data:
        profile.availability = update_data["availability"]
    
    if "linkedin_url" in update_data:
        raw_li = update_data["linkedin_url"]
        if isinstance(raw_li, str):
            raw_li = raw_li.strip()
            if not raw_li:
                raw_li = None
            elif not raw_li.startswith(("http://", "https://")):
                raw_li = f"https://{raw_li.lstrip('/')}"
        profile.linkedin_url = raw_li
    
    if "target_job_title" in update_data:
        profile.target_job_title = update_data["target_job_title"]
    
    if "skills" in update_data and update_data["skills"] is not None:
        profile.skills = _clean_str_list(update_data["skills"])

    if "education" in update_data and update_data["education"] is not None:
        profile.education = _normalise_education_for_cv(update_data["education"])

    if "education_history" in update_data and update_data["education_history"] is not None:
        normalized_edu = []
        for entry in _normalise_education_for_cv(update_data["education_history"]):
            entry_copy = dict(entry)
            if not entry_copy.get("id"):
                entry_copy["id"] = str(uuid_lib.uuid4())
            normalized_edu.append(entry_copy)
        profile.education_history = normalized_edu
        flag_modified(profile, "education_history")

    if "work_history" in update_data and update_data["work_history"] is not None:
        extras = _get_profile_vault_extras(profile)
        normalized_work = []
        for entry in _normalise_work_for_cv(update_data["work_history"], summary_text=extras["summary"]):
            entry_copy = dict(entry)
            if not entry_copy.get("id"):
                entry_copy["id"] = str(uuid_lib.uuid4())
            normalized_work.append(entry_copy)
        profile.work_history = normalized_work
        flag_modified(profile, "work_history")

    if "portfolio_url" in update_data:
        raw_port = update_data["portfolio_url"]
        if isinstance(raw_port, str):
            raw_port = raw_port.strip()
            if not raw_port:
                raw_port = None
            elif not raw_port.startswith(("http://", "https://")):
                raw_port = f"https://{raw_port.lstrip('/')}"
        profile.portfolio_url = raw_port

    legacy_fields = [
        "phone", "nationality", "target_country", "target_countries",
        "notice_period_days", "target_company_type", "target_industry",
        "transferable_skills", "is_fresher"
    ]
    for field in legacy_fields:
        if field in update_data:
            setattr(profile, field, update_data[field])
    
    score = 0
    if profile.first_name and profile.last_name:
        score += 20
    if profile.skills:
        score += 20
    if profile.education_history or profile.education:
        score += 15
    if profile.work_history or profile.experience:
        score += 20
    if profile.target_job_title:
        score += 10
    if profile.headline:
        score += 5
    if profile.visa_status:
        score += 5
    if profile.availability:
        score += 5
    
    profile.completion_percentage = min(score, 100)
    
    db.commit()
    db.refresh(profile)
    return profile

@router.post("/merge-cv", response_model=MergeCVResponse)
async def merge_cv_updates(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MergeCVResponse:
    enforce_rate_limit(
        request,
        scope="profile_merge_cv",
        limit=15,
        window_seconds=600,
        user_id=current_user.id,
    )
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete onboarding first.",
        )
    
    filename = file.filename or "cv.pdf"
    content_bytes = await read_upload_with_limit(file, 10 * 1024 * 1024)
    if len(content_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded CV file is empty.",
        )
    
    logger.info(f"User {current_user.email} uploading CV for merge: '{filename}' ({len(content_bytes)} bytes)")
    
    bot = QuestionnaireBot(db)
    try:
        parsed_data = bot.parse_uploaded_cv(content_bytes, filename=filename)
    finally:
        del content_bytes
    raw_parsed = parsed_data if isinstance(parsed_data, dict) else {}
    normalized_parsed = normalize_structured_cv(raw_parsed)

    merged_summary = str(normalized_parsed.get("summary") or "").strip()
    new_work_source = normalized_parsed.get("work_history") or normalized_parsed.get("experience_json") or []
    new_edu_source = normalized_parsed.get("education_items") or normalized_parsed.get("education_json") or []
    new_skills = _clean_str_list(normalized_parsed.get("skills") or [])

    existing_work = [dict(w) for w in (profile.work_history or []) if isinstance(w, dict)]
    existing_companies = {
        ((w.get("company") or "").strip().lower(), (w.get("job_title") or "").strip().lower())
        for w in existing_work
    }

    new_work_entries = _extract_structured_work_history([], new_work_source, summary_text=merged_summary)
    merged_roles = 0
    for new_entry in new_work_entries:
        key = (
            (new_entry.get("company") or "").strip().lower(),
            (new_entry.get("job_title") or "").strip().lower(),
        )
        if key not in existing_companies:
            existing_work.append(new_entry)
            existing_companies.add(key)
            merged_roles += 1

    profile.work_history = existing_work
    flag_modified(profile, "work_history")
    if existing_work and not profile.experience:
        profile.experience = [
            {
                "title": w.get("job_title") or "",
                "company": w.get("company") or "",
                "city": w.get("city"),
                "duration": w.get("duration") or _format_cv_period(w),
                "highlights": w.get("highlights") or [],
                "details": "\n".join(w.get("highlights") or []),
            }
            for w in existing_work
        ]
        flag_modified(profile, "experience")

    updated_skills = _clean_str_list(list(profile.skills or []))
    existing_skills = {s.lower() for s in updated_skills}
    merged_skills = 0
    for skill in new_skills:
        if skill.lower() not in existing_skills:
            updated_skills.append(skill)
            existing_skills.add(skill.lower())
            merged_skills += 1
    profile.skills = updated_skills
    flag_modified(profile, "skills")

    existing_edu = [dict(e) for e in (profile.education_history or []) if isinstance(e, dict)]
    for e in existing_edu:
        if not e.get("id"):
            e["id"] = str(uuid_lib.uuid4())
    existing_degrees = {
        ((e.get("degree") or "").strip().lower(), (e.get("institution") or "").strip().lower())
        for e in existing_edu
    }

    new_edu_entries = _extract_structured_education([], new_edu_source)
    merged_education = 0
    for new_entry in new_edu_entries:
        if not new_entry.get("id"):
            new_entry["id"] = str(uuid_lib.uuid4())
        key = (
            (new_entry.get("degree") or "").strip().lower(),
            (new_entry.get("institution") or "").strip().lower(),
        )
        if key not in existing_degrees:
            existing_edu.append(new_entry)
            existing_degrees.add(key)
            merged_education += 1

    profile.education_history = existing_edu
    flag_modified(profile, "education_history")
    if existing_edu and not profile.education:
        profile.education = [
            {
                "degree": e.get("degree") or "",
                "institution": e.get("institution") or "",
                "year": e.get("year") or "",
                "field_of_study": e.get("field_of_study"),
            }
            for e in existing_edu
        ]
        flag_modified(profile, "education")

    # Persist structured vault extras cleanly in raw_intake_answers
    raw_answers = dict(profile.raw_intake_answers or {})
    if merged_summary:
        raw_answers["summary"] = merged_summary
    for list_key in ("languages", "certifications", "references"):
        merged_vals = _clean_str_list(list(raw_answers.get(list_key) or []) + list(normalized_parsed.get(list_key) or []))
        if merged_vals:
            raw_answers[list_key] = merged_vals
    if normalized_parsed.get("experience_json"):
        raw_answers["experience_json"] = normalized_parsed["experience_json"]
    if normalized_parsed.get("education_json"):
        raw_answers["education_json"] = normalized_parsed["education_json"]

    if normalized_parsed.get("target_job_title"):
        profile.target_job_title = normalized_parsed["target_job_title"]
    if normalized_parsed.get("visa_status"):
        profile.visa_status = _normalize_visa_status(normalized_parsed["visa_status"])
    if normalized_parsed.get("linkedin_url"):
        profile.linkedin_url = normalized_parsed["linkedin_url"]

    # Validate location and never overwrite a valid existing location with empty or synthetic "Dubai, GCC"
    raw_incoming_loc = str(raw_parsed.get("current_location") or "").strip()
    has_incoming_city_country = bool(normalized_parsed.get("city") or normalized_parsed.get("country"))
    is_synthetic_incoming = (
        (not raw_incoming_loc and not has_incoming_city_country)
        or raw_incoming_loc.lower() in ("gcc", "dubai, gcc")
        or raw_incoming_loc.lower().endswith(", gcc")
        or (raw_incoming_loc and is_placeholder_text(raw_incoming_loc))
    )
    existing_loc = (profile.current_location or "").strip()
    existing_is_valid = bool(
        existing_loc
        and existing_loc.lower() not in ("gcc", "dubai, gcc")
        and not existing_loc.lower().endswith(", gcc")
        and not is_placeholder_text(existing_loc)
    )
    resolved_city, resolved_country, resolved_loc = resolve_candidate_location(
        raw_location=raw_incoming_loc,
        city=str(normalized_parsed.get("city") or ""),
        country=str(normalized_parsed.get("country") or ""),
        target_country=str(normalized_parsed.get("target_country") or profile.target_country or "AE"),
    )
    if existing_loc and not existing_is_valid:
        _, _, upgraded_existing = resolve_candidate_location(
            raw_location=existing_loc,
            target_country=str(profile.target_country or "AE"),
        )
        if upgraded_existing:
            profile.current_location = upgraded_existing
    if resolved_loc and (not existing_is_valid or not is_synthetic_incoming):
        profile.current_location = resolved_loc
        if resolved_city:
            raw_answers["city"] = resolved_city
        if resolved_country:
            raw_answers["country"] = resolved_country
    elif existing_is_valid:
        ex_city, ex_country, _ = resolve_candidate_location(
            raw_location=existing_loc,
            target_country=str(profile.target_country or "AE"),
        )
        if ex_city:
            raw_answers["city"] = ex_city
        if ex_country:
            raw_answers["country"] = ex_country

    profile.raw_intake_answers = raw_answers
    flag_modified(profile, "raw_intake_answers")
    
    score = 0
    if profile.first_name and profile.last_name:
        score += 20
    if profile.skills:
        score += 20
    if profile.education_history or profile.education:
        score += 15
    if profile.work_history or profile.experience:
        score += 20
    if profile.target_job_title:
        score += 10
    if profile.headline:
        score += 5
    if profile.visa_status:
        score += 5
    if profile.availability:
        score += 5
    profile.completion_percentage = min(score, 100)
    
    db.commit()
    db.refresh(profile)
    
    return MergeCVResponse(
        merged_roles=merged_roles,
        merged_skills=merged_skills,
        merged_education=merged_education,
        updated_work_history=profile.work_history,
        updated_skills=profile.skills,
        updated_education_history=profile.education_history,
    )


@router.get("/public/{slug}", response_model=PublicProfileCardResponse)
def get_public_profile_card(
    slug: str,
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(
        Profile.public_slug == slug,
        Profile.is_public_card == True
    ).first()
    
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile card not found or not public.",
        )
    
    return profile


@router.post("/public", response_model=ProfileResponse)
def toggle_public_card(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found.",
        )
    
    profile.is_public_card = not profile.is_public_card
    if profile.is_public_card and not profile.public_slug:
        profile.public_slug = _generate_public_slug()
        while db.query(Profile).filter(Profile.public_slug == profile.public_slug).first():
            profile.public_slug = _generate_public_slug()
    
    db.commit()
    db.refresh(profile)
    return profile