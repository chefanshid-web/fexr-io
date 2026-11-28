"""
bots/head_bot.py
----------------
The 1st Bot: Head Bot (Orchestrator).

Coordinates the 2nd, 3rd, and 4th bots. Once the package is ready, 
it marks the application complete and dispatches an email notification to the user.
"""

from __future__ import annotations

import logging
from sqlalchemy.orm import Session

from enums import ApplicationStatus
from models import JobApplication, User

logger = logging.getLogger(__name__)


class HeadBot:
    """Orchestrates the application preparation flow."""

    def __init__(self, db: Session):
        self.db = db

    def process_application_ready(self, application: JobApplication) -> None:
        """
        Called when PrepBot finishes generating all 4 assets.
        Validates package status and triggers notifications.
        """
        job = application.job_posting
        user = self.db.query(User).filter(User.id == application.user_id).first()

        if not user or not job:
            logger.warning(f"HeadBot: Incomplete user or job posting for application {application.id}")
            return

        # Compile current active assets
        assets = {asset.asset_type: asset for asset in application.assets if asset.is_current}
        
        logger.info(
            f"HeadBot: Application package ready for user {user.email}. "
            f"Role: '{job.job_title}' at '{job.company_name}'. Assets compiled: {list(assets.keys())}"
        )

        # Mark application as completed package
        application.status = ApplicationStatus.PACKAGE_READY
        self.db.commit()

        # Dispatch notification via Resend/email service with exact job and profile metadata
        try:
            from services.email_service import send_package_email
            profile = getattr(user, "profile", None)
            candidate_name = f"{profile.first_name} {profile.last_name}".strip() if profile else (user.full_name or user.email.split("@")[0])
            photo_data = profile.photo_data if profile else None
            send_package_email(
                email=user.email,
                application_id=str(application.id),
                assets=list(assets.values()),
                job_info={
                    "job_title": job.job_title,
                    "company_name": job.company_name,
                    "source_url": job.source_url or "",
                },
                manager_info=application.line_manager_info or {},
                has_unlocked_manager=bool(application.line_manager_info and application.line_manager_info.get("linkedin_url")),
                candidate_name=candidate_name,
                photo_data=photo_data,
            )
        except Exception as exc:
            logger.warning(f"HeadBot: email dispatch failed: {exc}")

