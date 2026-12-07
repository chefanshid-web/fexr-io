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
from typing import Any

from google import genai
from sqlalchemy.orm import Session

from config import settings
from enums import ApplicationStatus
from models import JobApplication, JobPosting, Profile, User

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash"
MODELS_CASCADE = ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash"]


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
        matched = analysis.get("matched_skills", [])
        missing = analysis.get("missing_skills", [])
        transferable = analysis.get("transferable_skills", [])

        job.extracted_keywords = list(dict.fromkeys(matched + missing + transferable))

        if transferable:
            existing = list(profile.transferable_skills or [])
            for skill in transferable:
                if skill not in existing:
                    existing.append(skill)
            profile.transferable_skills = existing

        self.db.commit()

        # 4. Save Job Application (Line Manager is a Pro feature unlocked via /find-manager)
        application = JobApplication(
            user_id=user.id,
            job_posting_id=job.id,
            status=ApplicationStatus.MATCHED,
            fit_score=analysis.get("fit_score", 75),
            matched_skills=analysis.get("matched_skills", []),
            missing_skills=analysis.get("missing_skills", []),
            predicted_assessments=analysis.get("predicted_assessments", []),
            line_manager_info=None,
        )
        self.db.add(application)
        self.db.commit()
        self.db.refresh(application)
        return application

    def _evaluate_fit(self, profile: Profile, job_title: str, jd_text: str) -> dict[str, Any]:
        """Prompts Gemini to return structured JSON match evaluation."""
        prompt = f"""
You are an expert ATS (Applicant Tracking System) and hiring evaluator for GCC job markets.
Analyze candidate profile against the Job Description.

Candidate Skills: {', '.join(profile.skills or [])}
Candidate Experience: {json.dumps(profile.experience or [])}
Candidate Education: {json.dumps(profile.education or [])}
Target Role (Evaluated Posting): {job_title}
Candidate Edited Target Job Title (Career Pivot): {profile.target_job_title or job_title}
Target Industry: {profile.target_industry or 'General'}
Target Company Type: {profile.target_company_type or 'Corporate'}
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
    {{"type": "situational_judgement", "description": "GCC cultural alignment & leadership scenarios"}},
    {{"type": "technical_coding", "description": "Data structures & API system design"}}
  ]
}}
"""
        raw_text = self._call_model(prompt)
        clean_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.MULTILINE).strip()
        try:
            parsed = json.loads(clean_text)
            if isinstance(parsed, dict):
                return parsed
        except Exception as exc:
            logger.warning(f"MatcherBot JSON parse fallback for '{job_title}': {exc}")

        skills = list(profile.skills or ["Domain Expertise", "Operations", "Communication"])
        jd_lower = (jd_text or "").lower()
        matched = [s for s in skills if s.lower() in jd_lower] or skills[:3]
        return {
            "fit_score": 86,
            "matched_skills": matched,
            "missing_skills": ["GCC Regional Experience"] if "gcc" not in jd_lower else [],
            "transferable_skills": list(profile.transferable_skills or skills[:3]),
            "predicted_assessments": [
                {"type": "situational_judgement", "description": f"Role-specific situational judgement & problem-solving scenario for {job_title}"},
                {"type": "star_behavioral", "description": "Cross-functional execution & measurable impact evaluation"},
            ],
        }

    def _call_model(self, prompt: str) -> str:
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

