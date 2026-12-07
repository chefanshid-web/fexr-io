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

from datetime import datetime, timezone
import re

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
import time
from typing import Any, Optional, Union

from google import genai
from sqlalchemy import func
from sqlalchemy.orm import Session

from bots.matcher_bot import compute_ats_breakdown, extract_secondary_bonus_skills
from config import settings
from enums import ApplicationStatus
from models import JobApplication, PreparedAsset, Profile, User

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash"
MODELS_CASCADE = ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash"]


class PrepBot:
    """Generates complete candidate application asset package."""

    def __init__(self, db: Session):
        self.db = db

    def generate_package(self, user: User, profile: Profile, application: JobApplication) -> None:
        """Runs concurrent asset synthesis across threads incorporating smart AI enhancements."""
        job = application.job_posting
        target_role = profile.target_job_title or job.job_title
        keywords = getattr(job, "extracted_keywords", None) or application.matched_skills or []
        secondary_skills = extract_secondary_bonus_skills(profile, target_role, job.description_text)

        tasks = {
            "cv": lambda: self._generate_cv(
                profile,
                target_role,
                job.description_text,
                matched_skills=application.matched_skills,
                jd_keywords=keywords,
            ),
            "cover_letter": lambda: self._generate_cover_letter(
                profile,
                target_role,
                job.company_name,
                job.description_text,
                secondary_skills=secondary_skills,
            ),
            "prep_pack": lambda: self._run_prep(
                profile,
                target_role,
                job.description_text,
                matched_skills=application.matched_skills,
            ),
            "brief": lambda: self._generate_brief(
                job.company_name,
                job.description_text,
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
    ) -> str:
        """Generates strictly white-label ATS-optimized CV starting directly with candidate details."""
        target_role = profile.target_job_title or role
        explicit_skills = profile.skills or []
        transferable = getattr(profile, "transferable_skills", None) or []
        keywords = jd_keywords or matched_skills or []
        candidate_name = self._clean_candidate_name(profile)
        user_email = getattr(getattr(profile, "user", None), "email", "") or ""
        contact_parts = [
            p for p in [
                profile.current_location or "Dubai, UAE",
                profile.phone or "",
                user_email,
                getattr(profile, "linkedin_url", "") or "",
            ] if p and str(p).strip()
        ]
        contact_line = " | ".join(contact_parts)

        # Combine explicit skills + JD keywords + transferable_skills for Core Competencies
        combined_competencies = list(dict.fromkeys(explicit_skills + keywords + transferable))

        prompt = (
            f"You are an expert ATS (Applicant Tracking System) resume writer.\n"
            f"Create a 100% white-label, strictly text-only, single-column ATS-optimized CV in clean Markdown format.\n"
            f"START DIRECTLY WITH:\n# {candidate_name}\n{contact_line}\n\n"
            f"CRITICAL RULES:\n"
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
            f"6. Format as clean, structured ATS-ready Markdown."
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
        return (
            f"# {candidate_name}\n"
            f"{contact_line}\n\n"
            f"## Professional Summary\n"
            f"Dedicated {target_role} with transferable strengths in fast-paced operations, customer satisfaction, and quality execution.\n\n"
            f"## Core Competencies\n{comp_str}\n\n"
            f"## Professional Experience\n" + ("\n".join(exp_lines) or "- Experienced professional ready to contribute immediately.") + "\n\n"
            f"## Education\n" + ("\n".join(edu_lines) or "- Accredited Higher Education")
        )

    def _generate_cover_letter(
        self,
        profile: Profile,
        role: str,
        company: str,
        jd: str,
        secondary_skills: Optional[list[str]] = None,
    ) -> str:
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
            raw_output = (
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
        return self._clean_latex_formatting(raw_output)

    def _run_prep(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Runs smart AI prep generation incorporating candidate transferable skills, STAR responses, and assessment simulations."""
        return self._generate_prep_pack(profile, role, jd, matched_skills=matched_skills)

    def _generate_prep_pack(
        self,
        profile: Profile,
        role: str,
        jd: str,
        matched_skills: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        target_role = profile.target_job_title or role
        transferable = getattr(profile, "transferable_skills", None) or []
        prompt = (
            f"You are a top executive interview coach for GCC recruitment.\n"
            f"Generate STAR interview preparation questions, structured answers, and assessment simulations for candidate "
            f"{profile.first_name} {profile.last_name} interviewing for {target_role}.\n"
            f"Target JD: {jd[:1500]}\n"
            f"Candidate Skills: {', '.join(profile.skills or [])}\n"
            f"Candidate Transferable Skills: {', '.join(transferable)}\n"
            f"Candidate Experience: {json.dumps(profile.experience or [])}\n\n"
            f"Return strict JSON matching this structure:\n"
            f'{{"star_interview_answers": [{{"question": "...", "situation": "...", "task": "...", "action": "...", "result": "..."}}], "mock_assessment_questions": ["..."], "coaching_tips": ["..."]}}'
        )
        text = self._call_llm(prompt)
        clean_text = text.strip().strip("```json").strip("```").strip()
        try:
            if clean_text:
                return json.loads(clean_text)
        except Exception:
            if clean_text:
                return {"prep_notes": clean_text}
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
            ],
            "coaching_tips": [
                f"Highlight domain-relevant skills, measurable impact metrics, and adaptability for {target_role}.",
                "Quantify throughput, revenue/cost impact, or quality consistency in every STAR answer.",
            ],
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

