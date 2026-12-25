"""
services/auth_service.py
------------------------
Password hashing and JWT/Refresh token generation for FLEXIR.AI.
Supports short-lived JWT access tokens (60 min) and database-backed long-lived refresh tokens (7 days).
"""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any, Optional, Tuple
import uuid

from fastapi import HTTPException, status
import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from config import settings
from models import RefreshToken, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain password against the stored bcrypt hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Generates a bcrypt hash for the provided password."""
    return pwd_context.hash(password)


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """Creates a signed HS256 JWT access token (short-lived: 60 minutes)."""
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(db: Session, user_id: uuid.UUID) -> str:
    """
    Creates a cryptographically secure 7-day opaque refresh token,
    persists it to the database, and returns the raw token string.
    """
    token_str = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    refresh_token = RefreshToken(
        user_id=user_id,
        token=token_str,
        expires_at=expires_at,
        is_revoked=False,
    )
    db.add(refresh_token)
    db.commit()
    return token_str


def rotate_refresh_token(db: Session, token_str: str) -> Tuple[User, str, str]:
    """
    Validates an incoming 7-day refresh token against the database.
    If valid and active, revokes it (token rotation) and issues:
      1. A new 60-minute JWT access token
      2. A new rotated 7-day refresh token
    Returns (user, new_access_token, new_refresh_token).
    """
    now = datetime.now(timezone.utc)

    record = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.token == token_str,
            RefreshToken.is_revoked == False,
        )
        .first()
    )

    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked refresh token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check expiration (handle naive/aware timezone comparison)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        record.is_revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Look up associated user
    user = db.query(User).filter(User.id == record.user_id).first()
    if not user or not user.is_active:
        record.is_revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found.",
        )

    # Token rotation: invalidate old token
    if not db.query(RefreshToken).filter(
        RefreshToken.token == token_str, RefreshToken.is_revoked.is_(False)
    ).update({"is_revoked": True}, synchronize_session="fetch"):
        db.rollback()
        raise HTTPException(401, "Refresh token already revoked")

    # Issue new refresh token & access token
    new_refresh_token = create_refresh_token(db=db, user_id=user.id)
    new_access_token = create_access_token(subject=str(user.id))

    return user, new_access_token, new_refresh_token


def revoke_refresh_token(db: Session, token_str: str) -> bool:
    """Revokes a refresh token in the database upon logout."""
    record = db.query(RefreshToken).filter(RefreshToken.token == token_str).first()
    if record:
        record.is_revoked = True
        db.commit()
        return True
    return False

