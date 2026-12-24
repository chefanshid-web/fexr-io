"""
services/email_service.py
-------------------------
Email dispatch service for FLEXIR.AI OTP verification and application package delivery.
If RESEND_API_KEY is configured, dispatches real emails using the Resend SDK with
attached ATS-optimized PDFs, direct job application links, executive briefs,
common assessment Q&As, and hiring manager teasers (10 AED paywall notice).
Otherwise, falls back gracefully to console logging (mock mode) so the app never crashes.
"""

import json
import os
import re
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from typing import Any, Dict, List, Optional
from config import settings
from services.pdf_service import generate_asset_pdf, generate_cover_letter_pdf, generate_cv_pdf, generate_prep_pack_pdf
from services.docx_service import generate_cv_docx, generate_cover_letter_docx
from services.cv_normalizer import format_white_label_filename

logger = logging.getLogger(__name__)

try:
    import resend
except ImportError:
    resend = None

CHEF_OWNER_EMAIL = "chefanshid@gmail.com"


def _is_production_env() -> bool:
    """Returns True when running in production or Render cloud hosting."""
    if (getattr(settings, "ENVIRONMENT", "") or "").strip().lower() == "production":
        return True
    return bool((os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID") or "").strip())


def _resend_from_address() -> str:
    """Returns configured custom Resend sender or default Resend onboarding sender."""
    custom_from = (getattr(settings, "RESEND_FROM_EMAIL", "") or "").strip()
    return custom_from or "FLEXIR.AI <onboarding@resend.dev>"


def _has_verified_resend_sender() -> bool:
    """Returns True only when a custom verified Resend sender domain is configured."""
    return "onboarding@resend.dev" not in _resend_from_address().lower()


def is_resend_configured() -> bool:
    """Returns True if a valid non-placeholder RESEND_API_KEY is set and resend is available."""
    api_key = (getattr(settings, "RESEND_API_KEY", "") or "").strip()
    return bool(api_key and not api_key.startswith("re_your_key") and resend is not None)


def is_smtp_configured() -> bool:
    """Returns True if Gmail SMTP user and app password are configured."""
    user = (getattr(settings, "SMTP_USER", "") or "").strip()
    password = (getattr(settings, "SMTP_APP_PASSWORD", "") or "").strip()
    return bool(user and password)


def _send_via_sendgrid_or_mailgun(
    to_email: str,
    subject: str,
    plain_text: str,
    html_content: str,
) -> bool:
    """Attempts transactional email delivery via SendGrid or Mailgun if configured."""
    import requests as _requests

    sg_key = (getattr(settings, "SENDGRID_API_KEY", "") or "").strip()
    sg_from = (
        (getattr(settings, "SENDGRID_FROM_EMAIL", "") or "").strip()
        or (getattr(settings, "SMTP_USER", "") or "").strip()
    )
    if sg_key and sg_from and not sg_key.startswith(("mock_", "test_")):
        try:
            r = _requests.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={"Authorization": f"Bearer {sg_key}", "Content-Type": "application/json"},
                json={
                    "personalizations": [{"to": [{"email": to_email}]}],
                    "from": {"email": sg_from, "name": "FLEXIR.AI"},
                    "subject": subject,
                    "content": [
                        {"type": "text/plain", "value": plain_text},
                        {"type": "text/html", "value": html_content},
                    ],
                },
                timeout=12,
            )
            if r.status_code in (200, 202):
                logger.info(f"Email dispatched via SendGrid to {to_email}")
                return True
            logger.warning(f"SendGrid returned {r.status_code} for {to_email}: {r.text[:200]}")
        except Exception as exc:
            logger.warning(f"SendGrid dispatch failed for {to_email}: {exc}")

    mg_key = (getattr(settings, "MAILGUN_API_KEY", "") or "").strip()
    mg_domain = (getattr(settings, "MAILGUN_DOMAIN", "") or "").strip()
    if mg_key and mg_domain:
        try:
            r = _requests.post(
                f"https://api.mailgun.net/v3/{mg_domain}/messages",
                auth=("api", mg_key),
                data={
                    "from": f"FLEXIR.AI <postmaster@{mg_domain}>",
                    "to": [to_email],
                    "subject": subject,
                    "text": plain_text,
                    "html": html_content,
                },
                timeout=12,
            )
            if r.status_code == 200:
                logger.info(f"Email dispatched via Mailgun to {to_email}")
                return True
            logger.warning(f"Mailgun returned {r.status_code} for {to_email}: {r.text[:200]}")
        except Exception as exc:
            logger.warning(f"Mailgun dispatch failed for {to_email}: {exc}")

    return False


def send_smtp_email(
    to_email: str,
    subject: str,
    html_content: str,
    attachments: Optional[List[Dict[str, Any]]] = None,
    plain_text: Optional[str] = None,
) -> bool:
    """
    Sends an email via Gmail SMTP (STARTTLS port 587 with automatic SSL port 465 fallback).
    Supports multiple binary attachments (PDF, DOCX).
    """
    if not is_smtp_configured():
        return False

    smtp_host = getattr(settings, "SMTP_HOST", "smtp.gmail.com") or "smtp.gmail.com"
    smtp_port = int(getattr(settings, "SMTP_PORT", 587) or 587)
    smtp_user = getattr(settings, "SMTP_USER", "").strip()
    smtp_pass = getattr(settings, "SMTP_APP_PASSWORD", "").strip()

    msg = MIMEMultipart("mixed")
    msg["From"] = f"FLEXIR.AI <{smtp_user}>"
    msg["Reply-To"] = smtp_user
    msg["To"] = to_email
    msg["Subject"] = subject

    fallback_plain = plain_text or re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_content)).strip()
    alt_part = MIMEMultipart("alternative")
    alt_part.attach(MIMEText(fallback_plain, "plain", "utf-8"))
    alt_part.attach(MIMEText(html_content, "html", "utf-8"))
    msg.attach(alt_part)

    if attachments:
        for att in attachments:
            fname = att.get("filename", "attachment.bin")
            content = att.get("content", b"")
            if isinstance(content, list):
                content = bytes(content)
            elif isinstance(content, str):
                content = content.encode("utf-8")
            part = MIMEApplication(content, Name=fname)
            part["Content-Disposition"] = f'attachment; filename="{fname}"'
            msg.attach(part)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        logger.info(f"Email successfully dispatched via Gmail SMTP (STARTTLS:{smtp_port}) to {to_email}")
        return True
    except Exception as starttls_err:
        logger.warning(f"Gmail SMTP STARTTLS:{smtp_port} failed to {to_email} ({starttls_err}). Trying SSL:465.")
        try:
            with smtplib.SMTP_SSL(smtp_host, 465, timeout=15) as server:
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            logger.info(f"Email successfully dispatched via Gmail SMTP (SSL:465) to {to_email}")
            return True
        except Exception as ssl_err:
            logger.warning(f"Gmail SMTP SSL:465 dispatch also failed to {to_email}: {ssl_err}")
            return False

def sanitize_email_text(text: str) -> str:
    """Strips LaTeX formatting, backslashes, and converts markdown bold into HTML strong tags."""
    if not text:
        return ""
    # Strip \( ... \) and \[ ... \]
    text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
    text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
    # Strip escaped characters
    text = text.replace(r'\%', '%').replace(r'\$', '$').replace(r'\&', '&')
    text = text.replace(r'\#', '#').replace(r'\_', '_')
    # Convert \*\*bold\*\* to <strong>bold</strong>
    text = re.sub(r'\\\*\\\*(.+?)\\\*\\\*', r'<strong>\1</strong>', text)
    # Convert standard **bold** to <strong>bold</strong>
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    # Strip any remaining lone backslashes
    text = text.replace('\\', '')
    return text


def _send_otp_via_resend(email: str, subject: str, otp_text: str, otp_html: str) -> bool:
    """Attempts OTP dispatch strictly to the user's own email via Resend (never hijacking)."""
    if not is_resend_configured():
        return False
    try:
        resend.api_key = settings.RESEND_API_KEY.strip()
        resend.Emails.send({
            "from": _resend_from_address(),
            "to": [email],
            "subject": subject,
            "text": otp_text,
            "html": otp_html,
        })
        logger.info(f"OTP verification code sent via Resend to {email}")
        return True
    except Exception as exc:
        logger.warning(f"Resend OTP dispatch failed for {email}: {exc}")
        return False


def send_otp_email(email: str, code: str) -> bool:
    """
    Dispatches a 6-digit one-time password (OTP) directly to the user's email.
    Never reroutes user OTPs to admin/owner inboxes. Falls back cleanly across
    verified Resend, SendGrid, Mailgun, and Gmail SMTP (STARTTLS 587 / SSL 465).
    Returns False in production if every real email provider fails.
    """
    recipient = (email or "").strip().lower()
    subject = f"Your FLEXIR.AI Verification Code: {code}"
    otp_text = (
        f"Your FLEXIR.AI 6-digit verification code is: {code}\n\n"
        f"This code expires in 10 minutes. Do not share this code with anyone."
    )
    otp_html = (
        f"<div style='font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif; max-width: 560px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;'>"
        f"<h2 style='color: #0f172a; margin-top: 0;'>Welcome to FLEXIR.AI</h2>"
        f"<p style='color: #475569; font-size: 15px;'>Your 6-digit verification code is:</p>"
        f"<div style='background: #f1f5f9; padding: 16px; border-radius: 8px; text-align: center; font-size: 28px; font-weight: bold; letter-spacing: 6px; color: #1d4ed8; font-family: monospace;'>{code}</div>"
        f"<p style='color: #64748b; font-size: 13px; margin-top: 20px;'>This code expires in 10 minutes. Do not share this code with anyone.</p>"
        f"</div>"
    )

    can_resend_arbitrary = _has_verified_resend_sender() or recipient == CHEF_OWNER_EMAIL

    # 1. If Resend has a verified custom domain (or recipient is account owner), try Resend first
    if is_resend_configured() and can_resend_arbitrary:
        if _send_otp_via_resend(email, subject, otp_text, otp_html):
            return True

    # 2. Try transactional API fallbacks (SendGrid / Mailgun)
    if _send_via_sendgrid_or_mailgun(email, subject, otp_text, otp_html):
        return True

    # 3. Try Gmail SMTP (port 587 STARTTLS -> port 465 SSL)
    if is_smtp_configured():
        if send_smtp_email(
            to_email=email,
            subject=subject,
            html_content=otp_html,
            plain_text=otp_text,
        ):
            return True

    # 4. Last real-provider attempt with unverified Resend (also supports test mocks cleanly)
    if is_resend_configured() and not can_resend_arbitrary:
        if _send_otp_via_resend(email, subject, otp_text, otp_html):
            return True

    # 5. In production, NEVER report mock success when real email delivery failed
    if _is_production_env():
        logger.error(f"CRITICAL: All email providers failed to deliver OTP to {email} in production.")
        return False

    # Console / Mock Mode Fallback (local development & automated tests only)
    banner = (
        f"\n=======================================================\n"
        f"[FLEXIR.AI EMAIL SERVICE - OTP VERIFICATION]\n"
        f"Recipient : {email}\n"
        f"OTP Code  : {code}\n"
        f"Validity  : 10 minutes\n"
        f"=======================================================\n"
    )
    print(banner, flush=True)
    logger.info(f"OTP verification code {code} dispatched to {email} (mock mode)")
    return True


def _build_package_html(
    job_title: str,
    company_name: str,
    source_url: str,
    candidate_name: str,
    ats_score: Optional[int],
    manager_info: Dict[str, Any],
    has_unlocked_manager: bool,
    brief_excerpt: str,
    qa_list: List[Dict[str, str]],
    application_id: str = "",
) -> str:
    """Builds an elegant HTML email covering all 6 core components."""
    # Source URL CTA
    url_cta_html = ""
    if source_url and source_url.startswith("http"):
        url_cta_html = f"""
        <div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 18px; margin: 20px 0;">
            <div style="font-weight: 700; color: #1e40af; font-size: 14px; margin-bottom: 6px;">🔗 Direct Application Link</div>
            <p style="color: #1e3a8a; font-size: 13px; margin: 0 0 12px 0;">Apply directly on the employer's official vacancy page:</p>
            <a href="{source_url}" target="_blank" style="display: inline-block; background: #2563eb; color: #ffffff; text-decoration: none; padding: 10px 20px; border-radius: 8px; font-weight: 600; font-size: 13px;">👉 Open Vacancy & Apply Directly &rarr;</a>
            <div style="font-size: 11px; color: #64748b; margin-top: 8px; word-break: break-all;">Direct Link: <a href="{source_url}" style="color: #2563eb;">{source_url}</a></div>
            <div style="font-size: 11px; color: #475569; margin-top: 6px;"><i>Note: As per FLEXIR.AI principles, candidates maintain final submission autonomy. Review your attached materials before submitting.</i></div>
        </div>
        """
    else:
        url_cta_html = """
        <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; margin: 20px 0; font-size: 12px; color: #475569;">
            <b>Target Role:</b> Direct employer posting for GCC luxury enterprise.
        </div>
        """

    manager_info = manager_info if isinstance(manager_info, dict) else {}
    # Line Manager Teaser / Contact Section
    mgr_name = manager_info.get("name", "Hiring Manager / Department Head")
    mgr_title = manager_info.get("title", f"Director / Head of {job_title}")
    mgr_linkedin = manager_info.get("linkedin_url", "")
    mgr_whatsapp = manager_info.get("whatsapp", "+971 5* *** ****")
    mgr_email = manager_info.get("email", "")

    # Section 2 deep link: one-click jump into the dashboard manager-unlock flow.
    manager_unlock_url = (
        f"{settings.FRONTEND_URL.rstrip('/')}/dashboard?unlock_manager={application_id}"
        if application_id
        else f"{settings.FRONTEND_URL.rstrip('/')}/dashboard"
    )

    if has_unlocked_manager and mgr_linkedin:
        manager_html = f"""
        <div style="background: #f0fdf4; border: 1px solid #86efac; border-radius: 10px; padding: 16px; margin: 20px 0;">
            <div style="font-weight: 700; color: #166534; font-size: 14px; margin-bottom: 6px;">👤 Line Manager Contact Details (UNLOCKED)</div>
            <div style="color: #14532d; font-size: 13px; line-height: 1.6;">
                <div><b>Name:</b> {mgr_name}</div>
                <div><b>Title:</b> {mgr_title}</div>
                <div><b>LinkedIn:</b> <a href="{mgr_linkedin}" target="_blank" style="color: #16a34a; font-weight: 600;">{mgr_linkedin}</a></div>
                {f'<div><b>Email:</b> {mgr_email}</div>' if mgr_email else ''}
            </div>
        </div>
        """
    else:
        manager_html = f"""
        <div style="background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 10px; padding: 18px; margin: 20px 0;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
                <span style="font-weight: 700; color: #6b21a8; font-size: 14px;">👤 Direct Line Manager / Department Head Preview</span>
                <span style="background: #f3e8ff; color: #7e22ce; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px;">10 AED Pay-Per-Use Feature</span>
            </div>
            <div style="color: #581c87; font-size: 13px; line-height: 1.6;">
                <div><b>Target Decision Maker:</b> {mgr_name}</div>
                <div><b>Operational Title:</b> {mgr_title}</div>
                <div style="color: #8b5cf6; margin-top: 4px;">
                    <b>Direct Channels:</b> LinkedIn (Hidden) &bull; WhatsApp (Hidden: +971 5* *** ****) &bull; Direct Work Email (Hidden)
                </div>
            </div>
            <div style="background: #ffffff; border: 1px dashed #c084fc; border-radius: 8px; padding: 10px 14px; margin-top: 12px; font-size: 12px; color: #6b21a8;">
                🔒 <b>Direct Contact Details Locked</b> &mdash; To unmask verified WhatsApp, direct email, and generate a 1-click personalized cold outreach message, unlock this contact for <b>10 AED</b> (or 1 Contact Credit) in your FLEXIR.AI Dashboard.
            </div>
            <div style="margin-top: 12px;">
                <a href="{manager_unlock_url}" target="_blank" style="display: inline-block; background: #7c3aed; color: #ffffff; text-decoration: none; padding: 11px 20px; border-radius: 8px; font-weight: 700; font-size: 13px;">🔓 Unlock Line Manager ID &amp; Contact in Dashboard &rarr;</a>
                <div style="font-size: 11px; color: #7e22ce; margin-top: 6px;">Opens this exact role's manager card in your dashboard &mdash; one click to reveal once your ID is generated.</div>
            </div>
        </div>
        """

    # Assessment Q&A Snippets
    qa_html = ""
    if isinstance(qa_list, list) and qa_list:
        qa_items = []
        for i, qa in enumerate(qa_list[:3], 1):
            if isinstance(qa, dict):
                q = str(qa.get("question") or "").strip()
                ans = str(qa.get("situation") or qa.get("answer") or qa.get("task") or "").strip()
            elif isinstance(qa, str):
                q = qa.strip()
                ans = ""
            else:
                continue
            if not q:
                continue
            q_clean = sanitize_email_text(q)
            ans_html = (
                f"<div style='color: #475569; font-size: 12px; margin-top: 4px; line-height: 1.5;'>"
                f"<b>STAR Framework Strategy:</b> {sanitize_email_text(ans[:220])}...</div>"
                if ans
                else ""
            )
            qa_items.append(
                f"<div style='margin-bottom: 12px; padding-bottom: 12px; border-bottom: 1px solid #f1f5f9;'>"
                f"<div style='font-weight: 700; color: #1e293b; font-size: 13px;'>Q{i}: {q_clean}</div>"
                f"{ans_html}"
                f"</div>"
            )
        if qa_items:
            qa_html = f"""
        <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; margin: 20px 0;">
            <div style="font-weight: 700; color: #0f172a; font-size: 14px; margin-bottom: 10px;">🎯 Common Assessment & Interview Q&A Preview</div>
            {''.join(qa_items)}
            <div style="font-size: 12px; color: #64748b; margin-top: 6px;"><i>Full assessment simulation and complete answers are included in the attached <b>Interview_Prep_Pack.pdf</b>.</i></div>
        </div>
        """

    # Executive Brief Note (PDF Attachment)
    brief_html = """
    <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; margin: 20px 0; font-size: 13px; color: #334155;">
        🏛️ <b>Executive Company Intelligence Brief:</b> Your full Executive Intelligence Brief is attached as a PDF.
    </div>
    """

    score_badge_html = (
        f'<span style="display: inline-block; background: #22c55e; color: #ffffff; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 800;">ATS Keyword Coverage: {ats_score}%</span>'
        if ats_score is not None
        else '<span style="display: inline-block; background: #475569; color: #ffffff; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 800;">ATS Keyword Coverage: Insufficient data</span>'
    )
    cv_score_note = (
        f"ATS keyword-aligned single-column resume scored at {ats_score}%."
        if ats_score is not None
        else "ATS keyword-aligned single-column resume (alignment pending — insufficient data)."
    )

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Your FLEXIR.AI Application Package</title>
    </head>
    <body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
        <table width="100%" cellpadding="0" cellspacing="0" style="background-color: #f8fafc; padding: 24px 0;">
            <tr>
                <td align="center">
                    <table width="600" cellpadding="0" cellspacing="0" style="background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);">
                        <!-- Header Banner -->
                        <tr>
                            <td style="background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); padding: 32px 28px; text-align: left; color: #ffffff;">
                                <div style="font-size: 13px; font-weight: 700; letter-spacing: 1px; color: #34d399; text-transform: uppercase;">&radic; FLEXIR.AI &bull; GCC AI Career Co-Pilot</div>
                                <h1 style="margin: 8px 0 4px 0; font-size: 22px; color: #ffffff; font-weight: 800;">Your Application Package is Ready</h1>
                                <div style="color: #cbd5e1; font-size: 14px;">Tailored specifically for <b>{job_title}</b> at <b>{company_name}</b></div>
                                <div style="margin-top: 14px;">
                                    {score_badge_html}
                                    <span style="display: inline-block; background: rgba(255,255,255,0.15); color: #ffffff; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 600; margin-left: 6px;">PDF &amp; DOCX Attachments Included</span>
                                </div>
                            </td>
                        </tr>

                        <!-- Body Content -->
                        <tr>
                            <td style="padding: 28px;">
                                <p style="color: #334155; font-size: 14px; line-height: 1.6; margin-top: 0;">
                                    Dear <b>{candidate_name}</b>,<br/><br/>
                                    Your application package for <b>{job_title}</b> at <b>{company_name}</b> has been synthesized by FLEXIR.AI's multi-agent AI system. All assets have been compiled into ATS-optimized PDF documents attached directly to this email.
                                </p>

                                <!-- Direct Job Application Link -->
                                {url_cta_html}

                                <!-- Attached Assets Notice -->
                                <div style="background: #f1f5f9; border-radius: 10px; padding: 16px; margin: 20px 0;">
                                    <div style="font-weight: 700; color: #0f172a; font-size: 13px; margin-bottom: 8px;">📎 Downloadable Attachments Included:</div>
                                    <ul style="margin: 0; padding-left: 20px; color: #334155; font-size: 12.5px; line-height: 1.8;">
                                        <li><b>CV (PDF &amp; DOCX)</b> &mdash; {cv_score_note}</li>
                                        <li><b>Cover Letter (PDF &amp; DOCX)</b> &mdash; Company-specific cover letter using the STAR framework.</li>
                                        <li><b>Interview Prep Pack</b> &mdash; Behavioral Q&amp;As, situational assessments, and coaching tips.</li>
                                        <li><b>Executive Brief</b> &mdash; Strategic employer intelligence &amp; leadership priorities.</li>
                                    </ul>
                                </div>

                                <!-- Assessment Q&A -->
                                {qa_html}

                                <!-- Executive Brief -->
                                {brief_html}

                                <!-- Line Manager Preview -->
                                {manager_html}

                                <!-- Footer Notice -->
                                <p style="color: #64748b; font-size: 12px; line-height: 1.6; margin-bottom: 0;">
                                    Log in anytime to your <a href="{settings.FRONTEND_URL.rstrip('/')}/dashboard" style="color: #2563eb; font-weight: 600;">FLEXIR.AI Dashboard</a> to copy plain text, run voice simulations, or unlock line manager contact info.
                                </p>
                            </td>
                        </tr>

                        <!-- Email Footer -->
                        <tr>
                            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 20px 28px; text-align: center; color: #94a3b8; font-size: 11px;">
                                FLEXIR.AI &bull; GCC AI Career Co-Pilot &bull; Abu Dhabi & Dubai, United Arab Emirates<br/>
                                Tailored with precision for GCC &amp; global talent across technology, finance, engineering, healthcare, operations, and enterprise.
                            </td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """


def _extract_assets_and_score(assets: list | None) -> tuple[Dict[str, str], Optional[int]]:
    assets_map: Dict[str, str] = {}
    ats_score: Optional[int] = None
    if assets:
        for a in assets:
            a_type = getattr(a, "asset_type", "")
            if hasattr(a_type, "value"):
                a_type = a_type.value
            a_type = str(a_type).lower()
            content = getattr(a, "content_text", "") or ""
            assets_map[a_type] = content
            raw_score = getattr(a, "ats_score", None)
            if raw_score is not None:
                ats_score = int(raw_score)
    return assets_map, ats_score


def _build_bundle_attachments(
    assets_map: Dict[str, str],
    candidate_name: str,
    job_title: str,
    company_name: str,
    photo_data: Optional[str] = None,
    photo_mode: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Compiles white-label PDF & DOCX attachments for CV, Cover Letter, Prep Pack, and Brief."""
    if (photo_mode or "").strip().lower() == "none":
        photo_data = None
    clean_candidate = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", candidate_name or "").strip() or "Candidate"
    attachments: List[Dict[str, Any]] = []
    try:
        cv_text = assets_map.get("cv", "")
        if cv_text:
            cv_bytes = generate_cv_pdf(
                cv_markdown=cv_text,
                candidate_name=clean_candidate,
                target_role=job_title,
                target_company=company_name,
                ats_score=None,
            )
            cv_filename = format_white_label_filename(clean_candidate, job_title, doc_kind="cv", ext="pdf")
            attachments.append({
                "filename": cv_filename,
                "content": list(cv_bytes),
            })
            try:
                cv_docx_bytes = generate_cv_docx(
                    content_text=cv_text,
                    candidate_name=clean_candidate,
                    target_role=job_title,
                    target_company=company_name,
                )
                attachments.append({
                    "filename": format_white_label_filename(clean_candidate, job_title, doc_kind="cv", ext="docx"),
                    "content": list(cv_docx_bytes),
                })
            except Exception as cv_docx_err:
                logger.warning(f"Failed to generate CV DOCX attachment: {cv_docx_err}")

        cl_text = assets_map.get("cover_letter", "")
        if cl_text:
            cl_bytes = generate_cover_letter_pdf(
                letter_markdown=cl_text,
                candidate_name=clean_candidate,
                target_role=job_title,
                target_company=company_name,
                photo_data=photo_data,
                photo_mode=photo_mode,
            )
            cl_filename = format_white_label_filename(clean_candidate, company_name, doc_kind="cover_letter", ext="pdf")
            attachments.append({
                "filename": cl_filename,
                "content": list(cl_bytes),
            })
            try:
                cl_docx_bytes = generate_cover_letter_docx(
                    content_text=cl_text,
                    candidate_name=clean_candidate,
                    target_role=job_title,
                    target_company=company_name,
                    photo_data=photo_data,
                    photo_mode=photo_mode,
                )
                attachments.append({
                    "filename": format_white_label_filename(clean_candidate, company_name, doc_kind="cover_letter", ext="docx"),
                    "content": list(cl_docx_bytes),
                })
            except Exception as cl_docx_err:
                logger.warning(f"Failed to generate Cover Letter DOCX attachment: {cl_docx_err}")

        prep_text = assets_map.get("prep_pack", "")
        if prep_text:
            prep_bytes = generate_prep_pack_pdf(prep_text, target_role=job_title, target_company=company_name)
            attachments.append({
                "filename": format_white_label_filename(clean_candidate, job_title, doc_kind="prep_pack", ext="pdf"),
                "content": list(prep_bytes),
            })

        brief_text = assets_map.get("brief", "")
        if brief_text:
            brief_bytes = generate_asset_pdf("brief", brief_text, job_title, company_name, clean_candidate)
            attachments.append({
                "filename": format_white_label_filename(clean_candidate, company_name, doc_kind="brief", ext="pdf"),
                "content": list(brief_bytes),
            })
    except Exception as pdf_err:
        logger.warning(f"Failed to generate PDF/DOCX attachments: {pdf_err}")
    return attachments


def send_package_email(
    email: str,
    application_id: str,
    assets: list = None,
    job_info: Optional[Dict[str, Any]] = None,
    manager_info: Optional[Dict[str, Any]] = None,
    has_unlocked_manager: bool = False,
    candidate_name: str = "Candidate",
    photo_data: Optional[str] = None,
) -> bool:
    """
    Dispatches the generated application assets (CV, Cover Letter, Prep Pack, Brief)
    with binary PDF and DOCX attachments, direct application link, executive brief, assessment Q&A,
    and line manager teaser directly to the candidate's email.
    """
    job_info = job_info if isinstance(job_info, dict) else {}
    manager_info = manager_info if isinstance(manager_info, dict) else {}
    job_title = job_info.get("job_title", "Target Position")
    company_name = job_info.get("company_name", "Target Employer")
    source_url = job_info.get("source_url", "")

    assets_map, ats_score = _extract_assets_and_score(assets)
    clean_candidate = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", candidate_name or "").strip() or "Candidate"
    attachments = _build_bundle_attachments(
        assets_map=assets_map,
        candidate_name=clean_candidate,
        job_title=job_title,
        company_name=company_name,
        photo_data=photo_data,
    )

    # Parse Q&A list for HTML preview
    qa_list: List[Any] = []
    prep_raw = assets_map.get("prep_pack", "")
    if prep_raw:
        try:
            parsed_prep = json.loads(prep_raw)
            if isinstance(parsed_prep, dict):
                raw_qa = parsed_prep.get("star_interview_answers") or parsed_prep.get("mock_assessment_questions") or []
                if isinstance(raw_qa, list):
                    qa_list = raw_qa
        except Exception:
            pass

    brief_excerpt = assets_map.get("brief", "")[:400]

    # Build rich HTML body
    html_content = _build_package_html(
        job_title=job_title,
        company_name=company_name,
        source_url=source_url,
        candidate_name=candidate_name,
        ats_score=ats_score,
        manager_info=manager_info,
        has_unlocked_manager=has_unlocked_manager,
        brief_excerpt=brief_excerpt,
        qa_list=qa_list,
        application_id=str(application_id or ""),
    )

    pkg_subject = f"Your Application Package for {job_title} at {company_name} is Ready"
    can_resend_pkg = _has_verified_resend_sender() or email.strip().lower() == CHEF_OWNER_EMAIL

    if is_smtp_configured() and not can_resend_pkg:
        if send_smtp_email(
            to_email=email,
            subject=pkg_subject,
            html_content=html_content,
            attachments=attachments,
        ):
            return True

    if is_resend_configured():
        try:
            resend.api_key = settings.RESEND_API_KEY.strip()
            params = {
                "from": _resend_from_address(),
                "to": [email],
                "subject": f"Your Application Package for {job_title} at {company_name} is Ready",
                "html": html_content,
                "attachments": attachments,
            }
            res = resend.Emails.send(params)
            logger.info(f"Application package email with {len(attachments)} PDF attachments sent via Resend to {email}: {res}")
            return True
        except Exception as e:
            logger.warning(
                f"Resend package dispatch failed ({e}). Attempting Gmail SMTP fallback."
            )

    # Gmail SMTP Fallback
    if is_smtp_configured():
        if send_smtp_email(
            to_email=email,
            subject=pkg_subject,
            html_content=html_content,
            attachments=attachments,
        ):
            return True

    # Console / Mock Mode Fallback
    score_display = f"{ats_score}%" if ats_score is not None else "Insufficient data (alignment pending)"
    banner = (
        f"\n=======================================================\n"
        f"[FLEXIR.AI EMAIL SERVICE - FULL APPLICATION PACKAGE]\n"
        f"Recipient       : {email}\n"
        f"Application ID  : {application_id}\n"
        f"Role & Company  : {job_title} at {company_name}\n"
        f"Direct Job URL  : {source_url}\n"
        f"ATS Coverage    : {score_display}\n"
        f"PDF Attachments : {len(attachments)} compiled PDFs\n"
        f"Hiring Manager  : {manager_info.get('name', 'Hiring Manager')} ({manager_info.get('title', 'Direct Manager')})\n"
        f"Manager Paywall : Locked behind 10 AED unmasking fee\n"
        f"=======================================================\n"
    )
    print(banner, flush=True)
    logger.info(f"Application package for {application_id} delivered (mock mode fallback)")
    return True


def send_pdf_attachment_email(email: str, filename: str, pdf_bytes: bytes) -> bool:
    """Delivers one purchased PDF through a configured transactional email provider."""
    subject = "Your FLEXIR.AI CV PDF"
    html_content = (
        "<p>Your requested CV PDF is attached.</p>"
        "<p>FLEXIR.AI Career Vault</p>"
    )
    attachments = [{"filename": filename, "content": list(pdf_bytes)}]

    if is_resend_configured():
        try:
            resend.api_key = settings.RESEND_API_KEY.strip()
            resend.Emails.send(
                {
                    "from": _resend_from_address(),
                    "to": [email],
                    "subject": subject,
                    "html": html_content,
                    "attachments": attachments,
                }
            )
            logger.info("CV PDF email sent via Resend.")
            return True
        except Exception as exc:
            logger.error("CV PDF email delivery via Resend failed: %s", exc)

    if is_smtp_configured():
        return send_smtp_email(
            to_email=email,
            subject=subject,
            html_content=html_content,
            attachments=attachments,
        )
    return False


def send_proxy_application_bundle(
    email: str,
    application_id: str,
    assets: list = None,
    job_info: Optional[Dict[str, Any]] = None,
    candidate_name: str = "Candidate",
    photo_data: Optional[str] = None,
    manager_info: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    100% white-labeled application bundle delivery for Candidate Proxy Mode:
    Attaches tailored white-label PDF + DOCX files with zero FLEXIR.AI, Fexr,
    or admin watermarks anywhere in the email body or attachments.
    """
    job_info = job_info if isinstance(job_info, dict) else {}
    manager_info = manager_info if isinstance(manager_info, dict) else {}
    job_title = job_info.get("job_title", "Target Position")
    company_name = job_info.get("company_name", "Target Employer")
    source_url = job_info.get("source_url", "")

    assets_map, _ = _extract_assets_and_score(assets)
    clean_candidate = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", candidate_name or "").strip() or "Candidate"
    attachments = _build_bundle_attachments(
        assets_map=assets_map,
        candidate_name=clean_candidate,
        job_title=job_title,
        company_name=company_name,
        photo_data=photo_data,
    )

    apply_cta = (
        f'<p><a href="{source_url}" style="display:inline-block;background:#1d4ed8;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:700;">Apply Directly to Posting</a></p>'
        if source_url else ""
    )
    mgr_block = ""
    if manager_info and manager_info.get("name"):
        mgr_email = manager_info.get("email") or ""
        mgr_linkedin = manager_info.get("linkedin_url") or ""
        mgr_block = (
            f'<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:14px;margin-top:16px;">'
            f'<strong>Suggested Decision Maker:</strong> {manager_info.get("name")} ({manager_info.get("title", "Hiring Lead")})<br/>'
            + (f'Work Email Candidate: <a href="mailto:{mgr_email}">{mgr_email}</a><br/>' if mgr_email else "")
            + (f'LinkedIn Lookup: <a href="{mgr_linkedin}">{mgr_linkedin}</a>' if mgr_linkedin else "")
            + "</div>"
        )

    subject = f"Application Bundle Ready: {job_title} at {company_name}"
    html_content = (
        f"<!DOCTYPE html><html><body style='font-family:Arial,sans-serif;color:#1e293b;background:#f8fafc;padding:24px;'>"
        f"<div style='max-width:600px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;'>"
        f"<h2 style='margin-top:0;color:#0f172a;'>Application Package for {clean_candidate}</h2>"
        f"<p>Attached is the tailored, white-labeled application bundle for <strong>{job_title}</strong> at <strong>{company_name}</strong>.</p>"
        f"{apply_cta}{mgr_block}"
        f"<p style='font-size:12px;color:#64748b;margin-top:20px;'>Attachments: Tailored CV (PDF &amp; DOCX), STAR Cover Letter (PDF &amp; DOCX), and Interview Prep Pack (PDF).</p>"
        f"</div></body></html>"
    )

    can_resend_proxy = _has_verified_resend_sender() or email.strip().lower() == CHEF_OWNER_EMAIL

    if is_smtp_configured() and not can_resend_proxy:
        if send_smtp_email(
            to_email=email,
            subject=subject,
            html_content=html_content,
            attachments=attachments,
        ):
            return True

    if is_resend_configured():
        try:
            resend.api_key = settings.RESEND_API_KEY.strip()
            resend_from = _resend_from_address()
            if "FLEXIR" in resend_from.upper():
                resend_from = resend_from.replace("FLEXIR.AI", "Career Package")
            resend.Emails.send({
                "from": resend_from,
                "to": [email],
                "subject": subject,
                "html": html_content,
                "attachments": attachments,
            })
            logger.info(f"White-label proxy bundle sent via Resend to {email} for {application_id}")
            return True
        except Exception as exc:
            logger.warning(f"Resend proxy bundle dispatch failed ({exc}). Trying Gmail SMTP.")

    if is_smtp_configured():
        if send_smtp_email(
            to_email=email,
            subject=subject,
            html_content=html_content,
            attachments=attachments,
        ):
            return True

    logger.info(f"White-label proxy bundle prepared for {email} ({application_id}, {len(attachments)} attachments)")
    return True


class EmailService:
    @staticmethod
    def send_otp_email(email: str, code: str) -> bool:
        return send_otp_email(email, code)

    @staticmethod
    def send_proxy_application_bundle(
        email: str,
        application_id: str,
        assets: list = None,
        job_info: Optional[Dict[str, Any]] = None,
        candidate_name: str = "Candidate",
        photo_data: Optional[str] = None,
        manager_info: Optional[Dict[str, Any]] = None,
    ) -> bool:
        return send_proxy_application_bundle(
            email=email,
            application_id=application_id,
            assets=assets,
            job_info=job_info,
            candidate_name=candidate_name,
            photo_data=photo_data,
            manager_info=manager_info,
        )

    @staticmethod
    def send_package_email(
        email: str,
        application_id: str,
        assets: list = None,
        job_info: Optional[Dict[str, Any]] = None,
        manager_info: Optional[Dict[str, Any]] = None,
        has_unlocked_manager: bool = False,
        candidate_name: str = "Candidate",
        photo_data: Optional[str] = None,
    ) -> bool:
        return send_package_email(
            email=email,
            application_id=application_id,
            assets=assets,
            job_info=job_info,
            manager_info=manager_info,
            has_unlocked_manager=has_unlocked_manager,
            candidate_name=candidate_name,
            photo_data=photo_data,
        )

    @staticmethod
    def send_outreach_email(
        to_email: str,
        subject: str,
        body_text: str,
        from_email: Optional[str] = None,
        unsubscribe_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Dispatches direct recruiter/manager outreach with GDPR unsubscribe footer.
        Provider order: SendGrid -> Mailgun -> Resend -> Gmail SMTP -> Mock preview.
        """
        import requests as _requests

        footer_url = unsubscribe_url or f"{settings.FRONTEND_URL.rstrip('/')}/settings"
        full_text = f"{body_text.strip()}\n\n---\nIf you prefer not to receive direct career outreach, opt out here: {footer_url}"
        html_body = "".join(f"<p>{line}</p>" for line in full_text.split("\n") if line.strip())

        sg_key = (getattr(settings, "SENDGRID_API_KEY", "") or "").strip()
        sg_from = from_email or (getattr(settings, "SENDGRID_FROM_EMAIL", "") or "").strip() or (getattr(settings, "SMTP_USER", "") or "outreach@flexir.ai")
        if sg_key and not sg_key.startswith(("mock_", "test_")):
            try:
                r = _requests.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={"Authorization": f"Bearer {sg_key}", "Content-Type": "application/json"},
                    json={
                        "personalizations": [{"to": [{"email": to_email}]}],
                        "from": {"email": sg_from},
                        "subject": subject,
                        "content": [
                            {"type": "text/plain", "value": full_text},
                            {"type": "text/html", "value": html_body},
                        ],
                    },
                    timeout=10,
                )
                if r.status_code in (200, 202):
                    return {"sent": True, "provider": "sendgrid"}
            except Exception as exc:
                logger.warning(f"SendGrid outreach failed: {exc}")

        mg_key = (getattr(settings, "MAILGUN_API_KEY", "") or "").strip()
        mg_domain = (getattr(settings, "MAILGUN_DOMAIN", "") or "").strip()
        if mg_key and mg_domain:
            try:
                r = _requests.post(
                    f"https://api.mailgun.net/v3/{mg_domain}/messages",
                    auth=("api", mg_key),
                    data={
                        "from": f"FLEXIR.AI <postmaster@{mg_domain}>",
                        "to": [to_email],
                        "subject": subject,
                        "text": full_text,
                        "html": html_body,
                    },
                    timeout=10,
                )
                if r.status_code == 200:
                    return {"sent": True, "provider": "mailgun"}
            except Exception as exc:
                logger.warning(f"Mailgun outreach failed: {exc}")

        if is_resend_configured():
            try:
                resend.api_key = settings.RESEND_API_KEY
                resend.Emails.send({
                    "from": _resend_from_address(),
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                })
                return {"sent": True, "provider": "resend"}
            except Exception as exc:
                logger.warning(f"Resend outreach failed: {exc}")

        # NEVER auto-send cold outreach through app SMTP_USER (chefanshid@gmail.com);
        # keep SMTP_USER strictly reserved for OTPs and 5-file user bundles.
        return {"sent": False, "provider": "user_gmail_handoff"}


email_service = EmailService()
