"""
bots/prep_bot.py
----------------
The 4th Bot: Prep Bot.

Concurrently generates 4 application package assets via ThreadPoolExecutor:
  1. ATS-Optimized CV (Markdown formatted with ATS keyword score)
  2. Tailored 250-word STAR Cover Letter
  3. Assessment Prep Pack (STAR interview answers + behavioral test prep)
  4. Company & Role Intelligence Brief
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
import time
from typing import Any, Optional, Union

from google import genai
from google.genai import types as genai_types
from sqlalchemy import func
from sqlalchemy.orm import Session

from bots.hunter_bot import _detect_job_domain
from bots.matcher_bot import (
    build_arabic_cover_letter_markdown,
    build_arabic_cv_markdown,
    compute_ats_breakdown,
    extract_secondary_bonus_skills,
    format_arabic_date,
    get_language_prompt_instruction,
    normalize_document_language,
    prioritize_impact_bullets,
    promote_evidenced_keywords,
    tighten_executive_summary,
)
from config import settings
from enums import ApplicationStatus
from models import CompanyBriefCache, JobApplication, PreparedAsset, Profile, User
from schemas import StructuredCVDocument
from services.candidate_verification import (
    build_candidate_profile_from_profile,
    build_candidate_profile_from_structured_cv,
    candidate_profile_to_work_history,
    detect_cv_cover_letter_conflicts,
    reconcile_cover_letter_dates,
)
from services.cv_normalizer import (
    clean_bullets,
    is_internal_platform_email,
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


def calculate_uae_gratuity(
    basic_salary_aed: float,
    years_of_service: float,
    contract_type: str = "limited",
) -> dict[str, Any]:
    """
    Calculates End-of-Service Benefit under UAE Federal Decree-Law No. 33 of 2021:
      - < 1 year continuous service: 0 AED
      - First 5 years: 21 calendar days of basic wage per year
      - Beyond 5 years: 30 calendar days of basic wage per additional year
      - Total capped at 24 months (2 years) of basic salary
    """
    basic = max(0.0, float(basic_salary_aed or 0.0))
    years = max(0.0, float(years_of_service or 0.0))
    daily_wage = basic / 30.0 if basic > 0 else 0.0

    if years < 1.0 or basic <= 0.0:
        return {
            "basic_salary_aed": round(basic, 2),
            "years_of_service": round(years, 2),
            "contract_type": (contract_type or "limited").strip().lower(),
            "daily_basic_wage_aed": round(daily_wage, 2),
            "first_five_years_aed": 0.0,
            "post_five_years_aed": 0.0,
            "total_gratuity_aed": 0.0,
            "capped_at_two_years": False,
            "legal_note": (
                "Under UAE Federal Decree-Law No. 33 of 2021, workers qualify for end-of-service "
                "gratuity after completing at least 1 full year of continuous service."
            ),
        }

    first_five_years = min(years, 5.0)
    post_five_years = max(0.0, years - 5.0)
    first_five_amt = first_five_years * 21.0 * daily_wage
    post_five_amt = post_five_years * 30.0 * daily_wage
    raw_total = first_five_amt + post_five_amt
    two_year_cap = basic * 24.0
    capped = raw_total > two_year_cap
    final_total = min(raw_total, two_year_cap)

    ct_clean = (contract_type or "limited").strip().lower()
    note = (
        "Calculated on basic salary (excludes housing/transport allowances) at 21 days/yr for "
        "years 1-5 and 30 days/yr thereafter under UAE Federal Decree-Law No. 33 of 2021."
    )
    if ct_clean == "unlimited_resignation":
        note += " Note: Post-Feb 2023 UAE contracts follow unified full-gratuity terms without legacy resignation reductions."

    return {
        "basic_salary_aed": round(basic, 2),
        "years_of_service": round(years, 2),
        "contract_type": ct_clean,
        "daily_basic_wage_aed": round(daily_wage, 2),
        "first_five_years_aed": round(first_five_amt, 2),
        "post_five_years_aed": round(post_five_amt, 2),
        "total_gratuity_aed": round(final_total, 2),
        "capped_at_two_years": capped,
        "legal_note": note,
    }


def estimate_gcc_salary_and_script(
    role: str,
    target_country: str = "AE",
    experience_level: str = "mid",
    visa_status: Optional[str] = None,
) -> dict[str, Any]:
    """
    Returns an AED monthly salary range, GCC allowance breakdown (Basic/Housing/Transport),
    and a counter-offer negotiation script tailored to the role and market.
    """
    clean_role = (role or "Operations Specialist").strip()
    domain = _detect_job_domain(clean_role)
    domain_ranges = {
        "tech": (16000, 28000),
        "finance": (14000, 24000),
        "healthcare": (12000, 22000),
        "engineering": (14000, 24000),
        "sales_marketing": (11000, 20000),
        "operations": (10000, 18000),
        "hospitality": (6500, 12500),
        "general": (11000, 19000),
    }
    base_low, base_high = domain_ranges.get(domain, (11000, 19000))

    rl = clean_role.lower()
    lvl = (experience_level or "mid").strip().lower()
    if any(k in rl for k in ("director", "vp", "head of", "chief", "executive")) or lvl == "executive":
        mult = 1.65
    elif any(k in rl for k in ("senior", "lead", "principal", "manager")) or lvl == "senior":
        mult = 1.25
    elif any(k in rl for k in ("junior", "intern", "commis", "assistant", "trainee")) or lvl == "junior":
        mult = 0.72
    else:
        mult = 1.0

    country_mult = {
        "AE": 1.0,
        "SA": 1.06,
        "QA": 1.05,
        "KW": 0.95,
        "BH": 0.85,
        "OM": 0.82,
    }.get((target_country or "AE").strip().upper(), 1.0)

    low_aed = int(round((base_low * mult * country_mult) / 500.0) * 500)
    high_aed = int(round((base_high * mult * country_mult) / 500.0) * 500)
    mid_aed = int(round(((low_aed + high_aed) / 2.0) / 500.0) * 500)
    basic_aed = int(round(mid_aed * 0.65))
    housing_aed = int(round(mid_aed * 0.25))
    transport_aed = mid_aed - basic_aed - housing_aed

    visa_note = "ready for quick onboarding" if "visit" in str(visa_status or "").lower() else "holding transferable GCC experience"
    script = (
        f"Thank you for extending the {clean_role} offer. Based on current {target_country.upper()} market benchmarks "
        f"(AED {low_aed:,} - {high_aed:,}/mo) and my immediate readiness ({visa_note}), could we align the total monthly package "
        f"closer to AED {high_aed:,} - structured around 65% Basic Salary (AED {int(round(high_aed * 0.65)):,}) to reflect end-of-service "
        f"gratuity norms alongside Housing and Transport allowances?"
    )

    return {
        "target_role": clean_role,
        "target_country": (target_country or "AE").strip().upper(),
        "monthly_total_low_aed": low_aed,
        "monthly_total_high_aed": high_aed,
        "monthly_midpoint_aed": mid_aed,
        "basic_salary_aed": basic_aed,
        "housing_allowance_aed": housing_aed,
        "transport_allowance_aed": transport_aed,
        "benchmark_range_aed": f"AED {low_aed:,} - {high_aed:,} / month",
        "recommended_split": f"65% Basic (AED {basic_aed:,}) / 25% Housing (AED {housing_aed:,}) / 10% Transport (AED {transport_aed:,})",
        "counter_offer_script": script,
    }


class PrepBot:
    """Generates complete candidate application asset package."""

    def __init__(self, db: Session):
        self.db = db
        self.last_brief_cached: bool = False
        self.last_verification_warnings: list[str] = []

    @staticmethod
    def _normalize_company_key(company: str, country_code: str = "AE") -> tuple[str, str]:
        norm_comp = re.sub(r"[^a-z0-9]+", " ", (company or "").strip().lower()).strip() or "employer"
        norm_country = (country_code or "AE").strip().upper()[:10] or "AE"
        return norm_comp, norm_country

    def _get_cached_company_brief(self, company: str, country_code: str = "AE") -> Optional[str]:
        """Returns 14-day cached employer briefing for (normalized_company, country_code) if unexpired."""
        norm_comp, norm_country = self._normalize_company_key(company, country_code)
        row = (
            self.db.query(CompanyBriefCache)
            .filter(
                CompanyBriefCache.normalized_company == norm_comp,
                CompanyBriefCache.country_code == norm_country,
            )
            .order_by(CompanyBriefCache.cached_at.desc())
            .first()
        )
        if not row or not row.expires_at:
            return None
        exp = row.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > datetime.now(timezone.utc) and row.brief_text:
            return row.brief_text
        return None

    def _save_company_brief_cache(self, company: str, country_code: str, brief_text: str) -> None:
        """Persists or refreshes a 14-day employer intelligence brief in DB."""
        if not brief_text or not brief_text.strip():
            return
        norm_comp, norm_country = self._normalize_company_key(company, country_code)
        now = datetime.now(timezone.utc)
        row = (
            self.db.query(CompanyBriefCache)
            .filter(
                CompanyBriefCache.normalized_company == norm_comp,
                CompanyBriefCache.country_code == norm_country,
            )
            .first()
        )
        if row:
            row.company_name = (company or row.company_name).strip()[:255]
            row.brief_text = brief_text
            row.cached_at = now
            row.expires_at = now + timedelta(days=14)
        else:
            row = CompanyBriefCache(
                normalized_company=norm_comp,
                country_code=norm_country,
                company_name=(company or "Employer").strip()[:255],
                brief_text=brief_text,
                cached_at=now,
                expires_at=now + timedelta(days=14),
            )
            self.db.add(row)
        self.db.commit()

    def generate_package(
        self,
        user: User,
        profile: Profile,
        application: JobApplication,
        language: str = "en",
        cv_header_meta: Optional[dict[str, str]] = None,
    ) -> None:
        """Runs concurrent asset synthesis across threads incorporating smart AI enhancements, 14-day brief cache, and document language."""
        doc_lang = normalize_document_language(language)
        job = application.job_posting
        posting_role = (getattr(job, "job_title", None) or "").strip() or (getattr(profile, "target_job_title", None) or "").strip() or "Target Role"
        target_role = (getattr(profile, "target_job_title", None) or "").strip() or posting_role
        job_location = (getattr(job, "location", None) or "").strip()
        keywords = getattr(job, "extracted_keywords", None) or application.matched_skills or []
        secondary_skills = extract_secondary_bonus_skills(profile, posting_role, job.description_text)

        country_code = str(getattr(profile, "target_country", None) or "AE").strip().upper()
        cached_brief = self._get_cached_company_brief(job.company_name, country_code=country_code)
        self.last_brief_cached = bool(cached_brief)

        # Pre-load ORM scalars (including user.email) cleanly before spawning worker threads
        visa_status = getattr(profile, "visa_status", None) or "transferable_residence"
        notice_days = getattr(profile, "notice_period_days", None)
        user_email = getattr(getattr(profile, "user", None), "email", "") or ""
        _ = (
            profile.first_name,
            profile.last_name,
            profile.phone,
            profile.current_location,
            profile.linkedin_url,
            getattr(profile, "portfolio_url", None),
            getattr(profile, "nationality", None),
            getattr(profile, "headline", None),
            getattr(profile, "availability", None),
            profile.skills,
            profile.transferable_skills,
            profile.experience,
            profile.education,
            getattr(profile, "work_history", None),
            getattr(profile, "education_history", None),
            getattr(profile, "raw_intake_answers", None),
            profile.target_industry,
        )

        tasks = {
            "cv": lambda: self._generate_cv_with_structured(
                profile,
                target_role,
                job.description_text,
                matched_skills=application.matched_skills,
                jd_keywords=keywords,
                language=doc_lang,
                cv_header_meta=cv_header_meta,
                user_email=user_email,
            ),
            "cover_letter": lambda: self._generate_cover_letter(
                profile,
                posting_role,
                job.company_name,
                job.description_text,
                secondary_skills=secondary_skills,
                language=doc_lang,
                job_location=job_location,
            ),
            "prep_pack": lambda: self._run_prep(
                profile,
                posting_role,
                job.description_text,
                matched_skills=application.matched_skills,
                visa_status=visa_status,
                notice_period_days=notice_days,
                target_country=country_code,
            ),
            "brief": (lambda: cached_brief) if cached_brief else (
                lambda: self._generate_brief(
                    job.company_name,
                    job.description_text,
                    role=posting_role,
                )
            ),
        }

        results: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_to_type = {executor.submit(fn): asset_type for asset_type, fn in tasks.items()}
            for future in as_completed(future_to_type):
                asset_type = future_to_type[future]
                results[asset_type] = future.result()

        cv_res = results.get("cv", ("", {}))
        if isinstance(cv_res, tuple) and len(cv_res) == 2:
            cv_raw, structured_cv_raw = cv_res
        else:
            cv_raw, structured_cv_raw = str(cv_res or ""), {}

        # Clean all generated texts of raw LaTeX/backslashes/placeholders before saving
        cv_clean = self._clean_latex_formatting(cv_raw)
        cl_clean = self._clean_latex_formatting(results.get("cover_letter", ""))
        brief_clean = self._clean_latex_formatting(results.get("brief", ""))
        structured_cv_clean = normalize_structured_cv(structured_cv_raw) if isinstance(structured_cv_raw, dict) and structured_cv_raw else None

        # Mandatory SSOT verification & Cover Letter date conflict reconciliation
        self.last_verification_warnings = []
        try:
            verified_profile = build_candidate_profile_from_profile(profile, user=user)
            if structured_cv_clean and not verified_profile.experience:
                verified_profile = build_candidate_profile_from_structured_cv(
                    structured_cv_clean, profile=profile, user=user
                ).profile
            if verified_profile.experience and cl_clean:
                reconciled_cl, detected_conflicts, remaining_conflicts = reconcile_cover_letter_dates(
                    cl_clean, verified_profile
                )
                if detected_conflicts:
                    cl_clean = reconciled_cl
                    for conflict in detected_conflicts:
                        logger.warning(
                            "CV/cover-letter date conflict reconciled for application %s: %s",
                            application.id,
                            conflict,
                        )
                    reconciled_count = len(detected_conflicts) - len(remaining_conflicts)
                    if reconciled_count > 0:
                        self.last_verification_warnings.append(
                            f"Reconciled {reconciled_count} Cover Letter date mismatch(es) against verified CV profile."
                        )
                    for rem in remaining_conflicts:
                        self.last_verification_warnings.append(rem)
            if self.last_verification_warnings:
                lm_meta = dict(application.line_manager_info) if isinstance(application.line_manager_info, dict) else {}
                lm_meta["verification_warnings"] = list(self.last_verification_warnings)
                application.line_manager_info = lm_meta
        except Exception as verify_exc:
            logger.warning(
                "Candidate verification guardrail skipped for application %s: %s",
                application.id,
                verify_exc,
            )

        if not cached_brief and brief_clean:
            try:
                self._save_company_brief_cache(job.company_name, country_code, brief_clean)
            except Exception as cache_exc:
                logger.warning(f"Could not persist company brief cache: {cache_exc}")

        prep_data = self._clean_nested_value(results.get("prep_pack", ""))

        # Compute tailored ATS score from synthesized CV against JD
        breakdown = compute_ats_breakdown(
            profile=profile,
            job_title=posting_role,
            jd_text=job.description_text,
            matched_skills=application.matched_skills,
            missing_skills=application.missing_skills,
            tailored_cv_text=cv_clean,
        )

        # Save all assets with version management
        self._save_asset(
            application,
            "cv",
            cv_clean,
            ats_score=breakdown["ats_keyword_coverage"],
            content_json=structured_cv_clean,
        )
        self._save_asset(application, "cover_letter", cl_clean)
        self._save_asset(application, "prep_pack", prep_data, is_json=isinstance(prep_data, (dict, list)))
        self._save_asset(application, "brief", brief_clean)

        application.status = ApplicationStatus.PACKAGE_READY
        self.db.commit()

    @staticmethod
    def _clean_candidate_name(profile: Profile) -> str:
        first = (getattr(profile, "first_name", None) or "").strip()
        last = (getattr(profile, "last_name", None) or "").strip()
        full = f"{first} {last}".strip()
        cleaned = normalize_resume_text(strip_white_label_artifacts(full)).strip(" -|,")
        return cleaned or "Candidate"

    def _clean_latex_formatting(self, text: str) -> str:
        """Strips LaTeX delimiters/commands, watermarks, admin leaks, placeholders, and kerning typos while preserving bilingual dividers."""
        if not text:
            return ""
        s = str(text)
        # Strip \( ... \) and \[ ... \]
        s = re.sub(r'\\\((.+?)\\\)', r'\1', s)
        s = re.sub(r'\\\[(.+?)\\\]', r'\1', s)
        # Strip common LaTeX formatting macros if any
        s = re.sub(r'\\href\{([^}]*)\}\{([^}]*)\}', r'\2 (\1)', s)
        s = re.sub(r'\\(?:textbf|textit|emph|underline|text|textrm)\{([^}]*)\}', r'\1', s)
        s = re.sub(r'\\(?:begin|end)\{[^}]*\}', '', s)
        s = re.sub(r'^\s*\\item\s*', '- ', s, flags=re.MULTILINE)
        s = s.replace(r'\\', '\n')
        # Strip escaped characters: \%, \$, \&, \#, \_
        s = s.replace(r'\%', '%')
        s = s.replace(r'\$', '$')
        s = s.replace(r'\&', '&')
        s = s.replace(r'\#', '#')
        s = s.replace(r'\_', '_')

        # Preserve standalone horizontal markdown dividers (---) across white-label line scrubber
        divider_token = "__FEXR_BILINGUAL_DIVIDER__"
        s = re.sub(r'(?m)^\s*---\s*$', divider_token, s)

        s = strip_white_label_artifacts(s)
        s = strip_placeholders(s)
        s = normalize_resume_text(s)

        s = s.replace(divider_token, "---")
        s = re.sub(r'\n{3,}', '\n\n', s)
        return s.strip()

    def _clean_nested_value(self, value: Any) -> Any:
        """Recursively cleans string leaves inside dict/list assets (e.g. prep_pack JSON)."""
        if isinstance(value, str):
            return self._clean_latex_formatting(value)
        if isinstance(value, list):
            return [self._clean_nested_value(item) for item in value]
        if isinstance(value, dict):
            return {k: self._clean_nested_value(v) for k, v in value.items()}
        return value

    @staticmethod
    def _coerce_raw_entries(raw_items: Any, kind: str) -> list[dict[str, Any]]:
        if not isinstance(raw_items, list):
            return []
        out: list[dict[str, Any]] = []
        for item in raw_items:
            if isinstance(item, dict):
                out.append(item)
            elif item is not None:
                txt = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(item))))
                if not txt or is_placeholder_text(txt):
                    continue
                if kind == "work":
                    out.append({"job_title": "", "company": "", "highlights": [txt]})
                else:
                    out.append({"degree": txt, "institution": ""})
        return out

    def _build_baseline_structured_cv(
        self,
        profile: Profile,
        role: str,
        matched_skills: Optional[list[str]] = None,
        jd_keywords: Optional[list[str]] = None,
        cv_header_meta: Optional[dict[str, str]] = None,
        user_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Builds a normalized StructuredCVDocument dict strictly from verified CandidateProfile SSOT."""
        raw_intake = getattr(profile, "raw_intake_answers", None)
        if not isinstance(raw_intake, dict):
            raw_intake = {}

        verified_profile = build_candidate_profile_from_profile(profile)
        verified_work = candidate_profile_to_work_history(verified_profile)

        first_raw = (getattr(profile, "first_name", None) or "").strip()
        last_raw = (getattr(profile, "last_name", None) or "").strip()
        full_clean = self._clean_candidate_name(profile)
        if full_clean == "Candidate" and verified_profile.full_name and verified_profile.full_name != "Candidate":
            full_clean = verified_profile.full_name
        if full_clean == "Candidate":
            first_clean, last_clean = "Candidate", ""
        else:
            parts = full_clean.split(" ", 1)
            first_clean = parts[0]
            last_clean = parts[1] if len(parts) > 1 else ""

        resolved_email = (
            user_email
            if user_email is not None
            else (verified_profile.email or getattr(getattr(profile, "user", None), "email", "") or "")
        ).strip()
        if is_internal_platform_email(resolved_email):
            resolved_email = ""
        resolved_email = resolved_email or None

        target_country = str(getattr(profile, "target_country", None) or "AE").strip().upper() or "AE"
        raw_loc = str(verified_profile.location or getattr(profile, "current_location", None) or "").strip()
        city_in = str(raw_intake.get("city") or "").strip()
        country_in = str(raw_intake.get("country") or "").strip()
        city, country, formatted_loc = resolve_candidate_location(
            raw_location=raw_loc,
            city=city_in,
            country=country_in,
            target_country=target_country,
        )

        target_role_raw = getattr(profile, "target_job_title", None) or verified_profile.headline_role or role or ""
        clean_target_role = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(target_role_raw)))
        ).strip()
        if is_placeholder_text(clean_target_role):
            clean_target_role = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(role or "")))).strip()

        explicit_skills = list(verified_profile.skills or getattr(profile, "skills", None) or [])
        transferable = list(getattr(profile, "transferable_skills", None) or [])
        keywords = list(jd_keywords or matched_skills or [])
        combined_skills = list(dict.fromkeys(explicit_skills + keywords + transferable))

        raw_work = verified_work or getattr(profile, "work_history", None) or getattr(profile, "experience", None) or []
        raw_edu = getattr(profile, "education_history", None) or getattr(profile, "education", None) or []

        raw_summary = (
            verified_profile.summary
            or getattr(profile, "summary", None)
            or raw_intake.get("summary")
            or getattr(profile, "headline", None)
            or ""
        )

        raw_langs = list(raw_intake.get("languages") or [])
        if isinstance(cv_header_meta, dict) and cv_header_meta.get("languages"):
            for lang_tok in re.split(r"[,|;]+", str(cv_header_meta["languages"])):
                lt = lang_tok.strip()
                if lt and lt.lower() not in {x.lower() for x in raw_langs}:
                    raw_langs.append(lt)

        raw_certs = list(raw_intake.get("certifications") or [])
        raw_refs = list(raw_intake.get("references") or [])
        raw_personal = list(raw_intake.get("personal_details") or [])

        # If profile explicitly carries nationality / visa_status without a populated personal_details list,
        # keep them available only if present (never fabricate).
        nat_val = (getattr(profile, "nationality", None) or raw_intake.get("nationality") or "").strip()
        visa_val = (
            (cv_header_meta.get("visa") if isinstance(cv_header_meta, dict) else None)
            or getattr(profile, "visa_status", None)
            or raw_intake.get("visa_status")
            or ""
        ).strip()
        if nat_val and not any("nationality" in str(p).lower() for p in raw_personal):
            raw_personal.append(f"Nationality: {nat_val}")
        if visa_val and not any("visa" in str(p).lower() for p in raw_personal):
            raw_personal.append(f"Visa Status: {visa_val}")

        normalized = normalize_structured_cv({
            "first_name": first_clean,
            "last_name": last_clean,
            "email": resolved_email,
            "phone": getattr(profile, "phone", None) or "",
            "city": city,
            "country": country,
            "current_location": formatted_loc,
            "linkedin_url": getattr(profile, "linkedin_url", None) or "",
            "portfolio_url": getattr(profile, "portfolio_url", None) or raw_intake.get("portfolio_url") or "",
            "nationality": nat_val,
            "visa_status": visa_val,
            "target_country": target_country,
            "target_job_title": clean_target_role or None,
            "summary": raw_summary,
            "skills": combined_skills,
            "personal_details": raw_personal,
            "languages": raw_langs,
            "certifications": raw_certs,
            "references": raw_refs,
            "work_history": self._coerce_raw_entries(raw_work, "work"),
            "education_items": self._coerce_raw_entries(raw_edu, "edu"),
            "_allow_mock_phone": False,
        })

        # Promote high-value keywords already evidenced in the candidate's own bullets & impact-sort Bullet #1
        work_items = normalized.get("work_history") or []
        for w in work_items:
            if isinstance(w, dict) and w.get("highlights"):
                w["highlights"] = prioritize_impact_bullets(w["highlights"])

        promoted_skills = promote_evidenced_keywords(
            profile_skills=normalized.get("skills") or [],
            work_history=work_items,
            jd_text="",
            extra_keywords=list(jd_keywords or matched_skills or []),
            summary_text=normalized.get("summary") or "",
        )
        normalized["skills"] = promoted_skills

        normalized["summary"] = tighten_executive_summary(
            summary_text=normalized.get("summary") or "",
            target_role=normalized.get("target_job_title") or clean_target_role or role,
            work_history=work_items,
            skills=promoted_skills,
            location=normalized.get("current_location") or "",
        )

        # Validate strictly against StructuredCVDocument schema keys
        doc_model = StructuredCVDocument(
            first_name=normalized.get("first_name") or first_clean,
            last_name=normalized.get("last_name") or last_clean,
            email=normalized.get("email"),
            phone=normalized.get("phone"),
            city=normalized.get("city"),
            country=normalized.get("country"),
            current_location=normalized.get("current_location"),
            linkedin_url=normalized.get("linkedin_url"),
            portfolio_url=normalized.get("portfolio_url"),
            nationality=normalized.get("nationality"),
            visa_status=normalized.get("visa_status"),
            target_country=normalized.get("target_country") or target_country,
            target_job_title=normalized.get("target_job_title"),
            summary=normalized.get("summary"),
            skills=normalized.get("skills") or [],
            personal_details=normalized.get("personal_details") or [],
            languages=normalized.get("languages") or [],
            certifications=normalized.get("certifications") or [],
            references=normalized.get("references") or [],
            work_history=work_items,
            education_items=normalized.get("education_items") or [],
        )
        return doc_model.model_dump()

    @staticmethod
    def _format_structured_cv_markdown(
        structured: dict[str, Any],
        cv_header_meta: Optional[dict[str, str]] = None,
    ) -> str:
        """Formats a normalized StructuredCVDocument dict into canonical single-column ATS Markdown."""
        full_name = f"{structured.get('first_name') or ''} {structured.get('last_name') or ''}".strip() or "Candidate"
        contact_parts = [
            p for p in [
                structured.get("current_location") or "",
                structured.get("phone") or "",
                structured.get("email") or "",
                structured.get("linkedin_url") or "",
                structured.get("portfolio_url") or "",
            ] if p and str(p).strip()
        ]
        contact_line = " | ".join(contact_parts)

        meta_parts: list[str] = []
        if isinstance(cv_header_meta, dict):
            if cv_header_meta.get("visa"):
                meta_parts.append(f"Visa Status: {cv_header_meta['visa']}")
            if cv_header_meta.get("availability"):
                meta_parts.append(f"Availability: {cv_header_meta['availability']}")
            if cv_header_meta.get("languages"):
                meta_parts.append(f"Languages: {cv_header_meta['languages']}")
        meta_line = " | ".join(meta_parts)

        header_lines = [f"# {full_name}"]
        if contact_line:
            header_lines.append(contact_line)
        if meta_line:
            header_lines.append(meta_line)

        sections: list[str] = ["\n".join(header_lines)]

        summary = str(structured.get("summary") or "").strip()
        if summary and not is_placeholder_text(summary):
            sections.append(f"## Professional Summary\n{summary}")

        skills = [str(s).strip() for s in (structured.get("skills") or []) if str(s).strip() and not is_placeholder_text(str(s))]
        if skills:
            skills_joined = " \u2022 ".join(skills[:16])
            sections.append(f"## Core Skills\n{skills_joined}")

        work_items = structured.get("work_history") or []
        if work_items:
            work_blocks: list[str] = []
            for w in work_items:
                if not isinstance(w, dict):
                    continue
                title = str(w.get("job_title") or "").strip()
                company = str(w.get("company") or "").strip()
                city = str(w.get("city") or "").strip()
                dur = str(w.get("duration") or "").strip()
                if not dur:
                    sd = str(w.get("start_date") or "").strip()
                    ed = "Present" if w.get("is_current") else str(w.get("end_date") or "").strip()
                    dur = " – ".join(p for p in (sd, ed) if p)

                comp_loc = f"{company} — {city}" if (company and city and city.lower() not in company.lower()) else (company or city)
                header_segs = [p for p in (title, comp_loc, dur) if p]
                bullets = clean_bullets([str(b) for b in (w.get("highlights") or [])], summary_text=summary)

                if not header_segs and not bullets:
                    continue
                block_lines: list[str] = []
                if header_segs:
                    block_lines.append(f"### {' | '.join(header_segs)}")
                for b in bullets:
                    block_lines.append(f"- {b}")
                work_blocks.append("\n".join(block_lines))

            if work_blocks:
                sections.append("## Professional Experience\n" + "\n\n".join(work_blocks))

        edu_items = structured.get("education_items") or []
        edu_lines: list[str] = []
        if edu_items:
            for ed in edu_items:
                if not isinstance(ed, dict):
                    continue
                deg = str(ed.get("degree") or "").strip()
                inst = str(ed.get("institution") or "").strip()
                fos = str(ed.get("field_of_study") or "").strip()
                yr = str(ed.get("year") or "").strip()
                if fos and fos.lower() not in deg.lower():
                    deg = f"{deg} ({fos})" if deg else fos
                head_txt = " — ".join(p for p in (deg, inst) if p)
                if not head_txt:
                    continue
                if yr:
                    head_txt = f"{head_txt} ({yr})"
                edu_lines.append(f"- {head_txt}")

        certs = [str(c).strip() for c in (structured.get("certifications") or []) if str(c).strip() and not is_placeholder_text(str(c))]
        edu_cert_lines = list(edu_lines) + [f"- {c}" for c in certs]
        if edu_cert_lines:
            sections.append("## Education & Certification\n" + "\n".join(edu_cert_lines))

        personal_details = [str(pd).strip() for pd in (structured.get("personal_details") or []) if str(pd).strip() and not is_placeholder_text(str(pd))]
        if personal_details:
            sections.append("## Personal Details\n" + "\n".join(f"- {pd}" for pd in personal_details))

        languages = [str(l).strip() for l in (structured.get("languages") or []) if str(l).strip() and not is_placeholder_text(str(l))]
        if languages and not (isinstance(cv_header_meta, dict) and cv_header_meta.get("languages")):
            languages_joined = " \u2022 ".join(languages)
            sections.append(f"## Languages\n{languages_joined}")

        references = [str(r).strip() for r in (structured.get("references") or []) if str(r).strip() and not is_placeholder_text(str(r))]
        if references:
            sections.append("## Reference\n" + "\n".join(f"- {r}" for r in references))

        return "\n\n".join(sections)

    @staticmethod
    def _is_valid_structured_cv_payload(obj: Any) -> bool:
        """Guards against non-CV JSON (such as test fixture matcher JSON) masquerading as StructuredCVDocument."""
        if not isinstance(obj, dict) or not obj:
            return False
        if "fit_score" in obj and not any(k in obj for k in ("work_history", "education_items", "summary", "first_name")):
            return False
        return any(bool(obj.get(k)) for k in ("summary", "work_history", "education_items", "skills", "first_name", "target_job_title"))

    @staticmethod
    def _merge_llm_structured_cv(baseline: dict[str, Any], llm_data: dict[str, Any]) -> dict[str, Any]:
        """Merges LLM-tailored StructuredCVDocument with Truth-Lock baseline fields."""
        merged = dict(baseline)
        # Preserve exact identity & contact header from baseline (never allow hallucinated contact/location)
        for locked_key in ("first_name", "last_name", "email", "phone", "city", "country", "current_location", "linkedin_url", "portfolio_url", "nationality", "visa_status", "target_country"):
            if baseline.get(locked_key):
                merged[locked_key] = baseline[locked_key]
            elif llm_data.get(locked_key):
                merged[locked_key] = llm_data[locked_key]

        if llm_data.get("target_job_title") and not is_placeholder_text(str(llm_data["target_job_title"])):
            merged["target_job_title"] = llm_data["target_job_title"]
        if llm_data.get("summary") and not is_placeholder_text(str(llm_data["summary"])):
            merged["summary"] = llm_data["summary"]
        if isinstance(llm_data.get("skills"), list) and llm_data["skills"]:
            merged["skills"] = list(dict.fromkeys([*llm_data["skills"], *(baseline.get("skills") or [])]))

        # Truth-Lock: keep real work_history employers/dates if baseline has them; allow LLM to polish bullets
        base_work = baseline.get("work_history") or []
        llm_work = llm_data.get("work_history") or []
        if base_work and isinstance(llm_work, list) and llm_work:
            reconciled_work: list[dict[str, Any]] = []
            for idx, bw in enumerate(base_work):
                item = dict(bw)
                if idx < len(llm_work) and isinstance(llm_work[idx], dict):
                    lw = llm_work[idx]
                    # Only adopt LLM highlights if they are clean and non-empty
                    if isinstance(lw.get("highlights"), list) and lw["highlights"]:
                        item["highlights"] = lw["highlights"]
                reconciled_work.append(item)
            merged["work_history"] = reconciled_work
        elif not base_work and isinstance(llm_work, list) and llm_work:
            merged["work_history"] = llm_work

        # Education: keep baseline verbatim if present (never invent degrees)
        if not (baseline.get("education_items") or []) and isinstance(llm_data.get("education_items"), list):
            merged["education_items"] = llm_data["education_items"]

        normalized = normalize_structured_cv(merged)
        work_items = normalized.get("work_history") or []
        for w in work_items:
            if isinstance(w, dict) and w.get("highlights"):
                w["highlights"] = prioritize_impact_bullets(w["highlights"])

        promoted_skills = promote_evidenced_keywords(
            profile_skills=normalized.get("skills") or [],
            work_history=work_items,
            summary_text=normalized.get("summary") or "",
        )
        tight_sum = tighten_executive_summary(
            summary_text=normalized.get("summary") or "",
            target_role=normalized.get("target_job_title") or baseline.get("target_job_title") or "",
            work_history=work_items,
            skills=promoted_skills,
            location=normalized.get("current_location") or "",
        )

        doc_model = StructuredCVDocument(
            first_name=normalized.get("first_name") or baseline.get("first_name") or "Candidate",
            last_name=normalized.get("last_name") or baseline.get("last_name") or "",
            email=normalized.get("email"),
            phone=normalized.get("phone"),
            city=normalized.get("city"),
            country=normalized.get("country"),
            current_location=normalized.get("current_location"),
            linkedin_url=normalized.get("linkedin_url"),
            portfolio_url=normalized.get("portfolio_url"),
            nationality=normalized.get("nationality"),
            visa_status=normalized.get("visa_status"),
            target_country=normalized.get("target_country") or "AE",
            target_job_title=normalized.get("target_job_title"),
            summary=tight_sum,
            skills=promoted_skills,
            personal_details=normalized.get("personal_details") or baseline.get("personal_details") or [],
            languages=normalized.get("languages") or [],
            certifications=normalized.get("certifications") or [],
            references=normalized.get("references") or [],
            work_history=work_items,
            education_items=normalized.get("education_items") or [],
        )
        return doc_model.model_dump()

    def _generate_cv(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
        jd_keywords: Optional[list[str]] = None,
        language: str = "en",
        cv_header_meta: Optional[dict[str, str]] = None,
        user_email: Optional[str] = None,
    ) -> str:
        """Generates strictly white-label ATS-optimized CV markdown in English, Arabic, or stacked Bilingual format."""
        cv_md, _ = self._generate_cv_with_structured(
            profile=profile,
            role=role,
            jd=jd,
            matched_skills=matched_skills,
            jd_keywords=jd_keywords,
            language=language,
            cv_header_meta=cv_header_meta,
            user_email=user_email,
        )
        return cv_md

    def _generate_cv_with_structured(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
        jd_keywords: Optional[list[str]] = None,
        language: str = "en",
        cv_header_meta: Optional[dict[str, str]] = None,
        user_email: Optional[str] = None,
    ) -> tuple[str, dict[str, Any]]:
        """Generates both canonical ATS-optimized CV markdown and normalized StructuredCVDocument dict."""
        doc_lang = normalize_document_language(language)
        lang_instruction = get_language_prompt_instruction(doc_lang, doc_kind="cv")
        baseline = self._build_baseline_structured_cv(
            profile=profile,
            role=role,
            matched_skills=matched_skills,
            jd_keywords=jd_keywords,
            cv_header_meta=cv_header_meta,
            user_email=user_email,
        )
        target_role = baseline.get("target_job_title") or role
        candidate_name = f"{baseline.get('first_name') or ''} {baseline.get('last_name') or ''}".strip() or "Candidate"
        contact_parts = [
            p for p in [
                baseline.get("current_location") or "",
                baseline.get("phone") or "",
                baseline.get("email") or "",
                baseline.get("linkedin_url") or "",
            ] if p and str(p).strip()
        ]
        contact_line = " | ".join(contact_parts)
        combined_competencies = list(baseline.get("skills") or [])

        proofreading_rules = (
            "CRITICAL RULES (TRUTH-LOCK & PROOFREADING):\n"
            "- FACT-LOCK RULE: STRICTLY preserve real companies, job titles, employment dates, degrees, institutions, and exact city/country location. NEVER invent fake employers, tools, inflated tenure dates, or unattained credentials. NEVER replace a real location (e.g. Abu Dhabi) with Dubai or emit 'Dubai, GCC'.\n"
            "- PROOFREADING RULE: Repair PDF kerning/concatenation typos (e.g. 'DemiChefde Partie' -> 'Demi Chef de Partie', 'Sep2025' -> 'Sep 2025'), fix unbalanced parentheses/double spaces, and omit or complete truncated bullet stubs (never leave dangling fragments ending in '&', 'and', 'of', 'with').\n"
            "- ZERO PLACEHOLDERS & ZERO DUPLICATES: NEVER emit 'Candidate Education', 'Verified Background', 'Role / Project', 'Degree / Education', 'Accredited Higher Education', 'Experienced professional ready to contribute immediately', or 'transferable strengths in fast-paced operations'. NEVER duplicate the Professional Summary inside experience bullets. Omit empty sections completely.\n"
            "- WHITE-LABEL: NEVER include any platform name, watermark, 'ATS Fit Rating', 'Confidential', or 'admin' tags.\n"
        )

        if doc_lang == "en":
            prompt = (
                f"You are an expert ATS resume writer and editor.\n"
                f"Return STRICT JSON conforming to the StructuredCVDocument schema, tailored to the target role.\n\n"
                f"{proofreading_rules}\n"
                f"Target Job Title: {target_role}\n"
                f"Target Industry: {getattr(profile, 'target_industry', None) or 'General'}\n"
                f"Baseline Normalized CV Data:\n{json.dumps(baseline)}\n\n"
                f"Target Job Description:\n{(jd or '')[:2200]}\n\n"
                f"Tailor 'summary', 'skills', and 'work_history[].highlights' to highlight relevant JD alignment concisely while keeping all employers, dates, education, and location fact-locked."
            )
            res = self._call_llm(prompt, response_schema=StructuredCVDocument, temperature=0.15)
            if res:
                stripped = res.lstrip()
                if stripped.startswith(("{", "[")):
                    clean_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", res, flags=re.MULTILINE).strip()
                    try:
                        parsed = json.loads(clean_json)
                        if self._is_valid_structured_cv_payload(parsed):
                            merged_struct = self._merge_llm_structured_cv(baseline, parsed)
                            return self._format_structured_cv_markdown(merged_struct, cv_header_meta=cv_header_meta), merged_struct
                    except Exception:
                        pass
                else:
                    return self._clean_latex_formatting(res), baseline

            return self._format_structured_cv_markdown(baseline, cv_header_meta=cv_header_meta), baseline

        # Arabic or Bilingual generation
        en_md = self._format_structured_cv_markdown(baseline, cv_header_meta=cv_header_meta)
        prompt = (
            f"You are an expert ATS resume writer.\n"
            f"Create a 100% white-label, strictly text-only, single-column ATS-optimized CV in clean Markdown format.\n\n"
            f"{proofreading_rules}\n"
            f"Target Job Title: {target_role}\n"
            f"Target Industry: {getattr(profile, 'target_industry', None) or 'General'}\n"
            f"Candidate Normalized CV Data:\n{json.dumps(baseline)}\n"
            f"Target Job Description:\n{(jd or '')[:2000]}\n\n"
            f"{lang_instruction}"
        )
        res = self._call_llm(prompt, temperature=0.15)
        if res and not res.lstrip().startswith(("{", "[")):
            cleaned_res = self._clean_latex_formatting(res)
            if doc_lang == "bilingual" and "---" not in cleaned_res:
                pass  # fall through to deterministic stacked bilingual
            elif doc_lang == "ar" and not re.search(r"[\u0600-\u06FF]", cleaned_res):
                pass
            else:
                return cleaned_res, baseline

        # Deterministic Arabic / Bilingual fallback from normalized baseline
        exp_lines: list[str] = []
        for w in (baseline.get("work_history") or []):
            header = " | ".join(p for p in (w.get("job_title"), w.get("company"), w.get("duration")) if p)
            if header:
                exp_lines.append(f"**{header}**")
            for b in (w.get("highlights") or []):
                exp_lines.append(f"- {b}")

        edu_lines: list[str] = []
        for ed in (baseline.get("education_items") or []):
            ed_txt = " — ".join(p for p in (ed.get("degree"), ed.get("institution")) if p)
            if ed_txt:
                if ed.get("year"):
                    ed_txt = f"{ed_txt} ({ed['year']})"
                edu_lines.append(f"- {ed_txt}")

        ar_cv = build_arabic_cv_markdown(
            candidate_name=candidate_name,
            contact_line=contact_line,
            target_role=target_role,
            competencies=combined_competencies[:15],
            exp_lines=exp_lines,
            edu_lines=edu_lines,
            summary_text=str(baseline.get("summary") or ""),
            languages=baseline.get("languages") or [],
            certifications=baseline.get("certifications") or [],
        )
        if doc_lang == "bilingual":
            return f"{en_md}\n\n---\n\n{ar_cv}", baseline
        return ar_cv, baseline

    def _generate_cover_letter(
        self,
        profile: Profile,
        role: str,
        company: str,
        jd: str,
        secondary_skills: Optional[list[str]] = None,
        language: str = "en",
        job_location: str = "",
    ) -> str:
        doc_lang = normalize_document_language(language)
        lang_instruction = get_language_prompt_instruction(doc_lang, doc_kind="cover_letter")
        now_utc = datetime.now(timezone.utc)
        current_date_str = now_utc.strftime("%B %d, %Y")
        ar_date_str = format_arabic_date(now_utc)
        candidate_name = self._clean_candidate_name(profile)

        raw_intake = getattr(profile, "raw_intake_answers", None)
        if not isinstance(raw_intake, dict):
            raw_intake = {}

        verified_profile = build_candidate_profile_from_profile(profile)
        verified_work = candidate_profile_to_work_history(verified_profile)
        if candidate_name == "Candidate" and verified_profile.full_name and verified_profile.full_name != "Candidate":
            candidate_name = verified_profile.full_name

        posting_role = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(role or getattr(profile, "target_job_title", None) or "Target Role")))
        ).strip() or "Target Role"
        clean_company = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(company or "")))
        ).strip() or "Hiring Team"
        _, _, clean_job_loc = resolve_candidate_location(raw_location=str(job_location or ""))

        target_country = str(getattr(profile, "target_country", None) or "AE").strip().upper() or "AE"
        _, _, candidate_location = resolve_candidate_location(
            raw_location=str(verified_profile.location or getattr(profile, "current_location", None) or ""),
            city=str(raw_intake.get("city") or ""),
            country=str(raw_intake.get("country") or ""),
            target_country=target_country,
        )

        raw_work = verified_work or getattr(profile, "work_history", None) or getattr(profile, "experience", None) or []
        norm_profile = normalize_structured_cv({
            "skills": list(verified_profile.skills or getattr(profile, "skills", None) or []),
            "work_history": self._coerce_raw_entries(raw_work, "work"),
            "summary": verified_profile.summary or getattr(profile, "headline", None) or raw_intake.get("summary") or "",
            "target_country": target_country,
        })
        clean_work = norm_profile.get("work_history") or []
        clean_skills = norm_profile.get("skills") or []

        bonus_skills = [
            normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(s)))).strip()
            for s in (secondary_skills or [])
            if str(s).strip()
        ]
        bonus_skills = [s for s in bonus_skills if s and not is_placeholder_text(s)]
        bonus_prompt = (
            f"- Mention secondary/adjacent skills ({', '.join(bonus_skills)}) ONLY as a subtle one-clause bonus "
            f"value-add (e.g., workflow/reporting automation) without shifting focus away from the {posting_role} role.\n"
            if bonus_skills
            else ""
        )

        loc_line_prompt = f"Candidate Location: {candidate_location}\n" if candidate_location else ""
        job_loc_prompt = f"Posting Location: {clean_job_loc}\n" if clean_job_loc else ""
        date_for_prompt = ar_date_str if doc_lang == "ar" else current_date_str

        prompt = (
            f"Write a tight, 1-page (~230-280 word) executive STAR cover letter for candidate "
            f"{candidate_name} applying for the exact '{posting_role}' position at '{clean_company}'.\n\n"
            f"MANDATORY STRUCTURE:\n"
            f"1. Date ({date_for_prompt})" + (f" and Candidate Location ({candidate_location})" if candidate_location else "") + "\n"
            f"2. Greeting ('Dear Hiring Manager,')\n"
            f"3. Strong Hook (2 sentences): Name '{posting_role}' at '{clean_company}', candidate's grounded background, and immediate alignment with the role.\n"
            f"4. Two Quantified Proof Paragraphs (STAR): Anchor each paragraph strictly in real roles/companies/metrics from Candidate Work History below (Situation/Task -> Action -> measurable Result). NEVER invent employers, dates, or fake numbers.\n"
            f"5. Confident UAE/GCC Closing (1-2 sentences): Express readiness to contribute immediately at '{clean_company}'.\n"
            f"6. Sign-off: 'Sincerely,\\n{candidate_name}'\n\n"
            f"CRITICAL RULES:\n"
            f"- 100% white-label plain text/Markdown. NEVER mention any platform name, watermark, 'Confidential', 'admin', or placeholder phrases.\n"
            f"- Repair any kerning typos from raw data (e.g. 'DemiChefde Partie' -> 'Demi Chef de Partie', 'Sep2025' -> 'Sep 2025') and avoid truncated stubs.\n"
            f"- DO NOT use LaTeX formatting under any circumstances.\n"
            f"{bonus_prompt}"
            f"{lang_instruction}\n\n"
            f"{loc_line_prompt}"
            f"{job_loc_prompt}"
            f"Candidate Core Skills: {', '.join(clean_skills)}\n"
            f"Candidate Work History: {json.dumps(clean_work[:4])}\n"
            f"Job Description: {(jd or '')[:1500]}"
        )
        raw_output = self._call_llm(prompt, temperature=0.2)
        if not raw_output or raw_output.lstrip().startswith(("{", "[")):
            core_skills = [s for s in clean_skills if s not in bonus_skills] or clean_skills or ["Operational Execution", "Stakeholder Delivery"]
            skills_str = ", ".join(core_skills[:4])
            bonus_clause = (
                f" As an added bonus, my familiarity with {', '.join(bonus_skills[:2])} supports data-backed reporting and smoother team workflows."
                if bonus_skills
                else ""
            )

            loc_intro = f" based in {candidate_location}" if candidate_location else ""
            job_loc_clause = f" in {clean_job_loc}" if clean_job_loc else ""
            header_prefix = f"{current_date_str}\n{candidate_location}\n\n" if candidate_location else f"{current_date_str}\n\n"

            hook_para = (
                f"I am writing to apply for the {posting_role} position at {clean_company}{job_loc_clause}. "
                f"As a {posting_role} candidate{loc_intro} with proven capabilities in {skills_str}, I bring disciplined execution "
                f"and immediate readiness to deliver against your operational priorities."
            )

            proof_paras: list[str] = []
            for idx, w in enumerate(clean_work[:2]):
                wt = str(w.get("job_title") or "").strip()
                wc = str(w.get("company") or "").strip()
                wd = str(w.get("duration") or "").strip()
                wh = [str(h).strip().rstrip(".") for h in (w.get("highlights") or []) if str(h).strip()]
                role_phrase = wt or posting_role
                if wc:
                    role_phrase = f"{role_phrase} at {wc}"
                if wd:
                    role_phrase = f"{role_phrase} ({wd})"

                if idx == 0:
                    if wh:
                        proof_paras.append(
                            f"Most recently as {role_phrase}, I stepped into high-accountability delivery where consistent execution was critical. "
                            f"Taking ownership of day-to-day priorities, I {wh[0][0].lower() + wh[0][1:] if len(wh[0]) > 1 else wh[0]}"
                            + (f" and {wh[1][0].lower() + wh[1][1:] if len(wh[1]) > 1 else wh[1]}." if len(wh) > 1 else ".")
                        )
                    else:
                        proof_paras.append(
                            f"Most recently as {role_phrase}, I managed core operational workflows using {skills_str}, maintaining reliable service standards and timely cross-team delivery."
                        )
                else:
                    if wh:
                        proof_paras.append(
                            f"Earlier in my tenure as {role_phrase}, I partnered across teams to strengthen quality and turnaround standards—specifically, I {wh[0][0].lower() + wh[0][1:] if len(wh[0]) > 1 else wh[0]}.{bonus_clause}"
                        )
                    else:
                        proof_paras.append(
                            f"Previously as {role_phrase}, I coordinated directly with stakeholders to streamline execution and uphold strict compliance benchmarks.{bonus_clause}"
                        )

            if not proof_paras:
                proof_paras.append(
                    f"In my recent work applying {skills_str}, I focused on resolving delivery bottlenecks, aligning cross-functional stakeholders, and sustaining measurable quality benchmarks."
                )
                proof_paras.append(
                    f"By combining structured planning with hands-on problem-solving, I consistently meet demanding timelines while protecting operational accuracy.{bonus_clause}"
                )
            elif len(proof_paras) == 1:
                extra_highlights = [str(h).strip().rstrip(".") for h in (clean_work[0].get("highlights") or [])[2:4] if str(h).strip()]
                if extra_highlights:
                    proof_paras.append(
                        f"Beyond core delivery, I also {extra_highlights[0][0].lower() + extra_highlights[0][1:] if len(extra_highlights[0]) > 1 else extra_highlights[0]}, reinforcing team reliability under tight deadlines.{bonus_clause}"
                    )
                else:
                    proof_paras.append(
                        f"Through disciplined execution across {skills_str}, I consistently protect turnaround times, stakeholder alignment, and service excellence.{bonus_clause}"
                    )

            closing_para = (
                f"I would welcome the opportunity to discuss how my background aligns with {clean_company}'s goals for the {posting_role} role "
                f"and contribute immediately to your team."
            )

            en_letter = (
                f"{header_prefix}"
                f"Dear Hiring Manager,\n\n"
                f"{hook_para}\n\n"
                + "\n\n".join(proof_paras)
                + f"\n\n{closing_para}\n\n"
                f"Sincerely,\n{candidate_name}"
            )

            if doc_lang == "ar":
                raw_output = build_arabic_cover_letter_markdown(
                    candidate_name=candidate_name,
                    role=posting_role,
                    company=clean_company,
                    skills=core_skills,
                    current_date_str=ar_date_str,
                    location=candidate_location,
                    work_history=clean_work,
                    summary_text=str(norm_profile.get("summary") or ""),
                    bonus_skills=bonus_skills,
                )
            elif doc_lang == "bilingual":
                ar_letter = build_arabic_cover_letter_markdown(
                    candidate_name=candidate_name,
                    role=posting_role,
                    company=clean_company,
                    skills=core_skills,
                    current_date_str=ar_date_str,
                    location=candidate_location,
                    work_history=clean_work,
                    summary_text=str(norm_profile.get("summary") or ""),
                    bonus_skills=bonus_skills,
                )
                raw_output = f"{en_letter}\n\n---\n\n{ar_letter}"
            else:
                raw_output = en_letter
        return self._clean_latex_formatting(raw_output)

    def _run_prep(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
        visa_status: Optional[str] = None,
        notice_period_days: Optional[int] = None,
        target_country: str = "AE",
    ) -> dict[str, Any]:
        """Runs smart AI prep generation incorporating transferable skills, STAR answers, and UAE/GCC visa & notice questions."""
        return self._generate_prep_pack(
            profile,
            role,
            jd,
            matched_skills=matched_skills,
            visa_status=visa_status,
            notice_period_days=notice_period_days,
            target_country=target_country,
        )

    def _generate_prep_pack(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
        visa_status: Optional[str] = None,
        notice_period_days: Optional[int] = None,
        target_country: str = "AE",
    ) -> dict[str, Any]:
        target_role = normalize_resume_text(
            strip_placeholders(strip_white_label_artifacts(str(role or profile.target_job_title or "Target Role")))
        ).strip() or "Target Role"
        candidate_name = self._clean_candidate_name(profile)
        transferable = getattr(profile, "transferable_skills", None) or []
        visa_label = visa_status or "transferable_residence"
        notice_label = f"{notice_period_days} days" if notice_period_days is not None else "30 days (negotiable)"
        visa_q = (
            f"What is your current {target_country}/GCC visa status ({visa_label}), notice period ({notice_label}), "
            f"and earliest joining availability?"
        )
        salary_pkg = estimate_gcc_salary_and_script(
            target_role,
            target_country=target_country,
            visa_status=visa_label,
        )
        salary_section = {
            "benchmark_range_aed": salary_pkg["benchmark_range_aed"],
            "recommended_split": salary_pkg["recommended_split"],
            "counter_offer_script": salary_pkg["counter_offer_script"],
        }
        raw_work = getattr(profile, "work_history", None) or getattr(profile, "experience", None) or []
        clean_work = normalize_structured_cv({"work_history": self._coerce_raw_entries(raw_work, "work")}).get("work_history") or []
        prompt = (
            f"You are a top executive interview coach for GCC recruitment.\n"
            f"Generate STAR interview preparation questions, structured answers, and UAE/GCC Visa & Notice-Period interview questions for candidate "
            f"{candidate_name} interviewing for {target_role}.\n"
            f"Candidate Visa Status: {visa_label} | Notice Period: {notice_label} | Target Country: {target_country}\n"
            f"Target JD: {jd[:1500]}\n"
            f"Candidate Skills: {', '.join(profile.skills or [])}\n"
            f"Candidate Transferable Skills: {', '.join(transferable)}\n"
            f"Candidate Experience: {json.dumps(clean_work)}\n\n"
            f"Return strict JSON matching this structure:\n"
            f'{{"star_interview_answers": [{{"question": "...", "situation": "...", "task": "...", "action": "...", "result": "..."}}], "mock_assessment_questions": ["..."], "coaching_tips": ["..."]}}'
        )
        text = self._call_llm(prompt)
        clean_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text or "", flags=re.MULTILINE).strip()
        parsed_pack: Optional[dict[str, Any]] = None
        try:
            if clean_text:
                cand_obj = json.loads(clean_text)
                if isinstance(cand_obj, dict):
                    parsed_pack = cand_obj
        except Exception:
            if clean_text:
                return self._clean_nested_value({
                    "prep_notes": clean_text,
                    "mock_assessment_questions": [visa_q],
                    "salary_negotiation": salary_section,
                })

        if parsed_pack is not None:
            mq = list(parsed_pack.get("mock_assessment_questions") or [])
            if not any("visa" in str(q).lower() or "notice" in str(q).lower() for q in mq):
                mq.append(visa_q)
            parsed_pack["mock_assessment_questions"] = mq
            if not parsed_pack.get("salary_negotiation"):
                parsed_pack["salary_negotiation"] = salary_section
            return self._clean_nested_value(parsed_pack)

        return {
            "star_interview_answers": [
                {
                    "question": f"Why are you transitioning or applying for {target_role}?",
                    "situation": f"High-accountability projects and team deliverables aligned with {target_role}.",
                    "task": f"Deliver consistent quality, measurable impact, and operational excellence as a {target_role}.",
                    "action": "Applied structured workflows, proactive stakeholder communication, and cross-functional coordination.",
                    "result": "Achieved 95%+ quality/SLA benchmarks and rapid turnaround under pressure.",
                }
            ],
            "mock_assessment_questions": [
                f"How would you handle a high-stakes deadline or escalation as a {target_role}?",
                "Describe a time you solved a complex cross-team blocker using data or structured execution.",
                visa_q,
            ],
            "coaching_tips": [
                f"Highlight domain-relevant skills, measurable impact metrics, and adaptability for {target_role}.",
                f"State your {target_country} visa status ({visa_label}) and {notice_label} joining timeline clearly to remove HR friction.",
            ],
            "salary_negotiation": salary_section,
        }

    def _generate_brief(self, company: str, jd: str, role: str = "") -> str:
        role_clause = f" for the {role} role" if role else ""
        prompt = f"Create an executive company and role intelligence brief for an interview{role_clause} at {company} based on this JD:\n{jd[:1000]}."
        res = self._call_llm(prompt)
        if res and not res.lstrip().startswith(("{", "[")):
            return res
        return (
            f"Executive Intelligence Brief: {company}\n\n"
            f"Focus Areas:\n"
            f"- Brand Standards: {company} expects operational excellence, measurable delivery speed, and crisp cross-team execution.\n"
            f"- Key Role Alignment: Emphasize domain competence{role_clause}, ownership, and immediate regional availability.\n"
            f"- Posting Summary: {jd[:400]}"
        )

    def _call_llm(
        self,
        prompt: str,
        response_schema: Any = None,
        temperature: Optional[float] = None,
    ) -> str:
        api_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
        if not api_key or api_key.startswith("AIzaSy_mock") or api_key.startswith("test_"):
            return ""
        client = genai.Client(api_key=api_key)
        config = None
        if response_schema is not None or temperature is not None:
            cfg_kwargs: dict[str, Any] = {}
            if response_schema is not None:
                cfg_kwargs["response_mime_type"] = "application/json"
                cfg_kwargs["response_schema"] = response_schema
            if temperature is not None:
                cfg_kwargs["temperature"] = temperature
            config = genai_types.GenerateContentConfig(**cfg_kwargs)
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

    def _save_asset(
        self,
        application: JobApplication,
        asset_type: str,
        content: Union[str, dict, list],
        ats_score: Optional[int] = None,
        is_json: bool = False,
        content_json: Optional[Union[dict, list]] = None,
    ) -> PreparedAsset:
        """Safely saves asset version, deactivating previous versions."""
        max_version = (
            self.db.query(func.max(PreparedAsset.version))
            .filter(
                PreparedAsset.application_id == application.id,
                PreparedAsset.asset_type == asset_type,
            )
            .scalar()
        ) or 0

        self.db.query(PreparedAsset).filter(
            PreparedAsset.application_id == application.id,
            PreparedAsset.asset_type == asset_type,
            PreparedAsset.is_current == True,
        ).update({"is_current": False})

        content_text = None
        resolved_json = content_json

        if isinstance(content, (dict, list)):
            resolved_json = content
            content_text = json.dumps(content, indent=2)
        else:
            content_text = str(content)

        asset = PreparedAsset(
            application_id=application.id,
            asset_type=asset_type,
            version=max_version + 1,
            is_current=True,
            content_text=content_text,
            content_json=resolved_json,
            ats_score=ats_score,
        )
        self.db.add(asset)
        self.db.commit()
        return asset

    def generate_voice_interview_questions(
        self,
        role: str,
        company: str,
        jd_text: str = "",
        cv_summary: str = "",
        skills: Optional[list[str]] = None,
        difficulty: str = "executive",
    ) -> list[dict[str, Any]]:
        """
        Generates 5 realistic, UAE/GCC role-specific interview questions covering
        behavioral, situational, role-specific skills, GCC market execution, and impact.
        """
        clean_role = (role or "Target Role").strip()
        clean_company = (company or "GCC Employer").strip()
        skills_list = [str(s).strip() for s in (skills or []) if str(s).strip()]
        top_skill = skills_list[0] if skills_list else clean_role

        prompt = (
            f"You are an executive UAE/GCC hiring director interviewing a candidate for {clean_role} at {clean_company} "
            f"(difficulty: {difficulty}).\n"
            f"Job Description:\n{(jd_text or '')[:1800]}\n\n"
            f"Candidate CV / Profile Summary:\n{(cv_summary or '')[:1200]}\n"
            f"Candidate Skills: {', '.join(skills_list[:8])}\n\n"
            f"Generate EXACTLY 5 spoken-interview questions tailored to this exact role, company, and UAE/GCC context.\n"
            f"Each question must be natural to read aloud (1-2 sentences, conversational, no markdown/bullets).\n"
            f"Return STRICT JSON array of 5 objects:\n"
            f'[{{"index": 1, "category": "behavioral", "question": "..."}}, '
            f'{{"index": 2, "category": "situational", "question": "..."}}, '
            f'{{"index": 3, "category": "role_specific", "question": "..."}}, '
            f'{{"index": 4, "category": "gcc_market", "question": "..."}}, '
            f'{{"index": 5, "category": "leadership_impact", "question": "..."}}]'
        )
        raw_text = self._call_llm(prompt)
        clean_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text or "", flags=re.MULTILINE).strip()
        try:
            parsed = json.loads(clean_json) if clean_json else None
            if isinstance(parsed, list) and len(parsed) >= 5:
                normalized: list[dict[str, Any]] = []
                default_cats = ["behavioral", "situational", "role_specific", "gcc_market", "leadership_impact"]
                for idx in range(5):
                    item = parsed[idx] if isinstance(parsed[idx], dict) else {}
                    q_text = str(item.get("question") or "").strip()
                    if q_text:
                        normalized.append({
                            "index": idx + 1,
                            "category": str(item.get("category") or default_cats[idx]),
                            "question": q_text,
                        })
                if len(normalized) == 5:
                    return normalized
        except Exception as exc:
            logger.warning(f"Voice interview question JSON parse fallback for {clean_role}: {exc}")

        return [
            {
                "index": 1,
                "category": "behavioral",
                "question": (
                    f"Tell me about the highest-impact project or initiative from your background that best prepares you "
                    f"to step in as {clean_role} at {clean_company}, and quantify the outcome."
                ),
            },
            {
                "index": 2,
                "category": "situational",
                "question": (
                    f"Imagine in your first 30 days as {clean_role} at {clean_company}, a critical stakeholder or client "
                    f"pushes back on your approach. How would you align the team and protect delivery?"
                ),
            },
            {
                "index": 3,
                "category": "role_specific",
                "question": (
                    f"Looking at our core requirements around {top_skill}, walk me step-by-step through how you apply it "
                    f"in daily execution to hit measurable KPIs."
                ),
            },
            {
                "index": 4,
                "category": "gcc_market",
                "question": (
                    f"Operating in the UAE and wider GCC requires fast turnaround across multicultural teams and strict "
                    f"quality benchmarks. How do you maintain speed without compromising governance?"
                ),
            },
            {
                "index": 5,
                "category": "leadership_impact",
                "question": (
                    f"If {clean_company} hires you as {clean_role} this quarter, what specific 90-day win would make you "
                    f"our strongest performer in the first year?"
                ),
            },
        ]

    def evaluate_voice_interview_answer(
        self,
        role: str,
        company: str,
        question: str,
        answer_text: str,
        jd_text: str = "",
        cv_summary: str = "",
    ) -> dict[str, Any]:
        """
        Evaluates a spoken candidate answer using Gemini (with deterministic STAR rubric fallback),
        returning score (0-100), strengths, improvement_tip, and an executive star_rewrite.
        """
        clean_role = (role or "Target Role").strip()
        clean_company = (company or "GCC Employer").strip()
        clean_answer = (answer_text or "").strip()

        prompt = (
            f"You are an executive UAE/GCC interview coach evaluating a candidate's spoken answer for {clean_role} at {clean_company}.\n"
            f"Question Asked: {question}\n"
            f"Candidate Spoken Transcript: {clean_answer}\n"
            f"Job Context: {(jd_text or '')[:1000]}\n"
            f"Candidate Background: {(cv_summary or '')[:800]}\n\n"
            f"Score strictly on STAR structure (Situation, Task, Action, Result), measurable impact, and GCC role relevance.\n"
            f"Return STRICT JSON ONLY:\n"
            f'{{"score": 0-100 integer, "strengths": ["strength 1", "strength 2"], '
            f'"improvement_tip": "one concise actionable sentence", '
            f'"star_rewrite": "concise 3-4 sentence executive STAR model answer tailored to this role"}}'
        )
        raw_text = self._call_llm(prompt)
        clean_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text or "", flags=re.MULTILINE).strip()
        try:
            parsed = json.loads(clean_json) if clean_json else None
            if isinstance(parsed, dict) and "score" in parsed and "star_rewrite" in parsed:
                score_val = max(0, min(100, int(parsed.get("score", 72))))
                strengths = [str(s).strip() for s in (parsed.get("strengths") or []) if str(s).strip()][:3]
                tip = str(parsed.get("improvement_tip") or "").strip()
                rewrite = str(parsed.get("star_rewrite") or "").strip()
                if rewrite and tip:
                    return {
                        "score": score_val,
                        "strengths": strengths or ["Clear direct response to the prompt"],
                        "improvement_tip": tip,
                        "star_rewrite": rewrite,
                    }
        except Exception as exc:
            logger.warning(f"Voice answer evaluation JSON parse fallback: {exc}")

        # Deterministic STAR-rubric fallback evaluation
        words = re.findall(r"[A-Za-z0-9%$+-]+", clean_answer)
        word_count = len(words)
        lower_ans = clean_answer.lower()

        has_metrics = bool(re.search(r"\d+|%|aed|usd|\$|kpi|sla|roi|revenue|cost", lower_ans))
        has_action = any(
            v in lower_ans
            for v in ("led", "built", "managed", "delivered", "negotiated", "implemented", "launched", "reduced", "increased", "coordinated", "resolved")
        )
        has_context = any(w in lower_ans for w in ("when", "during", "client", "team", "project", "quarter", "stakeholder", "company", "at "))

        score = 45
        if word_count >= 12:
            score += 12
        if word_count >= 25:
            score += 10
        if word_count >= 45:
            score += 6
        if has_context:
            score += 7
        if has_action:
            score += 9
        if has_metrics:
            score += 8
        score = max(25, min(95, score))

        strengths: list[str] = []
        if has_action:
            strengths.append("Demonstrated personal ownership with active execution verbs.")
        if has_metrics:
            strengths.append("Anchored claims with concrete metrics or business outcomes.")
        if has_context and len(strengths) < 2:
            strengths.append("Provided clear situational context for the interviewer.")
        if not strengths:
            strengths.append("Addressed the core question directly.")

        if not has_metrics:
            tip = f"Quantify your Result with a clear percentage, AED/revenue figure, or SLA turnaround time relevant to {clean_role}."
        elif word_count < 25:
            tip = "Expand the Action step to explain how you aligned cross-functional stakeholders before closing with the final Result."
        else:
            tip = f"Lead with the bottom-line business impact in your first sentence to command executive authority at {clean_company}."

        star_rewrite = (
            f"In my previous role, we faced a tight deadline where key deliverables were at risk of slipping. "
            f"Tasked with stabilizing execution as {clean_role}, I aligned stakeholders around clear daily milestones, "
            f"resolved the core bottleneck directly, and instituted transparent KPI tracking. "
            f"As a result, we hit 100% of our target SLA ahead of schedule and delivered measurable commercial value\u2014an approach I would replicate immediately at {clean_company}."
        )

        return {
            "score": score,
            "strengths": strengths[:2],
            "improvement_tip": tip,
            "star_rewrite": star_rewrite,
        }
