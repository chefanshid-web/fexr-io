"""
schemas.py
----------
Pydantic v2 models for request validation and response serialization.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, List, Literal, Optional

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from enums import ApplicationStatus, CandidateStage, GCCCountry, PaymentProvider, PlanType, RecruiterJobStatus

ScoreStatus = Literal["scored", "insufficient_data"]


# ==============================================================================
# AUTH SCHEMAS
# ==============================================================================

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters")
    referral_code: Optional[str] = Field(None, max_length=32)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class OTPRequest(BaseModel):
    email: EmailStr


class OTPVerify(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6, description="6-digit verification code")
    password: Optional[str] = Field(None, min_length=6, description="Initial password when migrating a passwordless account")
    referral_code: Optional[str] = Field(None, max_length=32)


class OTPResponse(BaseModel):
    message: str
    email: EmailStr
    dev_otp: Optional[str] = None


class GoogleAuthRequest(BaseModel):
    token: str
    referral_code: Optional[str] = Field(None, max_length=32)


class TokenResponse(BaseModel):
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in_minutes: int
    is_admin: bool = False
    is_super_admin: bool = False
    role: str = "user"
    is_new_user: bool = False
    requires_otp: bool = False
    email: Optional[EmailStr] = None
    message: Optional[str] = None
    dev_otp: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., description="7-day refresh token string")


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, description="The 7-day refresh token to revoke")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    credits: int
    vacancy_credits: int = 1
    contact_credits: int = 0
    wallet_balance: Optional[float] = None
    subscription_tier: PlanType
    subscription_expires_at: Optional[datetime] = None
    is_admin: bool = False
    is_super_admin: bool = False
    role: str = "user"
    free_unlocks_used: int = 0
    referral_code: Optional[str] = None
    referral_count: int = 0
    email_verified: bool = False
    created_at: datetime


class NotificationPreferencesUpdate(BaseModel):
    generation_complete_email: Optional[bool] = None
    product_updates_email: Optional[bool] = None
    gcc_market_alerts: Optional[bool] = None


class NotificationPreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: Optional[uuid.UUID] = None
    generation_complete_email: bool = True
    product_updates_email: bool = False
    gcc_market_alerts: bool = True


class AdminUserItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    credits: int
    vacancy_credits: int = 1
    contact_credits: int = 0
    is_admin: bool = False
    is_super_admin: bool = False
    role: str = "user"
    subscription_tier: PlanType = PlanType.FREE
    created_at: Optional[datetime] = None


class AdminUserUpdate(BaseModel):
    credits_to_add: Optional[int] = 0
    is_admin: Optional[bool] = None


class AdminRoleEmailRequest(BaseModel):
    email: EmailStr


# ==============================================================================
# INTAKE / PROFILE SCHEMAS (QuestionnaireBot)
# ==============================================================================

class StructuredWorkItem(BaseModel):
    """Atomic work experience item extracted from a candidate CV."""
    job_title: str = ""
    company: str = ""
    outlet: Optional[str] = None
    city: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration: Optional[str] = None
    is_current: bool = False
    highlights: List[str] = Field(default_factory=list)


class StructuredEducationItem(BaseModel):
    """Atomic education or qualification item extracted from a candidate CV."""
    degree: str = ""
    institution: str = ""
    year: Optional[str] = None
    field_of_study: Optional[str] = None


class StructuredCVDocument(BaseModel):
    """Strict structured CV schema for Gemini extraction and normalization."""
    first_name: str = ""
    last_name: str = ""
    email: Optional[str] = None
    phone: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    current_location: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    nationality: Optional[str] = None
    visa_status: Optional[str] = None
    target_country: Optional[str] = "AE"
    target_job_title: Optional[str] = None
    summary: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    personal_details: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)
    work_history: List[StructuredWorkItem] = Field(default_factory=list)
    education_items: List[StructuredEducationItem] = Field(default_factory=list)


class CVParseResponse(BaseModel):
    first_name: str
    last_name: str
    email: Optional[str] = None
    current_location: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    nationality: Optional[str] = None
    visa_status: Optional[str] = None
    target_country: Optional[str] = "AE"
    target_job_title: Optional[str] = None
    summary: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    personal_details: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)
    work_history: List[StructuredWorkItem] = Field(default_factory=list)
    education_items: List[StructuredEducationItem] = Field(default_factory=list)
    experience_json: List[dict[str, Any]] = Field(default_factory=list)
    education_json: List[dict[str, Any]] = Field(default_factory=list)
    experience: Any = ""
    education: Any = ""


# ==============================================================================
# VERIFIED CANDIDATE PROFILE (SINGLE SOURCE OF TRUTH)
# ==============================================================================

class ExperienceItem(BaseModel):
    """One verified role. Split/rehire tenures are merged into additional_date_ranges."""

    id: str
    job_title: str
    employer: str
    outlet_or_department: Optional[str] = None
    location: Optional[str] = None
    start_date: str
    end_date: str
    additional_date_ranges: List[str] = Field(default_factory=list)
    bullets: List[str] = Field(default_factory=list)
    needs_review: bool = False
    review_note: Optional[str] = None


class CandidateProfile(BaseModel):
    """Verified candidate data consumed identically by the CV and cover-letter generators."""

    full_name: str
    headline_role: str
    email: str
    phone: str
    location: str
    summary: str
    skills: List[str] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    education: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    photo_mode: Literal["original", "uploaded", "none"] = "none"
    photo_url: Optional[str] = None


class ParseCVResponse(BaseModel):
    session_id: str
    profile: CandidateProfile
    warnings: List[str] = Field(default_factory=list)


class QuestionItem(BaseModel):
    id: str
    text: str
    type: str  # text, textarea, boolean, select
    options: Optional[List[str]] = None


def _normalize_url_input(value: Optional[str], field_label: str = "URL") -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    if not re.match(r"^https?://", cleaned, flags=re.IGNORECASE):
        cleaned = f"https://{cleaned.lstrip('/')}"
    if "." not in cleaned.split("://", 1)[-1]:
        raise ValueError(f"{field_label} must be a valid web link (e.g. https://linkedin.com/in/username).")
    return cleaned[:255]


class ProfileIntake(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    phone: Optional[str] = Field(None, max_length=50)
    current_location: Optional[str] = Field(None, max_length=150)
    linkedin_url: Optional[str] = Field(None, max_length=255)
    portfolio_url: Optional[str] = Field(None, max_length=255)
    target_countries: List[str] = Field(default_factory=list)
    target_country: Optional[str] = "AE"
    nationality: Optional[str] = Field(None, max_length=100)
    visa_status: Optional[str] = Field(None, max_length=100)
    notice_period_days: Optional[int] = Field(None, ge=0, le=365)
    is_fresher: bool = False
    target_job_title: Optional[str] = Field(None, max_length=150)
    target_company_type: Optional[str] = Field(None, max_length=100)
    target_industry: Optional[str] = Field(None, max_length=100)
    transferable_skills: Optional[List[str]] = Field(default_factory=list)
    photo_mode: Optional[Literal["original", "uploaded", "none"]] = None
    photo_data: Optional[str] = Field(None, description="Base64 or URL data for candidate headshot")
    verified_profile: Optional[CandidateProfile] = None
    skills_raw: str = Field(..., description="Comma-separated or list of skills")
    experience_raw: str = Field(..., description="Raw text of past work experience or projects")
    education_raw: str = Field(..., description="Raw text of degrees and universities")

    @field_validator("linkedin_url", mode="before")
    @classmethod
    def normalize_linkedin_url(cls, v: Any) -> Optional[str]:
        return _normalize_url_input(v, field_label="LinkedIn URL")

    @field_validator("portfolio_url", mode="before")
    @classmethod
    def normalize_portfolio_url(cls, v: Any) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        return _normalize_url_input(v, field_label="Portfolio URL")

    @field_validator(
        "target_job_title",
        "target_industry",
        "target_company_type",
        "phone",
        "current_location",
        "nationality",
        "visa_status",
        mode="before",
    )
    @classmethod
    def strip_optional_strings(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        cleaned = str(v).strip()
        return cleaned if cleaned else None


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    current_location: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    target_countries: List[str] = []
    target_country: Optional[str] = "AE"
    nationality: Optional[str] = None
    visa_status: Optional[str] = None
    notice_period_days: Optional[int] = None
    target_job_title: Optional[str] = None
    target_company_type: Optional[str] = None
    target_industry: Optional[str] = None
    transferable_skills: List[str] = []
    photo_mode: Literal["original", "uploaded", "none"] = "none"
    photo_data: Optional[str] = None
    verified_profile: Optional[CandidateProfile] = None
    completion_percentage: int
    skills: List[str]
    experience: List[dict[str, Any]]
    education: List[dict[str, Any]]
    updated_at: datetime
    # Lifelong Career Vault fields
    headline: Optional[str] = None
    work_history: List[dict[str, Any]] = []
    education_history: List[dict[str, Any]] = []
    availability: Optional[str] = None
    public_slug: Optional[str] = None
    is_public_card: bool = False
    cv_download_unlocked: bool = False


# ==============================================================================
# LIFELONG CAREER PROFILE SCHEMAS (Phase 2)
# ==============================================================================

class WorkHistoryItem(BaseModel):
    """Structured work history entry for the Lifelong Career Profile."""
    id: Optional[str] = None  # UUID string for existing entries
    job_title: str = Field(..., min_length=1, max_length=150)
    company: str = Field(..., min_length=1, max_length=255)
    city: Optional[str] = Field(None, max_length=100)
    start_date: str = Field(..., description="YYYY-MM or YYYY-MM-DD")
    end_date: Optional[str] = Field(None, description="YYYY-MM or YYYY-MM-DD, omit if current")
    is_current: bool = False
    highlights: List[str] = Field(default_factory=list)


class EducationHistoryItem(BaseModel):
    """Structured education/certification entry for the Lifelong Career Profile."""
    id: Optional[str] = None
    degree: str = Field(..., min_length=1, max_length=255)
    institution: str = Field(..., min_length=1, max_length=255)
    year: Optional[str] = Field(None, max_length=20)
    field_of_study: Optional[str] = Field(None, max_length=150)


class DefaultCVExperienceItem(BaseModel):
    """One role inside the default CV built from the saved profile."""
    job_title: str
    company: str
    city: Optional[str] = None
    period: str
    highlights: List[str] = Field(default_factory=list)


class DefaultCVEducationItem(BaseModel):
    """One education or certification entry inside the default CV."""
    degree: str
    institution: str
    detail: Optional[str] = None


class DefaultCVDocumentResponse(BaseModel):
    """Read-only default CV composed from the saved profile (free to view)."""
    full_name: str
    headline: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    nationality: Optional[str] = None
    target_job_title: Optional[str] = None
    target_industry: Optional[str] = None
    visa_status: Optional[str] = None
    availability: Optional[str] = None
    summary: str
    skills: List[str] = Field(default_factory=list)
    experience: List[DefaultCVExperienceItem] = Field(default_factory=list)
    education: List[DefaultCVEducationItem] = Field(default_factory=list)
    photo_mode: Literal["original", "uploaded", "none"] = "none"
    photo_data: Optional[str] = None
    completion_percentage: int = 0
    has_content: bool = False
    cv_download_unlocked: bool = False
    download_price_aed: float = 10.0


class ProfileUpdate(BaseModel):
    """Fields that can be updated via PATCH /api/v1/profile/me"""
    photo_mode: Optional[Literal["original", "uploaded", "none"]] = None
    photo_data: Optional[str] = Field(None, description="Base64 or URL data for candidate headshot")
    verified_profile: Optional[CandidateProfile] = None
    headline: Optional[str] = Field(None, max_length=255)
    current_location: Optional[str] = Field(None, max_length=150)
    visa_status: Optional[str] = Field(None, max_length=100)
    availability: Optional[str] = Field(None, max_length=100)
    linkedin_url: Optional[str] = Field(None, max_length=255)
    target_job_title: Optional[str] = Field(None, max_length=150)
    skills: Optional[List[str]] = None
    education: Optional[List[dict[str, Any]]] = None  # Legacy flat education
    education_history: Optional[List[dict[str, Any]]] = None
    work_history: Optional[List[dict[str, Any]]] = None
    # Legacy fields for backward compatibility
    phone: Optional[str] = Field(None, max_length=50)
    nationality: Optional[str] = Field(None, max_length=100)
    target_country: Optional[str] = Field(None, max_length=10)
    target_countries: Optional[List[str]] = None
    notice_period_days: Optional[int] = Field(None, ge=0, le=365)
    target_company_type: Optional[str] = Field(None, max_length=100)
    target_industry: Optional[str] = Field(None, max_length=100)
    transferable_skills: Optional[List[str]] = None
    is_fresher: Optional[bool] = None
    portfolio_url: Optional[str] = Field(None, max_length=255)


class MergeCVRequest(BaseModel):
    """Request to merge newly parsed CV data into existing profile."""
    file: UploadFile = Field(..., description="CV file (PDF/DOCX)")


class MergeCVResponse(BaseModel):
    """Response after merging CV updates."""
    merged_roles: int = 0
    merged_skills: int = 0
    merged_education: int = 0
    updated_work_history: List[dict[str, Any]] = []
    updated_skills: List[str] = []
    updated_education_history: List[dict[str, Any]] = []


class PublicProfileCardResponse(BaseModel):
    """White-label Executive Candidate Card for public sharing."""
    model_config = ConfigDict(from_attributes=True)
    
    public_slug: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    headline: Optional[str] = None
    current_location: Optional[str] = None
    target_job_title: Optional[str] = None
    skills: List[str] = []
    work_history: List[dict[str, Any]] = []
    education_history: List[dict[str, Any]] = []
    availability: Optional[str] = None
    visa_status: Optional[str] = None
    linkedin_url: Optional[str] = None


# ==============================================================================
# JOB & APPLICATION SCHEMAS (MatcherBot & PrepBot)
# ==============================================================================

class JobAnalyzeRequest(BaseModel):
    job_title: str = Field(..., min_length=2, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    jd_text: str = Field(..., min_length=2, description="Job description or role details (min 2 chars)")
    source_url: str = Field(..., description="Direct URL to the job posting")


class JobPostingSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    job_title: str
    company_name: str
    source_url: Optional[str] = None


class PreparedAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_type: str  # cv, cover_letter, prep_pack, brief
    version: int
    is_current: bool
    content_text: Optional[str] = None
    content_json: Optional[dict[str, Any]] = None
    ats_score: Optional[int] = None
    created_at: datetime


class JobApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: ApplicationStatus
    fit_score: Optional[int] = None
    job_fit_score: Optional[int] = None
    ats_keyword_coverage: Optional[int] = None
    score_status: ScoreStatus = "insufficient_data"
    matched_skills: List[str]
    missing_skills: List[str]
    predicted_assessments: List[dict[str, Any]]
    line_manager_info: Optional[dict[str, Any]] = None
    has_unlocked_manager: bool = False
    is_unlocked: bool = False
    unlocked_at: Optional[datetime] = None
    application_status: str = "unlocked"
    applied_at: Optional[datetime] = None
    followup_due: bool = False
    revision_count: int = 0
    has_manager_addon: bool = False
    apply_url: Optional[str] = None
    job_posting: Optional[JobPostingSummary] = None
    created_at: datetime

    @field_validator("score_status", mode="before")
    @classmethod
    def _coerce_score_status(cls, v: Any) -> str:
        if v in ("scored", "insufficient_data"):
            return v
        return "insufficient_data"

    @model_validator(mode="after")
    def _sync_score_fields(self) -> "JobApplicationResponse":
        if self.job_fit_score is None and self.fit_score is not None:
            self.job_fit_score = self.fit_score
        elif self.fit_score is None and self.job_fit_score is not None:
            self.fit_score = self.job_fit_score
        has_score = (
            self.fit_score is not None
            or self.job_fit_score is not None
            or self.ats_keyword_coverage is not None
        )
        self.score_status = "scored" if has_score else "insufficient_data"
        return self


class ApplicationStatusUpdateRequest(BaseModel):
    application_status: str = Field(..., description="unlocked | applied | followup_sent | interview | offer")

    @field_validator("application_status")
    @classmethod
    def validate_application_status(cls, v: str) -> str:
        allowed = {"unlocked", "applied", "followup_sent", "interview", "offer"}
        cleaned = (v or "").strip().lower()
        if cleaned not in allowed:
            raise ValueError(f"application_status must be one of {sorted(allowed)}")
        return cleaned


class ApplicationDetailResponse(JobApplicationResponse):
    """Full detail view including current generated assets."""
    assets: List[PreparedAssetResponse] = []


FUNNEL_EVENT_TYPES = frozenset(
    {
        "match_completed",
        "signup_completed",
        "first_pack_generated",
        "checkout_started",
        "payment_succeeded",
        "pack_downloaded",
    }
)


class PageVisitRequest(BaseModel):
    page_path: str = Field(..., min_length=1, max_length=512)

    @field_validator("page_path")
    @classmethod
    def validate_page_path(cls, value: str) -> str:
        cleaned = value.strip()
        if (
            not cleaned.startswith("/")
            or cleaned.startswith("//")
            or "?" in cleaned
            or "#" in cleaned
            or any(ord(char) < 32 for char in cleaned)
        ):
            raise ValueError("page_path must be a same-site path without query or fragment")
        return cleaned


class FunnelEventRequest(BaseModel):
    event_type: str = Field(..., min_length=3, max_length=40)
    page_path: Optional[str] = Field(None, min_length=1, max_length=512)
    country: Optional[str] = Field(None, min_length=2, max_length=2)

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in FUNNEL_EVENT_TYPES:
            raise ValueError(f"Unsupported funnel event_type: {cleaned}")
        return cleaned

    @field_validator("page_path")
    @classmethod
    def validate_optional_page_path(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if (
            not cleaned.startswith("/")
            or cleaned.startswith("//")
            or "?" in cleaned
            or "#" in cleaned
            or any(ord(char) < 32 for char in cleaned)
        ):
            raise ValueError("page_path must be a same-site path without query or fragment")
        return cleaned

    @field_validator("country")
    @classmethod
    def validate_country(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("country must be a 2-letter ISO code")
        return cleaned


class AdminFunnelSummaryResponse(BaseModel):
    window_days: int = 30
    match_completed: int = 0
    signup_completed: int = 0
    first_pack_generated: int = 0
    checkout_started: int = 0
    payment_succeeded: int = 0
    pack_downloaded: int = 0
    match_to_signup_pct: float = 0.0
    signup_to_first_pack_pct: float = 0.0
    checkout_to_payment_pct: float = 0.0


class AdminActivityEventResponse(BaseModel):
    id: uuid.UUID
    event_type: str
    user_id: Optional[uuid.UUID] = None
    user_email: Optional[EmailStr] = None
    actor_user_id: Optional[uuid.UUID] = None
    actor_email: Optional[EmailStr] = None
    page_path: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    created_at: datetime
    expires_at: Optional[datetime] = None


class AdminCandidateProfileResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    created_at: datetime
    profile: Optional[ProfileResponse] = None
    applications: List[ApplicationDetailResponse] = Field(default_factory=list)


ContactVerificationTier = Literal[
    "source_verified",
    "inferred_unverified",
    "domain_mx_only",
    "unavailable",
]


class ManagerPreviewResponse(BaseModel):
    name: Optional[str] = None
    manager_name: Optional[str] = None
    title: str
    contact_status: str = "no_verified_contact_found"
    verification_tier: ContactVerificationTier = "unavailable"
    official_careers_url: Optional[str] = None
    linkedin_search_url: Optional[str] = None
    is_fallback: bool = False
    note: Optional[str] = None
    has_unlocked_manager: bool = False


class ManagerUnlockResponse(BaseModel):
    name: Optional[str] = None
    manager_name: Optional[str] = None
    title: str
    linkedin_url: Optional[str] = None
    linkedin_profile_url: Optional[str] = None
    linkedin_search_url: Optional[str] = None
    official_careers_url: Optional[str] = None
    email: Optional[str] = None
    manager_email: Optional[str] = None
    contact_status: str = "no_verified_contact_found"
    verification_tier: ContactVerificationTier = "unavailable"
    mx_valid: Optional[bool] = None
    mx_status_label: Optional[str] = None
    email_pattern: Optional[str] = None
    verification_status: Optional[str] = None
    drafted_message: str = ""
    followup_message: Optional[str] = None
    is_fallback: bool = False
    credit_refunded: bool = False
    message: Optional[str] = None
    transaction_id: Optional[str] = None


class LineManagerFindResponse(BaseModel):
    name: str
    title: str
    linkedin_url: Optional[str] = None
    email: Optional[str] = None
    is_fallback: bool = False
    requires_payment: bool = False
    price: float = 0.0
    note: Optional[str] = None


class ManagerMessageResponse(BaseModel):
    message: str
    followup_message: Optional[str] = None
    line_manager: Optional[dict[str, Any]] = None


# ==============================================================================
# PUBLIC 60-SECOND INSTANT MATCH SCHEMAS
# ==============================================================================

class InstantMatchRequest(BaseModel):
    linkedin_url: Optional[str] = Field(None, max_length=500)
    target_role: Optional[str] = Field(default=None, max_length=150)
    company_name: Optional[str] = Field(default=None, max_length=150)
    experience_level: Optional[str] = Field(default="mid", max_length=60)
    work_mode: Optional[str] = Field(default="either", max_length=40)
    country: Optional[str] = Field(default="ae", max_length=10)
    skills: List[str] = Field(default_factory=list)


class InstantMatchItem(BaseModel):
    job_title: str
    company_name: str
    location: str
    platform: str
    ats_fit_estimate: Optional[int] = None
    job_fit_score: Optional[int] = None
    ats_keyword_coverage: Optional[int] = None
    score_status: ScoreStatus = "insufficient_data"
    decision_maker_title: str
    decision_maker_preview: str
    outreach_subject: str
    outreach_preview: str
    why_fit: str
    # Full vacancy details (preview-safe)
    source_board: Optional[str] = None
    posted_date: Optional[str] = None
    work_mode: Optional[str] = None
    salary_range: Optional[str] = None
    description_snippet: Optional[str] = None
    full_description: Optional[str] = None
    company_careers_url: Optional[str] = None
    apply_url_masked: bool = True


class InstantMatchResponse(BaseModel):
    source: str
    candidate_name: Optional[str] = None
    inferred_role: str
    inferred_skills: List[str] = Field(default_factory=list)
    linkedin_url: Optional[str] = None
    company_name: Optional[str] = None
    enrichment_sources: List[str] = Field(default_factory=list)
    total_matches: int
    matches: List[InstantMatchItem] = Field(default_factory=list)


class LinkedInPipelineRequest(BaseModel):
    linkedin_id: str = Field(..., min_length=2, max_length=500)
    company_name: Optional[str] = Field(default=None, max_length=150)
    target_role: Optional[str] = Field(default=None, max_length=150)
    country: Optional[str] = Field(default="ae", max_length=10)
    send_outreach: bool = False


class LinkedInPipelineResponse(BaseModel):
    linkedin_url: str
    linkedin_slug: str
    candidate_name: str
    inferred_role: str
    inferred_skills: List[str] = Field(default_factory=list)
    enrichment_sources: List[str] = Field(default_factory=list)
    decision_gate_passed: bool
    vacancies_found: int
    jobs: List[dict[str, Any]] = Field(default_factory=list)
    line_manager: Optional[dict[str, Any]] = None
    email_verification_status: Optional[str] = None
    outreach_subject: Optional[str] = None
    outreach_body: Optional[str] = None
    dispatch_result: Optional[dict[str, Any]] = None
    connector_status: dict[str, bool] = Field(default_factory=dict)
    message: str


# ==============================================================================
# COMMUNITY POST SCHEMAS
# ==============================================================================

class CommunityPostCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=10)
    location: Optional[str] = Field(None, max_length=150)


class CommunityPostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    company: str
    description: str
    location: Optional[str] = None
    created_at: datetime


# ==============================================================================
# SUPPORT TICKET SCHEMAS
# ==============================================================================

class SupportTicketCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=255)
    message: str = Field(..., min_length=5)
    application_id: Optional[uuid.UUID] = None
    transaction_id: Optional[uuid.UUID] = None


class SupportTicketResolveRequest(BaseModel):
    admin_notes: Optional[str] = None
    refund: bool = False


class SupportTicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    user_email: Optional[str] = None
    application_id: Optional[uuid.UUID] = None
    unlock_transaction_id: Optional[uuid.UUID] = None
    subject: str
    message: str
    status: str
    admin_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ==============================================================================
# ADMIN / INTELLIGENCE SCHEMAS
# ==============================================================================

class DeepResearchRequest(BaseModel):
    company_name: str = Field(..., min_length=1, description="Company or organization name")
    department: str = Field(..., min_length=1, description="Target department (e.g. Sales, Kitchen, Marketing)")
    job_title: Optional[str] = Field(None, description="Optional specific job title to map")


class DeepResearchResponse(BaseModel):
    company_name: str
    department: str
    seniority_map: dict[str, Any]
    target_manager_titles: List[str]
    identified_managers: List[dict[str, Any]]


# ==============================================================================
# PAYMENT SCHEMAS (PaymentGateway)
# ==============================================================================

class CheckoutRequest(BaseModel):
    plan_type: PlanType
    provider: PaymentProvider
    amount: Decimal = Field(..., gt=0, description="Price in base currency")
    currency: str = Field("AED", min_length=3, max_length=3, description="Currency code (AED, USD, SAR, etc.)")
    credits: int = Field(0, ge=0, description="Credits to grant if package purchase")
    purchase_tier: Optional[str] = Field(None, description="Tier identifier (e.g. tier_vacancy_1, tier_vacancy_5, tier_vacancy_10, tier_unlimited, tier_contact_1)")
    application_id: Optional[str] = Field(None, description="Optional target application ID to auto-unlock via webhook")
    add_manager: bool = Field(default=False, description="Whether to unlock the UAE Line Manager add-on when application_id is set")
    return_path: Optional[str] = Field(
        None,
        max_length=255,
        description="Optional same-origin path to return to after checkout (e.g. /profile)",
    )


class CheckoutResponse(BaseModel):
    checkout_url: str
    transaction_id: str
    provider: PaymentProvider


# ==============================================================================
# SIMULATION SCHEMAS (Assessment Prep Pack Simulation Mode)
# ==============================================================================

class SimulationReplyRequest(BaseModel):
    user_message: str = ""
    conversation_history: List[dict[str, Any]] = Field(default_factory=list)


class SimulationReplyResponse(BaseModel):
    response: str
    application_id: str




# ==============================================================================
# GCC MATCHED VACANCIES DISCOVERY SCHEMAS (Bot 3 CV-Aligned Feed)
# ==============================================================================

class MatchedJobVacancy(BaseModel):
    id: str
    job_title: str
    company_name: str
    platform: str  # LinkedIn | Indeed | Naukrigulf | Bayt | CatererGlobal
    location: str
    posted_at: str
    ats_fit_score: Optional[int] = None
    job_fit_score: Optional[int] = None
    ats_keyword_coverage: Optional[int] = None
    score_status: ScoreStatus = "insufficient_data"
    salary_range: Optional[str] = None
    source_url: str
    company_careers_url: Optional[str] = None
    required_skills: List[str] = Field(default_factory=list)
    transferable_strengths: List[str] = Field(default_factory=list)
    description_snippet: str
    full_description: str
    hiring_manager_teaser: Optional[str] = None
    eligibility_tier: Optional[Literal["likely_eligible", "uncertain", "restricted"]] = None
    expat_eligibility_badge: Optional[str] = None
    visa_feasibility_note: Optional[str] = None
    verified_live_label: Optional[str] = None
    match_rationale: Optional[str] = None


class MatchedJobsResponse(BaseModel):
    candidate_name: str
    candidate_headline: str
    total_matched: int
    vacancies: List[MatchedJobVacancy]


class HunterJobItem(BaseModel):
    job_title: str
    company_name: str
    job_url: Optional[str] = None
    apply_url: Optional[str] = None
    external_job_id: Optional[str] = None
    source_board: Optional[str] = None
    source_badge: Optional[str] = None
    work_mode: Optional[str] = "onsite"
    job_description: str
    publisher: str
    posted_date: Optional[str] = "Recently Posted"
    location: Optional[str] = "United Arab Emirates"
    is_unlocked: bool = False
    vacancy_status: Literal["Open", "Expired", "Unverified"] = "Unverified"
    verified_source_url: Optional[str] = None
    verified_live_at: Optional[str] = None
    company_careers_url: Optional[str] = None
    verified_live_label: Optional[str] = None
    eligibility_tier: Optional[Literal["likely_eligible", "uncertain", "restricted"]] = None
    expat_eligibility_badge: Optional[str] = None
    visa_feasibility_note: Optional[str] = None
    warning_flags: List[str] = Field(default_factory=list)
    match_rationale: Optional[str] = None


# ==============================================================================
# UNLOCK AND WALLET MONETIZATION SCHEMAS
# ==============================================================================

class ApplicationUnlockRequest(BaseModel):
    add_manager: bool = False
    provider: Optional[PaymentProvider] = PaymentProvider.STRIPE


class ApplicationUnlockResponse(BaseModel):
    application_id: str
    is_unlocked: bool
    is_free: bool = False
    free_unlocks_used: int = 0
    apply_url: Optional[str] = None
    has_manager_addon: bool = False
    payment_required: bool = False
    checkout_url: Optional[str] = None
    wallet_balance: int = 0
    message: str


class TopUpRequest(BaseModel):
    tier: str = Field(..., description="topup_25, topup_50, tier_wallet_topup_25, tier_wallet_topup_50")
    provider: Optional[PaymentProvider] = PaymentProvider.STRIPE


class CandidateOverridePayload(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = "Dubai, UAE"
    linkedin_url: Optional[str] = None
    target_job_title: str = Field(..., min_length=1, max_length=255)
    raw_cv_text: str = ""
    skills: List[str] = Field(default_factory=list)
    experience_summary: Optional[str] = ""
    photo_mode: Literal["original", "uploaded", "none"] = "none"
    photo_data: Optional[str] = None
    verified_profile: Optional[CandidateProfile] = None


class AdminProxyParseResponse(BaseModel):
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = "Dubai, UAE"
    linkedin_url: Optional[str] = None
    target_job_title: str = ""
    raw_cv_text: str = ""
    skills: List[str] = Field(default_factory=list)
    experience_summary: Optional[str] = ""
    verified_profile: Optional[CandidateProfile] = None
    warnings: List[str] = Field(default_factory=list)


class AdminProxySearchRequest(BaseModel):
    target_job_title: str = Field(..., min_length=1, max_length=255)
    location: Optional[str] = "United Arab Emirates"
    worldwide: bool = False
    skills: List[str] = Field(default_factory=list)
    limit: int = Field(default=15, ge=1, le=50)


class AdminProxyGenerateRequest(BaseModel):
    job_title: str = Field(..., min_length=1, max_length=255)
    company_name: str = Field(..., min_length=1, max_length=255)
    location: Optional[str] = "Dubai, UAE"
    job_description: Optional[str] = ""
    apply_url: Optional[str] = ""
    source: Optional[str] = "Direct"
    include_manager_addon: bool = True
    language: str = Field(default="en", description="Document language: en, ar, or bilingual")
    delivery_email: Optional[str] = None
    candidate_override: CandidateOverridePayload

    @field_validator("language")
    @classmethod
    def validate_proxy_language(cls, v: str) -> str:
        cleaned = (v or "en").strip().lower()
        return cleaned if cleaned in {"en", "ar", "bilingual"} else "en"


class DiscoveryGenerateRequest(BaseModel):
    job_title: str = Field(..., min_length=1, max_length=255)
    company_name: str = Field(..., min_length=1, max_length=255)
    job_description: str = Field(default="", description="Job description snippet or full text")
    source_url: Optional[str] = None
    publisher: Optional[str] = None
    location: Optional[str] = None
    add_manager: bool = False
    provider: Optional[PaymentProvider] = PaymentProvider.STRIPE
    language: str = Field(default="en", description="Document language: en, ar, or bilingual")
    delivery_email: Optional[str] = None
    candidate_override: Optional[CandidateOverridePayload] = None
    cv_visa_label: Optional[str] = Field(None, max_length=120)
    cv_availability: Optional[str] = Field(None, max_length=120)
    cv_languages: Optional[str] = Field(None, max_length=160)
    confirmed_skills: List[str] = Field(default_factory=list)

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        cleaned = (v or "en").strip().lower()
        return cleaned if cleaned in {"en", "ar", "bilingual"} else "en"


class DiscoveryGenerateResponse(BaseModel):
    application_id: str
    status: str
    is_unlocked: bool
    is_free: bool = False
    free_unlocks_used: int = 0
    application_status: str = "unlocked"
    applied_at: Optional[datetime] = None
    language: str = "en"
    apply_url: Optional[str] = None
    has_manager_addon: bool = False
    payment_required: bool = False
    checkout_url: Optional[str] = None
    wallet_balance: int = 0
    fit_score: Optional[int] = None
    job_fit_score: Optional[int] = None
    ats_keyword_coverage: Optional[int] = None
    baseline_ats_score: Optional[int] = None
    tailored_ats_score: Optional[int] = None
    score_status: ScoreStatus = "insufficient_data"
    matched_keywords: List[str] = Field(default_factory=list)
    added_keywords: List[str] = Field(default_factory=list)
    diff_highlights: List[str] = Field(default_factory=list)
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    suggested_skills: List[str] = Field(default_factory=list)
    assets: List[PreparedAssetResponse] = Field(default_factory=list)
    revision_count: int = 0
    revisions_remaining: int = 1
    verification_warnings: List[str] = Field(default_factory=list)
    unlocked_at: Optional[datetime] = None
    visa_feasibility_note: Optional[str] = None
    company_brief_cached: bool = False
    line_manager: Optional[dict[str, Any]] = None
    drafted_message: Optional[str] = None
    followup_message: Optional[str] = None
    delivery_email: Optional[str] = None
    message: str


class ApplicationReviseRequest(BaseModel):
    language: str = Field(default="en", description="Document language: en, ar, or bilingual")

    @field_validator("language")
    @classmethod
    def validate_revise_language(cls, v: str) -> str:
        cleaned = (v or "en").strip().lower()
        return cleaned if cleaned in {"en", "ar", "bilingual"} else "en"
class SimulatorQuestionItem(BaseModel):
    index: int
    category: str
    question: str


class SimulatorEvaluationItem(BaseModel):
    question_index: int
    question: str
    answer_text: str
    audio_duration_seconds: Optional[float] = None
    score: int
    strengths: List[str] = Field(default_factory=list)
    improvement_tip: str
    star_rewrite: str


class SimulatorStartRequest(BaseModel):
    application_id: Optional[uuid.UUID] = None
    target_role: Optional[str] = Field(None, max_length=255)
    company_name: Optional[str] = Field(None, max_length=255)
    job_description: Optional[str] = None
    difficulty: str = Field(default="executive", max_length=30)


class SimulatorStartResponse(BaseModel):
    session_id: str
    application_id: Optional[str] = None
    target_role: str
    company_name: str
    difficulty: str
    total_questions: int = 5
    current_question_number: int = 1
    current_question: SimulatorQuestionItem
    questions: List[SimulatorQuestionItem] = Field(default_factory=list)
    status: str = "in_progress"


class SimulatorAnswerRequest(BaseModel):
    answer_text: str = Field(..., min_length=1, max_length=8000)
    audio_duration_seconds: Optional[float] = Field(None, ge=0.0, le=3600.0)


class SimulatorSummary(BaseModel):
    overall_score: int
    readiness_label: str
    clarity_score: float
    confidence_score: float
    executive_summary: str
    evaluations: List[SimulatorEvaluationItem] = Field(default_factory=list)


class SimulatorAnswerResponse(BaseModel):
    session_id: str
    question_index: int
    evaluation: SimulatorEvaluationItem
    is_completed: bool
    total_questions: int = 5
    current_question_number: int
    next_question: Optional[SimulatorQuestionItem] = None
    overall_score: Optional[int] = None
    summary: Optional[SimulatorSummary] = None


class SimulatorSessionResponse(BaseModel):
    session_id: str
    application_id: Optional[str] = None
    target_role: str
    company_name: str
    difficulty: str
    status: str
    total_questions: int
    current_question_number: int
    current_question: Optional[SimulatorQuestionItem] = None
    questions: List[SimulatorQuestionItem] = Field(default_factory=list)
    evaluations: List[SimulatorEvaluationItem] = Field(default_factory=list)
    overall_score: Optional[int] = None
    summary: Optional[SimulatorSummary] = None


class GratuitySalaryEstimateRequest(BaseModel):
    basic_salary_aed: float = Field(..., ge=0, le=1000000)
    years_of_service: float = Field(..., ge=0, le=60)
    contract_type: str = Field(default="limited", description="limited | unlimited_resignation | termination")
    target_role: str = Field(default="Operations Specialist", max_length=160)
    target_country: str = Field(default="AE", max_length=10)
    experience_level: str = Field(default="mid", description="junior | mid | senior | executive")


class GratuitySalaryEstimateResponse(BaseModel):
    basic_salary_aed: float
    years_of_service: float
    contract_type: str
    daily_basic_wage_aed: float
    first_five_years_aed: float
    post_five_years_aed: float
    total_gratuity_aed: float
    capped_at_two_years: bool
    legal_note: str
    salary_benchmark: dict[str, Any]
# ==============================================================================
# USER REVIEWS & COMMENTS SCHEMAS
# ==============================================================================

class ReviewCommentCreate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=120)
    comment_text: str = Field(..., min_length=2, max_length=1000)


class ReviewCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    review_id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    role_badge: Optional[str] = None
    comment_text: str
    created_at: datetime


class UserReviewCreate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=120)
    target_role: str = Field(..., min_length=2, max_length=150)
    city: str = Field(default="Dubai, UAE", min_length=2, max_length=100)
    rating: int = Field(..., ge=1, le=5)
    comment_text: str = Field(..., min_length=10, max_length=2000)


class UserReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    target_role: str
    city: str
    rating: int
    comment_text: str
    is_featured: bool = False
    created_at: datetime
    comments: List[ReviewCommentResponse] = Field(default_factory=list)


class PublicReviewsResponse(BaseModel):
    average_rating: float = 0.0
    total_reviews: int = 0
    featured_count: int = 0
    reviews: List[UserReviewResponse] = Field(default_factory=list)


class AdminFeatureReviewRequest(BaseModel):
    is_featured: Optional[bool] = None


# ==============================================================================
# RECRUITER PORTAL SCHEMAS
# ==============================================================================

class RecruiterProfileUpsert(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=255)
    company_website: Optional[str] = Field(None, max_length=512)
    industry: Optional[str] = Field(None, max_length=150)
    company_size: Optional[str] = Field(None, max_length=50)
    location: Optional[str] = Field(None, max_length=150)
    about: Optional[str] = Field(None, max_length=4000)
    logo_url: Optional[str] = Field(None, max_length=1024)
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = Field(None, max_length=50)


class RecruiterProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_name: str
    company_website: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    location: Optional[str] = None
    about: Optional[str] = None
    logo_url: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    is_verified: bool = False
    created_at: datetime


class RecruiterStats(BaseModel):
    total_jobs: int = 0
    open_jobs: int = 0
    total_candidates: int = 0
    new_candidates: int = 0
    shortlisted: int = 0
    in_interview: int = 0
    hired: int = 0


class RecruiterMeResponse(BaseModel):
    has_profile: bool = False
    role: str = "user"
    profile: Optional[RecruiterProfileResponse] = None
    stats: RecruiterStats = Field(default_factory=RecruiterStats)


class RecruiterJobCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    location: Optional[str] = Field(None, max_length=150)
    work_mode: str = Field(default="onsite", max_length=30)
    employment_type: str = Field(default="full_time", max_length=30)
    seniority: str = Field(default="mid", max_length=30)
    salary_min_aed: Optional[int] = Field(None, ge=0, le=10_000_000)
    salary_max_aed: Optional[int] = Field(None, ge=0, le=10_000_000)
    description: str = Field(..., min_length=10)
    requirements: List[str] = Field(default_factory=list)
    status: RecruiterJobStatus = RecruiterJobStatus.DRAFT


class RecruiterJobUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=255)
    location: Optional[str] = Field(None, max_length=150)
    work_mode: Optional[str] = Field(None, max_length=30)
    employment_type: Optional[str] = Field(None, max_length=30)
    seniority: Optional[str] = Field(None, max_length=30)
    salary_min_aed: Optional[int] = Field(None, ge=0, le=10_000_000)
    salary_max_aed: Optional[int] = Field(None, ge=0, le=10_000_000)
    description: Optional[str] = Field(None, min_length=10)
    requirements: Optional[List[str]] = None
    status: Optional[RecruiterJobStatus] = None


class RecruiterJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company_name: str
    location: Optional[str] = None
    work_mode: str = "onsite"
    employment_type: str = "full_time"
    seniority: str = "mid"
    salary_min_aed: Optional[int] = None
    salary_max_aed: Optional[int] = None
    description: str
    requirements: List[str] = Field(default_factory=list)
    status: RecruiterJobStatus
    candidate_count: int = 0
    created_at: datetime


class RecruiterCandidateAdd(BaseModel):
    email: EmailStr
    note: Optional[str] = Field(None, max_length=2000)


class RecruiterCandidateStageUpdate(BaseModel):
    stage: CandidateStage
    note: Optional[str] = Field(None, max_length=2000)


class RecruiterCandidateContact(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    headline: Optional[str] = None
    target_job_title: Optional[str] = None
    skills: List[str] = Field(default_factory=list)


class RecruiterCandidateResponse(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    stage: CandidateStage
    source: str = "applied"
    match_score: int = 0
    note: Optional[str] = None
    is_unlocked: bool = False
    applied_at: Optional[datetime] = None
    created_at: datetime
    # Contact is masked (None) until the recruiter unlocks it (1 contact credit).
    contact: Optional[RecruiterCandidateContact] = None
    contact_locked: bool = True


class RecruiterJobDetailResponse(BaseModel):
    job: RecruiterJobResponse
    candidates: List[RecruiterCandidateResponse] = Field(default_factory=list)


# ==============================================================================
# 8-RULE ATS CV BUILDER, /ats-check & HITL STATE MACHINE SCHEMAS
# ==============================================================================

CVSessionStatus = Literal[
    "UPLOADED",
    "PARSING",
    "VALIDATING",
    "NEEDS_CLARIFICATION",
    "AWAITING_USER_INPUT",
    "RE_EVALUATING",
    "GENERATING",
    "FINAL_QA",
    "READY",
]


class LockedFactsSchema(BaseModel):
    full_name: str = ""
    phone: str = ""
    email: str = ""
    location: str = ""
    company_names: List[str] = Field(default_factory=list)
    school_names: List[str] = Field(default_factory=list)
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    visa_status: Optional[str] = None
    relocation_tag: Optional[str] = None


class AuditIssueSchema(BaseModel):
    id: str
    rule: str
    severity: Literal["critical", "warning", "info"] = "warning"
    title: str
    detail: str
    auto_fixed: bool = False
    fix_action_id: Optional[str] = None


class HITLQuestionOption(BaseModel):
    value: str
    label: str
    description: Optional[str] = None
    recommended: bool = False


class HITLQuestionSchema(BaseModel):
    id: str
    rule: str
    control_type: Literal[
        "radio_track",
        "skill_chips",
        "date_picker",
        "number_input",
        "gcc_contact_update",
        "linkedin_3_option",
    ]
    title: str
    prompt: str
    required: bool = False
    allow_skip: bool = True
    score_preview_delta: int = 0
    options: List[HITLQuestionOption] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)
    current_value: Any = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DimensionScoreSchema(BaseModel):
    key: str
    label: str
    weight: int
    before_score: float
    after_score: float
    max_score: float
    notes: str = ""


class DeductionCardSchema(BaseModel):
    id: str
    dimension: str
    points_lost: float
    reason: str
    fix_action_id: Optional[str] = None
    boost_preview: Optional[str] = None
    resolved: bool = False


class ScoreBreakdownSchema(BaseModel):
    before_total: int
    after_total: int
    before_label: str = ""
    after_label: str = ""
    ats_invisible_initial: bool = False
    keyword_stuffing_flags: List[str] = Field(default_factory=list)
    dimensions: List[DimensionScoreSchema] = Field(default_factory=list)
    deductions: List[DeductionCardSchema] = Field(default_factory=list)


class CVSessionResponse(BaseModel):
    session_id: uuid.UUID
    status: str
    target_role: Optional[str] = None
    target_market: str = "UAE/GCC"
    page_mode: Literal["1-page", "2-page"] = "1-page"
    original_filename: Optional[str] = None
    ocr_rescued: bool = False
    page_count: int = 1
    words_per_page: int = 0
    locked_facts: LockedFactsSchema = Field(default_factory=LockedFactsSchema)
    raw_cv: dict[str, Any] = Field(default_factory=dict)
    audit_issues: List[AuditIssueSchema] = Field(default_factory=list)
    hitl_questions: List[HITLQuestionSchema] = Field(default_factory=list)
    user_answers: dict[str, Any] = Field(default_factory=dict)
    final_cv: dict[str, Any] = Field(default_factory=dict)
    score_breakdown: ScoreBreakdownSchema
    highlight_test_passed: bool = False
    highlight_test_details: dict[str, Any] = Field(default_factory=dict)
    ats_extracted_text: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class CVClarifyRequest(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    focus_action_id: Optional[str] = None
    target_role: Optional[str] = None
    target_market: Optional[str] = None
    job_description: Optional[str] = None
    page_mode: Optional[Literal["1-page", "2-page"]] = None


class CVRegenerateRequest(BaseModel):
    page_mode: Optional[Literal["1-page", "2-page"]] = None
    target_role: Optional[str] = None
    target_market: Optional[str] = None
    job_description: Optional[str] = None
