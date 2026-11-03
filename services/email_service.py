"""
services/email_service.py
-------------------------
Email dispatch service for Fexr.io OTP verification and notification delivery.
If RESEND_API_KEY is configured, dispatches real emails using the Resend SDK.
Otherwise, falls back gracefully to console logging (mock mode) so the app never crashes.
"""

import logging
from config import settings

logger = logging.getLogger(__name__)

try:
    import resend
except ImportError:
    resend = None


def is_resend_configured() -> bool:
    """Returns True if a valid non-placeholder RESEND_API_KEY is set and resend is available."""
    api_key = (getattr(settings, "RESEND_API_KEY", "") or "").strip()
    return bool(api_key and not api_key.startswith("re_your_key") and resend is not None)


def send_otp_email(email: str, code: str) -> bool:
    """
    Dispatches a 6-digit one-time password (OTP) to the candidate's email.
    If RESEND_API_KEY is set, sends via Resend SDK; otherwise logs to console (mock mode).
    """
    if is_resend_configured():
        try:
            resend.api_key = settings.RESEND_API_KEY.strip()
            params = {
                "from": "Fexr.io <onboarding@resend.dev>",
                "to": [email],
                "subject": f"Your Fexr.io Verification Code: {code}",
                "html": (
                    f"<h2>Welcome to Fexr.io</h2>"
                    f"<p>Your 6-digit verification code is: <strong>{code}</strong></p>"
                    f"<p>This code expires in 10 minutes. Do not share it with anyone.</p>"
                ),
            }
            resend.Emails.send(params)
            logger.info(f"OTP verification code sent via Resend to {email}")
            return True
        except Exception as e:
            logger.warning(
                f"Resend dispatch failed ({e}). Falling back to mock console output."
            )

    # Console / Mock Mode Fallback
    banner = (
        f"\n=======================================================\n"
        f"📧 [FEXR.IO EMAIL SERVICE - MOCK OTP]\n"
        f"Recipient : {email}\n"
        f"OTP Code  : {code}\n"
        f"Validity  : 10 minutes\n"
        f"=======================================================\n"
    )
    print(banner, flush=True)
    logger.info(f"OTP verification code {code} dispatched to {email} (mock mode)")
    return True


def send_package_email(email: str, application_id: str, assets: list = None) -> bool:
    """
    Dispatches the generated application assets (CV, Cover Letter, Prep Pack, Brief)
    to the candidate's verified email.
    If RESEND_API_KEY is set, sends via Resend SDK; otherwise logs to console (mock mode).
    """
    assets_count = len(assets) if assets is not None else 4

    if is_resend_configured():
        try:
            resend.api_key = settings.RESEND_API_KEY.strip()
            params = {
                "from": "Fexr.io <notifications@resend.dev>",
                "to": [email],
                "subject": "Your Fexr.io Application Package is Ready!",
                "html": (
                    f"<h2>Your Application Package is Ready</h2>"
                    f"<p>All {assets_count} structured assets for application "
                    f"<code>{application_id}</code> have been generated.</p>"
                    f"<p>Log in to your Fexr.io dashboard to review and download your tailored CV, "
                    f"cover letter, and interview prep pack.</p>"
                ),
            }
            resend.Emails.send(params)
            logger.info(f"Application package email sent via Resend to {email}")
            return True
        except Exception as e:
            logger.warning(
                f"Resend package dispatch failed ({e}). Falling back to mock console output."
            )

    # Console / Mock Mode Fallback
    banner = (
        f"\n=======================================================\n"
        f"📧 [FEXR.IO EMAIL SERVICE - APPLICATION PACKAGE]\n"
        f"Recipient      : {email}\n"
        f"Application ID : {application_id}\n"
        f"Assets Included: {assets_count} structured assets\n"
        f"=======================================================\n"
    )
    print(banner, flush=True)
    logger.info(f"Application package for {application_id} ({assets_count} assets) sent to {email} (mock mode)")
    return True


class EmailService:
    @staticmethod
    def send_otp_email(email: str, code: str) -> bool:
        return send_otp_email(email, code)

    @staticmethod
    def send_package_email(email: str, application_id: str, assets: list = None) -> bool:
        return send_package_email(email, application_id, assets)


email_service = EmailService()

