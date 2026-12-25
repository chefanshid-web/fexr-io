"""
api/v1/auth.py
--------------
Authentication endpoints:
  - POST /auth/register    -> Password registration with signup bonus credit
  - POST /auth/login       -> OAuth2 form-data password login
  - POST /auth/login/json  -> JSON body password login
  - POST /auth/request-otp -> Generate 6-digit OTP and send via email service
  - POST /auth/verify-otp  -> Verify OTP code, provision/login user, return JWT + admin status
  - POST /auth/google      -> Google OAuth ID token authentication
  - GET  /auth/me          -> Authenticated user details & credits balance
"""

from datetime import datetime, timedelta, timezone
import logging
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.deps import get_current_user, guarantee_superuser_if_admin_email
from config import settings
from database import get_db
from models import OTPCode, User
from schemas import (
    GoogleAuthRequest,
    LogoutRequest,
    OTPRequest,
    OTPResponse,
    OTPVerify,
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from services import credit_service
from services.auth_service import (
    create_access_token,
    create_refresh_token,
    get_password_hash,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from services.email_service import send_otp_email
from services.activity_service import record_activity_event
from services.rate_limiter import enforce_rate_limit, extract_client_ip, rate_limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_token_response(user: User, db: Session, is_new_user: bool = False) -> TokenResponse:
    """Issues JWT access and refresh tokens with role and Super-Admin flags."""
    token = create_access_token(subject=str(user.id))
    refresh_tok = create_refresh_token(db=db, user_id=user.id)
    return TokenResponse(
        access_token=token,
        refresh_token=refresh_tok,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        is_admin=user.is_admin,
        is_super_admin=user.is_super_admin,
        role=user.role,
        email=user.email,
        is_new_user=is_new_user,
    )


def _dispatch_admin_login_otp(user: User, db: Session) -> TokenResponse:
    """Generates, persists, and emails a 6-digit OTP strictly for Super-Admin 2FA."""
    now = datetime.now(timezone.utc)
    code = f"{secrets.randbelow(900000) + 100000}"
    code_hash = get_password_hash(code)
    expires_at = now + timedelta(minutes=10)

    otp_record = OTPCode(
        email=user.email.lower().strip(),
        code_hash=code_hash,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(otp_record)
    db.commit()

    sent_ok = send_otp_email(user.email, code)
    if not sent_ok:
        db.delete(otp_record)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send admin verification email right now. Please try again in a minute.",
        )

    db.query(OTPCode).filter(
        func.lower(OTPCode.email) == func.lower(user.email),
        OTPCode.is_used == False, OTPCode.id != otp_record.id,
    ).update({"is_used": True}, synchronize_session=False)

    db.commit()
    is_prod = getattr(settings, "ENVIRONMENT", "").lower() == "production"
    has_resend = bool(getattr(settings, "RESEND_API_KEY", "") and not getattr(settings, "RESEND_API_KEY", "").startswith("re_your_key"))
    has_smtp = bool(getattr(settings, "SMTP_USER", "") and getattr(settings, "SMTP_APP_PASSWORD", ""))
    dev_otp_val = None if (is_prod or has_resend or has_smtp) else code

    return TokenResponse(
        access_token=None,
        refresh_token=None,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        is_admin=True,
        is_super_admin=user.is_super_admin,
        role=user.role,
        requires_otp=True,
        email=user.email,
        message="Admin verification code sent to your email. Enter the 6-digit OTP to continue.",
        dev_otp=dev_otp_val,
    )


def _authenticate_password_user(normalized_email: str, password: str, db: Session) -> TokenResponse:
    """Authenticates email/password credentials; requires emailed OTP 2FA only for ADMIN_EMAIL."""
    user = db.query(User).filter(func.lower(User.email) == func.lower(normalized_email)).first()
    admin_target = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
    is_admin_target = normalized_email == admin_target

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or disabled.",
        )

    # Legacy passwordless admin account: allow email OTP verification to confirm initial password
    if is_admin_target and not user.hashed_password:
        if len(password) < 6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Password must be at least 6 characters.",
            )
        user = guarantee_superuser_if_admin_email(user, db)
        return _dispatch_admin_login_otp(user, db)

    if not user.hashed_password or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if is_admin_target or user.role == "admin" or user.is_superuser:
        user = guarantee_superuser_if_admin_email(user, db)

    # Admin requires emailed OTP 2FA; regular users sign in directly with password
    if is_admin_target:
        return _dispatch_admin_login_otp(user, db)

    record_activity_event(db, "sign_in", user_id=user.id)
    return _issue_token_response(user, db)


def attach_referrer_if_valid(db: Session, user: User, referral_code: Optional[str]) -> None:
    """Associates a newly registered user with a valid referrer code (never self-referral)."""
    code = (referral_code or "").strip().upper()
    if not code or getattr(user, "referred_by_user_id", None) is not None:
        return
    referrer = db.query(User).filter(func.upper(User.referral_code) == code).first()
    if not referrer or referrer.id == user.id:
        return
    user.referred_by_user_id = referrer.id
    db.commit()
    db.refresh(user)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    """
    Registers a new candidate account, grants 1 signup bonus credit,
    and logs the initial transaction in the credit ledger.
    """
    enforce_rate_limit(request, scope="auth_register", limit=15, window_seconds=300)
    normalized_email = user_in.email.lower().strip()

    if db.query(User).filter(func.lower(User.email) == func.lower(normalized_email)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    admin_target = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
    is_super_admin_email = normalized_email == admin_target

    # 1. Initialize user with 0 credits so ledger is 100% accurate
    new_user = User(
        email=normalized_email,
        hashed_password=get_password_hash(user_in.password),
        auth_provider="email",
        role="admin" if is_super_admin_email else "user",
        is_superuser=is_super_admin_email,
        credits=0,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    record_activity_event(db, "sign_up", user_id=new_user.id)
    record_activity_event(db, "signup_completed", user_id=new_user.id)
    attach_referrer_if_valid(db, new_user, getattr(user_in, "referral_code", None))

    # 2. Grant 1 welcome credit via ledger service (updates user.credits to 1)
    try:
        credit_service.grant_credits(
            db=db,
            user=new_user,
            amount=1,
            reason="signup_bonus",
            reference_id=str(new_user.id),
        )
    except Exception as e:
        logger.error(f"Failed to grant signup bonus credits to user {new_user.id}: {e}", exc_info=True)

    if is_super_admin_email:
        new_user = guarantee_superuser_if_admin_email(new_user, db)
        return _dispatch_admin_login_otp(new_user, db)

    return _issue_token_response(new_user, db)


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Accepts both JSON ({email, password}) and OAuth2 form-data (username/email, password)."""
    enforce_rate_limit(request, scope="auth_login", limit=25, window_seconds=300)
    content_type = (request.headers.get("content-type") or "").lower()
    try:
        if "application/json" in content_type:
            raw = await request.json()
            if not isinstance(raw, dict):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Invalid JSON request body.",
                )
            credentials = UserLogin.model_validate(raw)
        else:
            form = await request.form()
            email_val = str(form.get("username") or form.get("email") or "").strip()
            pw_val = str(form.get("password") or "")
            credentials = UserLogin(email=email_val, password=pw_val)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid login payload.",
        )

    return _authenticate_password_user(credentials.email.lower().strip(), credentials.password, db)


@router.post("/login/json", response_model=TokenResponse)
def login_json(
    credentials: UserLogin,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Alternative JSON body login endpoint for single-page applications."""
    enforce_rate_limit(request, scope="auth_login", limit=25, window_seconds=300)
    return _authenticate_password_user(credentials.email.lower().strip(), credentials.password, db)


class _RateLimitCompatShim:
    """Backward-compatible shim so tests calling _ip_rate_limits.clear() reset the shared limiter."""

    def clear(self) -> None:
        rate_limiter.clear()


_ip_rate_limits = _RateLimitCompatShim()


def _extract_client_ip(request: Request) -> str:
    """Resolve originating client IP behind Render/Cloudflare reverse proxies."""
    return extract_client_ip(request)


@router.post("/request-otp", response_model=OTPResponse)
def request_otp(
    payload: OTPRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> OTPResponse:
    """
    Generates a secure 6-digit one-time password (OTP), saves it to the database,
    and dispatches it to the candidate's email address.
    Protected by per-email cooldown, per-email window quota, and per-IP rate limiting.
    """
    normalized_email = payload.email.lower().strip()
    admin_target = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
    if normalized_email == admin_target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin verification code is sent automatically after password sign-in.",
        )
    if not (normalized_email.endswith("@gmail.com") or normalized_email.endswith("@googlemail.com")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid Gmail address (@gmail.com) for verification code delivery.",
        )
    now = datetime.now(timezone.utc)

    # Rate limiting (exempting configured platform superuser)
    if normalized_email != admin_target:
        # 1. Per-IP Rate Limiting (max 10 requests per minute) via bounded sliding window
        client_ip = _extract_client_ip(request)
        if client_ip != "unknown":
            rate_limiter.check(
                key=f"otp_request_ip:{client_ip}",
                limit=10,
                window_seconds=60,
                detail="Too many verification requests from this network. Please wait a moment before trying again.",
            )
    
        # 2. Per-Email Cooldown Rate Limiting (e.g. 60 seconds)
        recent_otp = (
            db.query(OTPCode)
            .filter(func.lower(OTPCode.email) == func.lower(normalized_email))
            .order_by(OTPCode.created_at.desc())
            .first()
        )
        if recent_otp and recent_otp.created_at:
            created_at = recent_otp.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            elapsed = (now - created_at).total_seconds()
            if elapsed < settings.OTP_COOLDOWN_SECONDS:
                retry_after = max(1, int(settings.OTP_COOLDOWN_SECONDS - elapsed))
                logger.warning(
                    f"Rate limit exceeded for OTP request ({normalized_email}): "
                    f"{elapsed:.1f}s since last request (cooldown: {settings.OTP_COOLDOWN_SECONDS}s)"
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Please wait {retry_after} seconds before requesting another verification code.",
                    headers={"Retry-After": str(retry_after)},
                )
    
        # 3. Per-Email Window Quota (max 5 requests per 15 minutes)
        window_start = now - timedelta(minutes=settings.OTP_WINDOW_MINUTES)
        recent_count = (
            db.query(OTPCode)
            .filter(
                func.lower(OTPCode.email) == func.lower(normalized_email),
                OTPCode.created_at >= window_start,
            )
            .count()
        )
        if recent_count >= settings.OTP_MAX_PER_WINDOW:
            retry_after = settings.OTP_WINDOW_MINUTES * 60
            logger.warning(
                f"Rate limit window quota exceeded for OTP request ({normalized_email}): "
                f"{recent_count} requests in the last {settings.OTP_WINDOW_MINUTES} minutes"
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many verification code requests. Please wait {settings.OTP_WINDOW_MINUTES} minutes before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
    
    # Generate 6-digit cryptographic random code
    code = f"{secrets.randbelow(900000) + 100000}"
    code_hash = get_password_hash(code)
    expires_at = now + timedelta(minutes=10)

    # Save new OTP record and send email BEFORE invalidating prior valid OTPs
    otp_record = OTPCode(
        email=normalized_email,
        code_hash=code_hash,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(otp_record)
    db.commit()

    # Send OTP email
    sent_ok = send_otp_email(normalized_email, code)
    if not sent_ok:
        # Roll back failed OTP attempt so the user is not locked behind cooldown/quota
        db.delete(otp_record)
        db.commit()
        logger.error(
            f"OTP delivery failed across all configured providers for {normalized_email}. "
            "Verify SMTP_USER/SMTP_APP_PASSWORD or a verified RESEND_FROM_EMAIL domain on server."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send verification email right now. Please try again in a minute.",
        )

    # Invalidate older unused codes only after new OTP has been delivered
    db.query(OTPCode).filter(
        func.lower(OTPCode.email) == func.lower(normalized_email),
        OTPCode.is_used == False,
        OTPCode.id != otp_record.id,
    ).update({"is_used": True}, synchronize_session=False)
    db.commit()

    # In dev mode when real email credentials are not configured, expose dev_otp for instant local login
    dev_otp_val = None
    is_prod = getattr(settings, "ENVIRONMENT", "").lower() == "production"
    has_resend = bool(getattr(settings, "RESEND_API_KEY", "") and not getattr(settings, "RESEND_API_KEY", "").startswith("re_your_key"))
    has_smtp = bool(getattr(settings, "SMTP_USER", "") and getattr(settings, "SMTP_APP_PASSWORD", ""))

    if not is_prod and not (has_resend or has_smtp):
        dev_otp_val = code

    return OTPResponse(
        message="A 6-digit verification code has been sent to your email.",
        email=normalized_email,
        dev_otp=dev_otp_val,
    )


@router.post("/verify-otp", response_model=TokenResponse)
def verify_otp(
    payload: OTPVerify,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    Verifies the submitted 6-digit OTP code against the database.
    If valid, provisions a new candidate (or logs in existing user) and returns an access token.
    """
    normalized_email = payload.email.lower().strip()
    submitted_code = payload.code.strip()
    now = datetime.now(timezone.utc)

    # Brute-force guard on 6-digit OTP (per-IP + per-email)
    enforce_rate_limit(
        request,
        scope="otp_verify_ip",
        limit=15,
        window_seconds=900,
        detail="Too many verification attempts. Please request a fresh code after a few minutes.",
    )
    rate_limiter.check(
        key=f"otp_verify_email:{normalized_email}",
        limit=10,
        window_seconds=900,
        detail="Too many failed code attempts for this email. Please wait 15 minutes before trying again.",
    )

    # Fetch active, unexpired, unused OTP records for email
    records = (
        db.query(OTPCode)
        .filter(
            func.lower(OTPCode.email) == func.lower(normalized_email),
            OTPCode.is_used == False,
            OTPCode.expires_at > now,
        )
        .order_by(OTPCode.created_at.desc())
        .all()
    )

    matching_record: Optional[OTPCode] = None
    for r in records:
        if verify_password(submitted_code, r.code_hash):
            matching_record = r
            break

    if not matching_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP code.",
        )

    claimed = db.query(OTPCode).filter(
        OTPCode.id == matching_record.id, OTPCode.is_used.is_(False),
        OTPCode.expires_at > datetime.now(timezone.utc),
    ).update({"is_used": True}, synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise HTTPException(400, "Invalid or expired OTP code.")
    db.commit()

    # Find or provision user
    admin_target = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").lower()
    is_admin_user = normalized_email == admin_target
    user_role = "admin" if is_admin_user else "user"

    user = db.query(User).filter(func.lower(User.email) == func.lower(normalized_email)).first()
    is_new_user = user is None
    if not user:
        user = User(
            email=normalized_email,
            auth_provider="otp",
            email_verified=True,
            role=user_role,
            is_superuser=is_admin_user,
            credits=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        attach_referrer_if_valid(db, user, getattr(payload, "referral_code", None))

        # Grant 1 signup bonus credit for new user
        try:
            credit_service.grant_credits(
                db=db,
                user=user,
                amount=1,
                reason="signup_bonus",
                reference_id=str(user.id),
            )
        except Exception as e:
            logger.error(f"Failed to grant signup bonus credits to user {user.id}: {e}", exc_info=True)
    else:
        user.email_verified = True
        if not user.hashed_password and payload.password:
            user.hashed_password = get_password_hash(payload.password)
        if is_admin_user:
            user.role = "admin"
            user.is_superuser = True
        db.commit()
        db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or disabled.",
        )

    user = guarantee_superuser_if_admin_email(user, db)
    record_activity_event(
        db,
        "sign_up" if is_new_user else "sign_in",
        user_id=user.id,
    )
    if is_new_user:
        record_activity_event(db, "signup_completed", user_id=user.id)
        db.commit()
    token = create_access_token(subject=str(user.id))
    refresh_tok = create_refresh_token(db=db, user_id=user.id)
    return TokenResponse(
        access_token=token,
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
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    Authenticates a user using Google OAuth ID Token via auth_google service.
    Accepts valid Google ID tokens or development mock tokens,
    provisions new Google candidates with 1 free credit, and returns JWT.
    """
    enforce_rate_limit(request, scope="auth_google", limit=25, window_seconds=300)
    from api.v1.auth_google import verify_and_login_google
    return verify_and_login_google(payload.token, db, referral_code=payload.referral_code)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    Exchanges an active 7-day refresh token for a new 60-minute JWT access token
    and a rotated 7-day refresh token.
    """
    user, new_access_token, new_refresh_token = rotate_refresh_token(
        db=db,
        token_str=payload.refresh_token.strip(),
    )
    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        is_admin=user.is_admin,
        is_super_admin=user.is_super_admin,
        role=user.role,
        email=user.email,
    )


@router.post("/logout")
def logout(
    payload: Optional[LogoutRequest] = None,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """
    Revokes the provided 7-day refresh token in the database upon user logout.
    """
    if payload and payload.refresh_token:
        revoke_refresh_token(db=db, token_str=payload.refresh_token.strip())

    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Returns the authenticated user's account details, credits, and referral stats."""
    if not getattr(current_user, "referral_code", None):
        current_user.referral_code = f"FX{secrets.token_hex(3).upper()}"
        db.commit()
        db.refresh(current_user)
    ref_count = db.query(User).filter(User.referred_by_user_id == current_user.id).count()
    resp = UserResponse.model_validate(current_user)
    resp.referral_count = ref_count
    return resp
