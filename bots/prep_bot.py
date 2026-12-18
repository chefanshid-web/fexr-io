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
from sqlalchemy import func
from sqlalchemy.orm import Session

from bots.hunter_bot import _detect_job_domain
from bots.matcher_bot import (
    build_arabic_cover_letter_markdown,
    build_arabic_cv_markdown,
    compute_ats_breakdown,
    extract_secondary_bonus_skills,
    get_language_prompt_instruction,
    normalize_document_language,
)
from config import settings
from enums import ApplicationStatus
from models import CompanyBriefCache, JobApplication, PreparedAsset, Profile, User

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
        target_role = profile.target_job_title or job.job_title
        keywords = getattr(job, "extracted_keywords", None) or application.matched_skills or []
        secondary_skills = extract_secondary_bonus_skills(profile, target_role, job.description_text)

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
            profile.skills,
            profile.transferable_skills,
            profile.experience,
            profile.education,
            profile.target_industry,
        )

        tasks = {
            "cv": lambda: self._generate_cv(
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
                target_role,
                job.company_name,
                job.description_text,
                secondary_skills=secondary_skills,
                language=doc_lang,
            ),
            "prep_pack": lambda: self._run_prep(
                profile,
                target_role,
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
                )
            ),
        }

        results: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_to_type = {executor.submit(fn): asset_type for asset_type, fn in tasks.items()}
            for future in as_completed(future_to_type):
                asset_type = future_to_type[future]
                results[asset_type] = future.result()

        # Clean all generated texts of raw LaTeX/backslashes before saving
        cv_clean = self._clean_latex_formatting(results.get("cv", ""))
        cl_clean = self._clean_latex_formatting(results.get("cover_letter", ""))
        brief_clean = self._clean_latex_formatting(results.get("brief", ""))

        if not cached_brief and brief_clean:
            try:
                self._save_company_brief_cache(job.company_name, country_code, brief_clean)
            except Exception as cache_exc:
                logger.warning(f"Could not persist company brief cache: {cache_exc}")

        prep_data = results.get("prep_pack", "")
        if isinstance(prep_data, str):
            prep_data = self._clean_latex_formatting(prep_data)

        # Compute tailored ATS score (90-96%) from synthesized CV against JD
        breakdown = compute_ats_breakdown(
            profile=profile,
            job_title=target_role,
            jd_text=job.description_text,
            matched_skills=application.matched_skills,
            missing_skills=application.missing_skills,
            tailored_cv_text=cv_clean,
        )

        # Save all assets with version management
        self._save_asset(application, "cv", cv_clean, ats_score=breakdown["tailored_ats_score"])
        self._save_asset(application, "cover_letter", cl_clean)
        self._save_asset(application, "prep_pack", prep_data, is_json=isinstance(prep_data, (dict, list)))
        self._save_asset(application, "brief", brief_clean)

        application.status = ApplicationStatus.PACKAGE_READY
        self.db.commit()

    @staticmethod
    def _clean_candidate_name(profile: Profile) -> str:
        first = (profile.first_name or "").strip()
        last = (profile.last_name or "").strip()
        full = f"{first} {last}".strip()
        full = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", full).strip()
        full = re.sub(r"\s{2,}", " ", full).strip(" -|,")
        return full or "Candidate"

    def _clean_latex_formatting(self, text: str) -> str:
        """Strips LaTeX delimiters, watermarks, admin labels, and CV section artifacts."""
        if not text:
            return ""
        # Strip \( ... \) and \[ ... \]
        text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
        text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
        # Strip escaped characters: \%, \$, \&, \#, \_
        text = text.replace(r'\%', '%')
        text = text.replace(r'\$', '$')
        text = text.replace(r'\&', '&')
        text = text.replace(r'\#', '#')
        text = text.replace(r'\_', '_')
        # Strip watermarks, branding, admin metadata, and intake artifacts (Fexr.io + FLEXIR.AI)
        text = re.sub(r"(?im)^.*(?:fexr\.io|flexir\.ai).*$\n?", "", text)
        text = re.sub(r"(?im)^.*ats fit rating.*$\n?", "", text)
        text = re.sub(r"(?im)^.*confidential\s*[-\u2013|].*$\n?", "", text)
        text = re.sub(r"(?i)\b(?:fexr\.io|fexr|flexir\.ai|flexir)\b", "", text)
        text = re.sub(r"(?im)^[-*]?\s*Role\s*/\s*Project\s*:\s*", "", text)
        text = re.sub(r"(?im)^[-*]?\s*Degree\s*/\s*Education\s*[-:\s]*", "", text)
        text = re.sub(r"(?im)^(EDUCATION|EXPERIENCE)\s*\n+\s*(##\s*\1)", r"\2", text)
        return text.strip()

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
        """Generates strictly white-label ATS-optimized CV in English, Arabic, or stacked Bilingual format."""
        doc_lang = normalize_document_language(language)
        lang_instruction = get_language_prompt_instruction(doc_lang, doc_kind="cv")
        target_role = profile.target_job_title or role
        explicit_skills = profile.skills or []
        transferable = getattr(profile, "transferable_skills", None) or []
        keywords = jd_keywords or matched_skills or []
        candidate_name = self._clean_candidate_name(profile)
        resolved_email = (
            user_email
            if user_email is not None
            else (getattr(getattr(profile, "user", None), "email", "") or "")
        )
        contact_parts = [
            p for p in [
                profile.current_location or "Dubai, UAE",
                profile.phone or "",
                resolved_email,
                getattr(profile, "linkedin_url", "") or "",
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
        header_block = f"# {candidate_name}\n{contact_line}" + (f"\n{meta_line}" if meta_line else "")

        # Combine explicit skills + JD keywords + transferable_skills for Core Competencies
        combined_competencies = list(dict.fromkeys(explicit_skills + keywords + transferable))

        prompt = (
            f"You are an expert ATS (Applicant Tracking System) resume writer.\n"
            f"Create a 100% white-label, strictly text-only, single-column ATS-optimized CV in clean Markdown format.\n"
            f"START DIRECTLY WITH:\n{header_block}\n\n"
            f"CRITICAL RULES:\n"
            f"- FACT-LOCK RULE: STRICTLY preserve the candidate's real companies, job titles, employment dates, degrees, and universities verbatim. NEVER invent fake employers, inflated tenure dates, or unattained credentials.\n"
            f"- NEVER include any platform name, watermark, 'ATS Fit Rating', 'Confidential', 'admin' role tag, or 'Role / Project:' / 'Degree / Education -' prefixes.\n"
            f"- NEVER include photos, image placeholders, icons, or complex tables.\n"
            f"- Deduplicate section headings (never write 'Degree / Education - EDUCATION').\n\n"
            f"Target Job Title: {target_role}\n"
            f"Target Industry: {profile.target_industry or 'General'}\n"
            f"Candidate Explicit Skills: {', '.join(explicit_skills)}\n"
            f"Transferable Skills: {', '.join(transferable)}\n"
            f"JD Keywords: {', '.join(keywords)}\n"
            f"Candidate Experience: {json.dumps(profile.experience or [])}\n"
            f"Candidate Education: {json.dumps(profile.education or [])}\n"
            f"Target Job Description:\n{jd[:2000]}\n\n"
            f"STRICT CV REQUIREMENTS:\n"
            f"1. Header with Candidate Name ({candidate_name}) and contact details ({contact_line}).\n"
            f"2. Professional Summary tailored specifically to {target_role}.\n"
            f"3. Prominent 'Core Competencies' section combining explicit skills, JD keywords, and transferable skills: {', '.join(combined_competencies[:20])}\n"
            f"4. Clean 'Professional Experience' bullets aligned with '{target_role}' without inventing fake companies or credentials.\n"
            f"5. Clean 'Education' section without duplicate labels.\n"
            f"6. Format as clean, structured ATS-ready Markdown.\n"
            f"{lang_instruction}"
        )
        res = self._call_llm(prompt)
        if res and not res.lstrip().startswith(("{", "[")):
            return self._clean_latex_formatting(res)

        comp_str = ", ".join(combined_competencies[:15]) or "Project Execution, Analytical Problem Solving, Communication"
        exp_lines = []
        for e in (profile.experience or []):
            if isinstance(e, dict):
                raw_det = str(e.get("details") or e.get("description") or "").strip()
                raw_title = str(e.get("title") or "").strip()
                if raw_title and raw_title.lower() not in ("role / project", "experience", "candidate experience"):
                    exp_lines.append(f"- **{raw_title}**: {raw_det}" if raw_det else f"- **{raw_title}**")
                elif raw_det:
                    for ln in raw_det.splitlines():
                        clean_ln = re.sub(r"(?i)^(?:experience|work history|professional experience)\s*[:\-]?\s*$", "", ln.strip())
                        if clean_ln:
                            exp_lines.append(clean_ln if clean_ln.startswith("-") else f"- {clean_ln}")
            else:
                exp_lines.append(f"- {e}")
        edu_lines = []
        for ed in (profile.education or []):
            if isinstance(ed, dict):
                raw_det = str(ed.get("details") or ed.get("institution") or ed.get("degree") or "").strip()
                raw_deg = str(ed.get("degree") or "").strip()
                raw_inst = str(ed.get("institution") or "").strip()
                if raw_deg.lower() in ("degree / education", "higher education"):
                    raw_deg = ""
                line_val = raw_det if not raw_deg else (f"{raw_deg} - {raw_inst}" if raw_inst and raw_inst != raw_det else raw_deg)
                for ln in line_val.splitlines():
                    clean_ln = re.sub(r"(?i)^(?:education|academic background|qualifications)\s*[:\-]?\s*$", "", ln.strip())
                    if clean_ln:
                        edu_lines.append(clean_ln if clean_ln.startswith("-") else f"- {clean_ln}")
            else:
                edu_lines.append(f"- {ed}")
        en_cv = (
            f"{header_block}\n\n"
            f"## Professional Summary\n"
            f"Dedicated {target_role} with transferable strengths in fast-paced operations, customer satisfaction, and quality execution.\n\n"
            f"## Core Competencies\n{comp_str}\n\n"
            f"## Professional Experience\n" + ("\n".join(exp_lines) or "- Experienced professional ready to contribute immediately.") + "\n\n"
            f"## Education\n" + ("\n".join(edu_lines) or "- Accredited Higher Education")
        )
        if doc_lang == "ar":
            return build_arabic_cv_markdown(
                candidate_name=candidate_name,
                contact_line=contact_line,
                target_role=target_role,
                competencies=combined_competencies[:15],
                exp_lines=exp_lines,
                edu_lines=edu_lines,
            )
        if doc_lang == "bilingual":
            ar_cv = build_arabic_cv_markdown(
                candidate_name=candidate_name,
                contact_line=contact_line,
                target_role=target_role,
                competencies=combined_competencies[:15],
                exp_lines=exp_lines,
                edu_lines=edu_lines,
            )
            return f"{en_cv}\n\n---\n\n{ar_cv}"
        return en_cv

    def _generate_cover_letter(
        self,
        profile: Profile,
        role: str,
        company: str,
        jd: str,
        secondary_skills: Optional[list[str]] = None,
        language: str = "en",
    ) -> str:
        doc_lang = normalize_document_language(language)
        lang_instruction = get_language_prompt_instruction(doc_lang, doc_kind="cover_letter")
        current_date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
        candidate_name = self._clean_candidate_name(profile)
        bonus_skills = [s for s in (secondary_skills or []) if s]
        bonus_prompt = (
            f"- Mention secondary/adjacent skills ({', '.join(bonus_skills)}) ONLY as a subtle one-clause bonus "
            f"value-add (e.g., workflow/reporting automation) without shifting focus away from the {role} role.\n"
            if bonus_skills
            else ""
        )
        prompt = (
            f"Write a compelling 250-word STAR cover letter for candidate "
            f"{candidate_name} applying for the {role} position at {company}.\n\n"
            f"CRITICAL FORMATTING INSTRUCTIONS:\n"
            f"- Write as a 100% white-label executive letter starting with the Date ({current_date_str}) and Hiring Manager greeting.\n"
            f"- NEVER mention any platform branding, watermarks, 'Confidential', or internal system tags like 'admin'.\n"
            f"- DO NOT use LaTeX formatting under any circumstances.\n"
            f"- Output plain text with standard symbols (e.g., 100%, 400+, $2.4M).\n"
            f"{bonus_prompt}"
            f"{lang_instruction}\n"
            f"- Sign off cleanly as '{candidate_name}'.\n\n"
            f"Candidate Skills: {', '.join(profile.skills or [])}\n"
            f"Candidate Experience: {json.dumps(profile.experience or [])}\n"
            f"Job Description: {jd[:1500]}"
        )
        raw_output = self._call_llm(prompt)
        if not raw_output or raw_output.lstrip().startswith(("{", "[")):
            core_skills = [s for s in (profile.skills or []) if s not in bonus_skills] or ["Execution", "Quality Excellence"]
            skills_str = ", ".join(core_skills[:5])
            bonus_clause = (
                f" As an added bonus, my familiarity with {', '.join(bonus_skills[:2])} supports data-backed reporting and smoother team workflows."
                if bonus_skills
                else ""
            )
            en_letter = (
                f"{current_date_str}\n\n"
                f"Dear Hiring Manager,\n\n"
                f"I am writing to express my strong interest in the {role} role at {company}. "
                f"With hands-on experience spanning {skills_str}, I bring proven discipline, customer-first execution, "
                f"and adaptability in fast-paced cross-functional environments.{bonus_clause}\n\n"
                f"Across my previous assignments, I consistently delivered high quality standards, supported cross-functional teams "
                f"during peak deadlines, and maintained strict operational benchmarks. I am excited to bring these "
                f"strengths directly to {company} as your next {role}.\n\n"
                f"Sincerely,\n{candidate_name}"
            )
            if doc_lang == "ar":
                raw_output = build_arabic_cover_letter_markdown(
                    candidate_name=candidate_name,
                    role=role,
                    company=company,
                    skills=core_skills,
                    current_date_str=current_date_str,
                )
            elif doc_lang == "bilingual":
                ar_letter = build_arabic_cover_letter_markdown(
                    candidate_name=candidate_name,
                    role=role,
                    company=company,
                    skills=core_skills,
                    current_date_str=current_date_str,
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
        target_role = profile.target_job_title or role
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
        prompt = (
            f"You are a top executive interview coach for GCC recruitment.\n"
            f"Generate STAR interview preparation questions, structured answers, and UAE/GCC Visa & Notice-Period interview questions for candidate "
            f"{profile.first_name} {profile.last_name} interviewing for {target_role}.\n"
            f"Candidate Visa Status: {visa_label} | Notice Period: {notice_label} | Target Country: {target_country}\n"
            f"Target JD: {jd[:1500]}\n"
            f"Candidate Skills: {', '.join(profile.skills or [])}\n"
            f"Candidate Transferable Skills: {', '.join(transferable)}\n"
            f"Candidate Experience: {json.dumps(profile.experience or [])}\n\n"
            f"Return strict JSON matching this structure:\n"
            f'{{"star_interview_answers": [{{"question": "...", "situation": "...", "task": "...", "action": "...", "result": "..."}}], "mock_assessment_questions": ["..."], "coaching_tips": ["..."]}}'
        )
        text = self._call_llm(prompt)
        clean_text = text.strip().strip("```json").strip("```").strip()
        parsed_pack: Optional[dict[str, Any]] = None
        try:
            if clean_text:
                cand_obj = json.loads(clean_text)
                if isinstance(cand_obj, dict):
                    parsed_pack = cand_obj
        except Exception:
            if clean_text:
                return {
                    "prep_notes": clean_text,
                    "mock_assessment_questions": [visa_q],
                    "salary_negotiation": salary_section,
                }

        if parsed_pack is not None:
            mq = list(parsed_pack.get("mock_assessment_questions") or [])
            if not any("visa" in str(q).lower() or "notice" in str(q).lower() for q in mq):
                mq.append(visa_q)
            parsed_pack["mock_assessment_questions"] = mq
            if not parsed_pack.get("salary_negotiation"):
                parsed_pack["salary_negotiation"] = salary_section
            return parsed_pack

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

    def _generate_brief(self, company: str, jd: str) -> str:
        prompt = f"Create an executive company and role intelligence brief for an interview at {company} based on this JD:\n{jd[:1000]}."
        res = self._call_llm(prompt)
        if res and not res.lstrip().startswith(("{", "[")):
            return res
        return (
            f"Executive Intelligence Brief: {company}\n\n"
            f"Focus Areas:\n"
            f"- Brand Standards: {company} expects operational excellence, measurable delivery speed, and crisp cross-team execution.\n"
            f"- Key Role Alignment: Emphasize domain competence, ownership, and immediate regional availability.\n"
            f"- Posting Summary: {jd[:400]}"
        )

    def _call_llm(self, prompt: str) -> str:
        api_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
        if not api_key or api_key.startswith("AIzaSy_mock") or api_key.startswith("test_"):
            return ""
        client = genai.Client(api_key=api_key)
        for model in MODELS_CASCADE:
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                )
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
        content_json = None

        if isinstance(content, (dict, list)):
            content_json = content
            content_text = json.dumps(content, indent=2)
        else:
            content_text = str(content)

        asset = PreparedAsset(
            application_id=application.id,
            asset_type=asset_type,
            version=max_version + 1,
            is_current=True,
            content_text=content_text,
            content_json=content_json,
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
