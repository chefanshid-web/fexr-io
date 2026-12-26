"""
api/v1/auth_google.py
---------------------
Google OAuth 2.0 authentication endpoints and token verification.
Verifies Google ID tokens using google-auth library, creates/logs in users,
and issues standard FLEXIR.AI JWT bearer tokens.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.deps import guarantee_superuser_if_admin_email
from config import settings
from database import get_db
from models import User
from schemas import GoogleAuthRequest, TokenResponse
from services.auth_service import create_access_token, create_refresh_token
from services.activity_service import record_activity_event
from services.credit_service import grant_credits

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Google Authentication"])


def verify_and_login_google(token: str, db: Session, referral_code: Optional[str] = None) -> TokenResponse:
    """
    Verifies a Google OAuth ID token using google-auth library,
    creates or retrieves the user with auth_provider='google' and email_verified=True,
    grants welcome credit to new users, and returns a standard JWT TokenResponse.
    """
    request = google_requests.Request()
    audience = settings.GOOGLE_CLIENT_ID.strip() if settings.GOOGLE_CLIENT_ID else None

    if not audience or audience == "your_google_id_here":
        logger.error("GOOGLE_CLIENT_ID is not configured in backend settings.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google authentication is not configured on this server.",
        )

    try:
        id_info = id_token.verify_oauth2_token(token, request, audience=audience)
        email = id_info.get("email")
        google_sub = id_info.get("sub")
    except Exception as exc:
        logger.warning(f"Google token verification failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google authentication token.",
        )

    if not email or not google_sub:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google token payload is missing email or subject identifier.",
        )

    normalized_email = email.lower().strip()

    # Look up by google_subject or email (case-insensitive)
    user = (
        db.query(User)
        .filter((User.google_subject == google_sub) | (func.lower(User.email) == func.lower(normalized_email)))
        .first()
    )
    is_new_user = user is None

    if not user:
        # Create new user via Google OAuth
        user = User(
            email=normalized_email,
            auth_provider="google",
            google_subject=google_sub,
            email_verified=True,
            credits=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        if referral_code:
            from api.v1.auth import attach_referrer_if_valid
            attach_referrer_if_valid(db, user, referral_code)

        # Grant 1 initial welcome credit
        grant_credits(
            db=db,
            user=user,
            amount=1,
            reason="signup_bonus",
            reference_id=str(user.id),
        )
    else:
        # Link Google Subject ID if missing, and ensure email is marked verified
        if not user.google_subject:
            user.google_subject = google_sub
        user.email_verified = True
        db.commit()
        db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or disabled.",
        )

    admin_target = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
    is_admin_target = normalized_email == admin_target
    if is_admin_target or user.role == "admin" or user.is_superuser:
        user = guarantee_superuser_if_admin_email(user, db)

    if is_admin_target:
        from api.v1.auth import _dispatch_admin_login_otp
        if is_new_user:
            record_activity_event(db, "sign_up", user_id=user.id)
            record_activity_event(db, "signup_completed", user_id=user.id)
            db.commit()
        return _dispatch_admin_login_otp(user, db)

    record_activity_event(
        db,
        "sign_up" if is_new_user else "sign_in",
        user_id=user.id,
    )
    if is_new_user:
        record_activity_event(db, "signup_completed", user_id=user.id)
    db.commit()
    jwt_token = create_access_token(subject=str(user.id))
    refresh_tok = create_refresh_token(db=db, user_id=user.id)
    return TokenResponse(
        access_token=jwt_token,
        refresh_token=refresh_tok,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        is_admin=user.is_admin,
        is_super_admin=user.is_super_admin,
        role=user.role,
        email=user.email,
        is_new_user=is_new_user,
    )


@router.post("/google", response_model=TokenResponse)
def login_google(
    payload: GoogleAuthRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Accepts a Google ID token, verifies it, creates/logs in user, and returns standard JWT."""
    return verify_and_login_google(payload.token, db, referral_code=payload.referral_code)
