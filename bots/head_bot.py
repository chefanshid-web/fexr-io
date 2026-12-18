"""
bots/head_bot.py
----------------
The 1st Bot: Head Bot (Orchestrator).

Coordinates the 2nd, 3rd, and 4th bots. Once the package is ready, 
it marks the application complete and dispatches an email notification to the user.
"""

from __future__ import annotations

import logging
from typing import Optional
from sqlalchemy.orm import Session

from enums import ApplicationStatus
from models import JobApplication, User

logger = logging.getLogger(__name__)


class HeadBot:
    """Orchestrates the application preparation flow."""

    def __init__(self, db: Session):
        self.db = db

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

        # Compile current active assets
        assets = {asset.asset_type: asset for asset in application.assets if asset.is_current}

        lm_raw = dict(application.line_manager_info or {})
        proxy_meta = lm_raw.get("proxy_candidate") if isinstance(lm_raw.get("proxy_candidate"), dict) else {}

        target_email = (recipient_email or proxy_meta.get("delivery_email") or user.email).strip()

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
            profile_name = (
                f"{getattr(profile, 'first_name', '') or ''} {getattr(profile, 'last_name', '') or ''}".strip()
                if profile
                else ""
            )
            default_name = profile_name or (user.email.split("@")[0] if user.email else "Candidate")
            is_proxy = bool(proxy_meta or candidate_name_override)
            candidate_name = (
                (candidate_name_override or "").strip()
                or (proxy_meta.get("full_name") or "").strip()
                or default_name
            )
            photo_data = (
                photo_data_override
                if photo_data_override is not None
                else (proxy_meta.get("photo_data") if proxy_meta.get("photo_data") is not None else (profile.photo_data if profile else None))
            )
            job_meta = {
                "job_title": job.job_title,
                "company_name": job.company_name,
                "source_url": job.source_url or "",
            }
            if is_proxy:
                send_proxy_application_bundle(
                    email=target_email,
                    application_id=str(application.id),
                    assets=list(assets.values()),
                    job_info=job_meta,
                    candidate_name=candidate_name,
                    photo_data=photo_data,
                    manager_info=lm_raw,
                )
            else:
                send_package_email(
                    email=target_email,
                    application_id=str(application.id),
                    assets=list(assets.values()),
                    job_info=job_meta,
                    manager_info=lm_raw,
                    has_unlocked_manager=bool(application.has_unlocked_manager),
                    candidate_name=candidate_name,
                    photo_data=photo_data,
                )
        except Exception as exc:
            logger.warning(f"HeadBot: email dispatch failed: {exc}")

