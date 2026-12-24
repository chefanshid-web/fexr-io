"""
models.py
---------
SQLAlchemy 2.0 Declarative Models for FLEXIR.AI.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
# Enable SQLite compatibility for JSONB in local development
SQLiteTypeCompiler.visit_JSONB = lambda self, type_, **kw: "JSON"
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, synonym

from enums import (
    ApplicationStatus,
    AssessmentType,
    CandidateStage,
    GCCCountry,
    PaymentProvider,
    PaymentStatus,
    PlanType,
    RecruiterJobStatus,
)


class Base(DeclarativeBase):
    """Base model with JSONB serializer support for PostgreSQL."""
    type_annotation_map = {
        dict[str, Any]: JSONB,
        list[dict[str, Any]]: JSONB,
        list[str]: JSONB,
    }


def _generate_referral_code() -> str:
    """Generates a unique short uppercase referral code."""
    return f"FX{secrets.token_hex(3).upper()}"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(50), default="email", nullable=False)
    google_subject: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    credits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vacancy_credits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    contact_credits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    free_unlocks_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    referral_code: Mapped[str] = mapped_column(
        String(16), unique=True, index=True, nullable=False, default=_generate_referral_code
    )
    referred_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    referral_rewarded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @property
    def is_super_admin(self) -> bool:
        """Returns True ONLY if user email matches settings.ADMIN_EMAIL (God Mode owner)."""
        from config import settings
        admin_email = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").strip().lower()
        return bool(self.email and self.email.strip().lower() == admin_email)

    @property
    def is_admin(self) -> bool:
        """Returns True if user has superuser privileges or corporate admin credentials."""
        from config import settings
        admin_email = getattr(settings, "ADMIN_EMAIL", "chefanshid@gmail.com").lower()
        return bool(
            self.role == "admin"
            or self.is_superuser
            or (self.email and self.email.lower() == admin_email)
        )

    @is_admin.setter
    def is_admin(self, value: bool) -> None:
        self.is_superuser = bool(value)
        if value:
            self.role = "admin"
        elif self.role == "admin":
            self.role = "user"

    @property
    def wallet_balance(self) -> float:
        """Wallet balance corresponding to remaining vacancy credits."""
        return float(self.vacancy_credits if self.vacancy_credits is not None else self.credits)
    
    # Subscriptions
    subscription_tier: Mapped[PlanType] = mapped_column(
        SQLEnum(PlanType), default=PlanType.FREE, nullable=False
    )
    subscription_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    profile: Mapped[Optional["Profile"]] = relationship("Profile", back_populates="user", uselist=False)
    job_postings: Mapped[List["JobPosting"]] = relationship("JobPosting", back_populates="user")
    job_applications: Mapped[List["JobApplication"]] = relationship("JobApplication", back_populates="user")
    transactions: Mapped[List["PaymentTransaction"]] = relationship("PaymentTransaction", back_populates="user")
    credit_ledger: Mapped[List["CreditLedger"]] = relationship("CreditLedger", back_populates="user")
    community_posts: Mapped[List["CommunityPost"]] = relationship("CommunityPost", back_populates="user")
    unlock_transactions: Mapped[List["UnlockTransaction"]] = relationship("UnlockTransaction", back_populates="user")
    support_tickets: Mapped[List["SupportTicket"]] = relationship("SupportTicket", back_populates="user")
    email_delivery_logs: Mapped[List["EmailDeliveryLog"]] = relationship("EmailDeliveryLog", back_populates="user")
    notification_preferences: Mapped[Optional["NotificationPreferences"]] = relationship(
        "NotificationPreferences", back_populates="user", uselist=False
    )
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )
    recruiter_profile: Mapped[Optional["RecruiterProfile"]] = relationship(
        "RecruiterProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    recruiter_jobs: Mapped[List["RecruiterJob"]] = relationship(
        "RecruiterJob", back_populates="recruiter", cascade="all, delete-orphan"
    )
    recruiter_candidate_links: Mapped[List["RecruiterCandidate"]] = relationship(
        "RecruiterCandidate", foreign_keys="RecruiterCandidate.candidate_user_id", back_populates="candidate"
    )


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    
    first_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    current_location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    portfolio_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_countries: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    target_country: Mapped[str] = mapped_column(String(10), default="AE", nullable=False)
    nationality: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    visa_status: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notice_period_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_fresher: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    # Target positioning & career pivots
    target_job_title: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    target_company_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    target_industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    transferable_skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    
    # Structured normalized candidate data
    skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    experience: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    education: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    raw_intake_answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    photo_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    completion_percentage: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Lifelong Career Vault fields (Phase 2)
    headline: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    work_history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    education_history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    availability: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    public_slug: Mapped[Optional[str]] = mapped_column(String(100), unique=True, nullable=True, index=True)
    is_public_card: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # One-time CV download entitlement. Viewing the default CV in-app is free
    # forever; exporting it as a file requires this flag.
    cv_download_unlocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cv_unlocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="profile")

    @property
    def photo_mode(self) -> str:
        raw = self.raw_intake_answers if isinstance(self.raw_intake_answers, dict) else {}
        stored_mode = str(raw.get("photo_mode") or "").strip().lower()
        if stored_mode == "none":
            return "none"
        if stored_mode in ("original", "uploaded") and self.photo_data:
            return stored_mode
        return "original" if self.photo_data else "none"

    @property
    def verified_profile(self) -> Optional[dict[str, Any]]:
        raw = self.raw_intake_answers if isinstance(self.raw_intake_answers, dict) else {}
        vp = raw.get("verified_profile")
        return vp if isinstance(vp, dict) else None


class JobPosting(Base):
    __tablename__ = "job_postings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(50), default="paste", nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    description_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_keywords: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="job_postings")
    applications: Mapped[List["JobApplication"]] = relationship("JobApplication", back_populates="job_posting")


class JobApplication(Base):
    __tablename__ = "job_applications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        SQLEnum(ApplicationStatus), default=ApplicationStatus.ANALYZING, nullable=False
    )
    fit_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    ats_keyword_coverage: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    score_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, default=None)
    matched_skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    missing_skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    predicted_assessments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    line_manager_info: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    has_unlocked_manager: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_unlocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unlocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    application_status: Mapped[str] = mapped_column(String(30), default="unlocked", nullable=False)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revision_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    has_manager_addon: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    apply_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def followup_due(self) -> bool:
        """True when marked 'applied' and applied_at is at least 3 days old."""
        if (self.application_status or "unlocked") != "applied" or not self.applied_at:
            return False
        applied_dt = self.applied_at
        if applied_dt.tzinfo is None:
            applied_dt = applied_dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - applied_dt) >= timedelta(days=3)

    user: Mapped["User"] = relationship("User", back_populates="job_applications")
    job_posting: Mapped["JobPosting"] = relationship("JobPosting", back_populates="applications")
    assets: Mapped[List["PreparedAsset"]] = relationship(
        "PreparedAsset", back_populates="application", cascade="all, delete-orphan"
    )
    unlock_transactions: Mapped[List["UnlockTransaction"]] = relationship(
        "UnlockTransaction", back_populates="application"
    )
    support_tickets: Mapped[List["SupportTicket"]] = relationship(
        "SupportTicket", back_populates="application"
    )
    email_delivery_logs: Mapped[List["EmailDeliveryLog"]] = relationship(
        "EmailDeliveryLog", back_populates="application"
    )


class PreparedAsset(Base):
    __tablename__ = "prepared_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False
    )
    asset_type: Mapped[str] = mapped_column(String(50), nullable=False)  # cv, cover_letter, prep_pack, brief
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    content_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    ats_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    application: Mapped["JobApplication"] = relationship("JobApplication", back_populates="assets")

    __table_args__ = (
        Index("ix_asset_app_type_current", "application_id", "asset_type", "is_current"),
    )


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    provider: Mapped[PaymentProvider] = mapped_column(SQLEnum(PaymentProvider), nullable=False)
    provider_transaction_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="AED", nullable=False)
    credits_granted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    purchase_tier: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    vacancy_credits_granted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    contact_credits_granted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    plan_type: Mapped[PlanType] = mapped_column(SQLEnum(PlanType), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        SQLEnum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    raw_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="transactions")


class CreditLedger(Base):
    __tablename__ = "credit_ledger"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # Positive for credit, negative for debit
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    wallet_type: Mapped[str] = mapped_column(String(20), default="vacancy", nullable=False)
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    reference_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="credit_ledger")


class CommunityPost(Base):
    __tablename__ = "community_posts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="community_posts")


class UnlockTransaction(Base):
    __tablename__ = "unlock_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending, success, refunded
    apollo_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    hunter_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="unlock_transactions")
    application: Mapped["JobApplication"] = relationship("JobApplication", back_populates="unlock_transactions")
    support_tickets: Mapped[List["SupportTicket"]] = relationship(
        "SupportTicket", back_populates="unlock_transaction"
    )


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True
    )
    unlock_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("unlock_transactions.id", ondelete="SET NULL"), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)  # open, resolved
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="support_tickets")
    application: Mapped[Optional["JobApplication"]] = relationship(
        "JobApplication", back_populates="support_tickets"
    )
    unlock_transaction: Mapped[Optional["UnlockTransaction"]] = relationship(
        "UnlockTransaction", back_populates="support_tickets"
    )


class OTPCode(Base):
    __tablename__ = "otp_codes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationPreferences(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    generation_complete_email: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    product_updates_email: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gcc_market_alerts: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="notification_preferences")


class EmailDeliveryLog(Base):
    __tablename__ = "email_delivery_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True
    )
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="sent", nullable=False)
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="email_delivery_logs")
    application: Mapped[Optional["JobApplication"]] = relationship(
        "JobApplication", back_populates="email_delivery_logs"
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")
class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_applications.id", ondelete="SET NULL"), index=True, nullable=True
    )
    target_role: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(30), default="executive", nullable=False)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    evaluations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    current_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    overall_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="in_progress", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CompanyBriefCache(Base):
    """14-day employer intelligence brief cache keyed by (normalized_company, country_code)."""
    __tablename__ = "company_brief_caches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    normalized_company: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    country_code: Mapped[str] = mapped_column(String(10), default="AE", nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brief_text: Mapped[str] = mapped_column(Text, nullable=False)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_company_brief_lookup", "normalized_company", "country_code"),
    )
class UserReview(Base):
    __tablename__ = "user_reviews"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_role: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="Dubai, UAE", nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    comments: Mapped[List["ReviewComment"]] = relationship(
        "ReviewComment",
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="ReviewComment.created_at.asc()",
    )


class ReviewComment(Base):
    __tablename__ = "review_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_reviews.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_badge: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    comment_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    review: Mapped["UserReview"] = relationship("UserReview", back_populates="comments")


# ==============================================================================
# RECRUITER PORTAL
# ==============================================================================

class RecruiterProfile(Base):
    """Company/employer profile for a user who posts jobs on the recruiter side."""

    __tablename__ = "recruiter_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    company_website: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    industry: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    company_size: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    about: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logo_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="recruiter_profile")


class RecruiterJob(Base):
    """A job vacancy posted by a recruiter/employer."""

    __tablename__ = "recruiter_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recruiter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    work_mode: Mapped[str] = mapped_column(String(30), default="onsite", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(30), default="full_time", nullable=False)
    seniority: Mapped[str] = mapped_column(String(30), default="mid", nullable=False)
    salary_min_aed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    salary_max_aed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requirements: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[RecruiterJobStatus] = mapped_column(
        SQLEnum(RecruiterJobStatus), default=RecruiterJobStatus.DRAFT, nullable=False
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    recruiter: Mapped["User"] = relationship("User", back_populates="recruiter_jobs")
    candidates: Mapped[List["RecruiterCandidate"]] = relationship(
        "RecruiterCandidate", back_populates="job", cascade="all, delete-orphan"
    )


class RecruiterCandidate(Base):
    """A candidate linked to a recruiter's job vacancy (applied or invited)."""

    __tablename__ = "recruiter_candidates"
    __table_args__ = (
        UniqueConstraint("job_id", "candidate_user_id", name="uq_recruiter_candidate_job_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recruiter_jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recruiter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    candidate_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source: Mapped[str] = mapped_column(String(20), default="applied", nullable=False)
    stage: Mapped[CandidateStage] = mapped_column(
        SQLEnum(CandidateStage), default=CandidateStage.NEW, nullable=False
    )
    match_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    unlocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unlocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    job: Mapped["RecruiterJob"] = relationship("RecruiterJob", back_populates="candidates")
    recruiter: Mapped["User"] = relationship("User", foreign_keys=[recruiter_id])
    candidate: Mapped["User"] = relationship("User", foreign_keys=[candidate_user_id])


class ActivityEvent(Base):
    __tablename__ = "activity_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    page_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_activity_events_created_at", "created_at"),
        Index("ix_activity_events_expires_at", "expires_at"),
    )



class CVSession(Base):
    """
    Stateful HITL CV Builder & /ats-check session table.
    Tracks status transitions and immutable locked_facts across parse,
    clarification, generation, and FINAL_QA Highlight Test.
    """

    __tablename__ = "cv_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(40), default="UPLOADED", nullable=False, index=True)
    target_role: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_market: Mapped[str] = mapped_column(String(40), default="UAE/GCC", nullable=False)
    page_mode: Mapped[str] = mapped_column(String(20), default="1-page", nullable=False)
    job_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_rescued: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    words_per_page: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    locked_facts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    raw_cv: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    audit_issues: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    hitl_questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    user_answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    final_cv: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    highlight_test_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    highlight_test_details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    ats_extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
