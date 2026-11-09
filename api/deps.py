"""
api/deps.py
-----------
Authentication dependencies and profile validators using PyJWT.
"""

from typing import Generator
from uuid import UUID
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import Profile, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    db: Session = Depends(get_db), 
    token: str = Depends(oauth2_scheme)
) -> User:
    """Decodes JWT token and retrieves the authenticated User."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials or token expired",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id_str: str = payload.get("sub")
        if not user_id_str:
            raise credentials_exception
        user_id = UUID(user_id_str)
    except (jwt.PyJWTError, ValueError):
        raise credentials_exception
    
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Account is inactive or disabled"
        )

    # Superuser guarantee for platform admin chefanshid@gmail.com
    if user.email and user.email.lower() == "chefanshid@gmail.com":
        from datetime import datetime, timezone
        from enums import PlanType
        needs_commit = False
        if not user.is_superuser:
            user.is_superuser = True
            needs_commit = True
        if user.subscription_tier != PlanType.PRO_MONTHLY:
            user.subscription_tier = PlanType.PRO_MONTHLY
            needs_commit = True
        if user.vacancy_credits < 9999:
            user.vacancy_credits = 9999
            needs_commit = True
        if user.contact_credits < 9999:
            user.contact_credits = 9999
            needs_commit = True
        if user.credits < 9999:
            user.credits = 9999
            needs_commit = True
        if not user.subscription_expires_at or user.subscription_expires_at.year < 2090:
            user.subscription_expires_at = datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
            needs_commit = True
        if needs_commit:
            try:
                db.commit()
                db.refresh(user)
            except Exception:
                db.rollback()
        
    return user


def get_current_user_profile(
    current_user: User = Depends(get_current_user),
) -> Profile:
    """
    Ensures the user has completed their intake questionnaire 
    before allowing access to MatcherBot or PrepBot endpoints.
    """
    if not current_user.profile or current_user.profile.completion_percentage < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incomplete candidate profile. Please complete the questionnaire first.",
        )
    return current_user.profile


def get_current_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Restricts access to administrative endpoints.
    Allows users with is_admin=True, is_superuser=True, or corporate admin emails.
    """
    is_admin = (
        getattr(current_user, "is_admin", False)
        or getattr(current_user, "is_superuser", False)
        or (current_user.email and (current_user.email.startswith("admin") or current_user.email.lower() == "chefanshid@gmail.com"))
    )
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required.",
        )
    return current_user


