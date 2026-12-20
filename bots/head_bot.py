"""
bots/head_bot.py
----------------
The 1st Bot: Head Bot (Orchestrator).

Coordinates the 2nd, 3rd, and 4th bots. Once the package is ready, 
it marks the application complete and dispatches an email notification to the user.
"""

from __future__ import annotations

import inspect
import logging
from typing import Optional
from sqlalchemy.orm import Session

from enums import ApplicationStatus
from models import JobApplication, User
from services.candidate_verification import resolve_effective_photo_data
from services.cv_normalizer import normalize_resume_text, strip_white_label_artifacts

logger = logging.getLogger(__name__)


class HeadBot:
    """Orchestrates the application preparation flow."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _clean_person_name(raw_name: str) -> str:
        cleaned = normalize_resume_text(strip_white_label_artifacts(raw_name or "")).strip(" -|,")
        return cleaned

    def process_application_ready(
        self,
        application: JobApplication,
        recipient_email: Optional[str] = None,
        candidate_name_override: Optional[str] = None,
        photo_data_override: Optional[str] = None,
    ) -> None:
        """
        Called when PrepBot finishes generating all 4 assets.
        Validates package status and triggers email bundle delivery.
        Supports Admin Proxy candidate overrides cleanly without altering Admin's Profile.
        """
        job = application.job_posting
        user = self.db.query(User).filter(User.id == application.user_id).first()

        if not user or not job:
            logger.warning(f"HeadBot: Incomplete user or job posting for application {application.id}")
            return

        # Compile current active assets sorted by version descending so newest wins
        current_assets = sorted(
            (a for a in (application.assets or []) if getattr(a, "is_current", False)),
            key=lambda a: int(getattr(a, "version", 0) or 0),
            reverse=True,
        )
        assets: dict[str, object] = {}
        for asset in current_assets:
            if asset.asset_type not in assets:
                assets[asset.asset_type] = asset

        lm_raw = dict(application.line_manager_info) if isinstance(application.line_manager_info, dict) else {}
        proxy_meta = lm_raw.get("proxy_candidate") if isinstance(lm_raw.get("proxy_candidate"), dict) else {}

        target_email = (recipient_email or proxy_meta.get("delivery_email") or user.email or "").strip()

        logger.info(
            f"HeadBot: Application package ready for delivery to {target_email}. "
            f"Role: '{job.job_title}' at '{job.company_name}'. Assets compiled: {list(assets.keys())}"
        )

        # Mark application as completed package
        application.status = ApplicationStatus.PACKAGE_READY
        self.db.commit()

        # Dispatch notification via Resend/SMTP service with exact job and candidate metadata
        try:
            from services.email_service import send_package_email, send_proxy_application_bundle
            profile = getattr(user, "profile", None)
            raw_profile_name = (
                f"{getattr(profile, 'first_name', '') or ''} {getattr(profile, 'last_name', '') or ''}".strip()
                if profile
                else ""
            )
            cleaned_profile_name = self._clean_person_name(raw_profile_name)
            email_local = self._clean_person_name(user.email.split("@")[0] if user.email else "")
            default_name = cleaned_profile_name or email_local or "Candidate"

            is_proxy = bool(proxy_meta or candidate_name_override)
            if is_proxy:
                raw_cand_name = (
                    (candidate_name_override or "").strip()
                    or str(proxy_meta.get("full_name") or "").strip()
                )
                candidate_name = self._clean_person_name(raw_cand_name) or "Candidate"
                # Proxy isolation: NEVER fall back to Admin's profile.photo_data
                raw_photo = (
                    photo_data_override
                    if photo_data_override is not None
                    else proxy_meta.get("photo_data")
                )
                photo_data = resolve_effective_photo_data(proxy_meta.get("photo_mode"), raw_photo)
            else:
                candidate_name = self._clean_person_name(default_name) or "Candidate"
                raw_photo = (
                    photo_data_override
                    if photo_data_override is not None
                    else (profile.photo_data if profile else None)
                )
                photo_mode = getattr(profile, "photo_mode", None) if profile else None
                photo_data = resolve_effective_photo_data(photo_mode, raw_photo)

            cv_asset = assets.get("cv")
            cv_data = getattr(cv_asset, "content_json", None) if cv_asset is not None else None

            job_meta = {
                "job_title": job.job_title,
                "company_name": job.company_name,
                "source_url": job.source_url or "",
            }
            if is_proxy:
                proxy_kwargs = {
                    "email": target_email,
                    "application_id": str(application.id),
                    "assets": list(assets.values()),
                    "job_info": job_meta,
                    "candidate_name": candidate_name,
                    "photo_data": photo_data,
                    "manager_info": lm_raw,
                }
                if "cv_data" in inspect.signature(send_proxy_application_bundle).parameters:
                    proxy_kwargs["cv_data"] = cv_data
                send_proxy_application_bundle(**proxy_kwargs)
            else:
                pkg_kwargs = {
                    "email": target_email,
                    "application_id": str(application.id),
                    "assets": list(assets.values()),
                    "job_info": job_meta,
                    "manager_info": lm_raw,
                    "has_unlocked_manager": bool(application.has_unlocked_manager),
                    "candidate_name": candidate_name,
                    "photo_data": photo_data,
                }
                if "cv_data" in inspect.signature(send_package_email).parameters:
                    pkg_kwargs["cv_data"] = cv_data
                send_package_email(**pkg_kwargs)
        except Exception as exc:
            logger.warning(f"HeadBot: email dispatch failed: {exc}")

