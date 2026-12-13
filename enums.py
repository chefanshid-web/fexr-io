"""
enums.py
--------
Strongly typed enumerations for FLEXIR.AI domain models, bots, and payment systems.
"""

from enum import Enum


class PlanType(str, Enum):
    FREE = "free"
    STARTER = "starter"              # 5 applications package
    PRO_MONTHLY = "pro_monthly"      # Unlimited applications per month


class PaymentProvider(str, Enum):
    DODO = "dodo"                    # Dodo Payments: Merchant of Record (Cards, Apple Pay, Google Pay)
    PADDLE = "paddle"                # Historical enum entry preserved for DB compatibility
    STRIPE = "stripe"                # Global credit/debit cards
    TAP = "tap"                      # GCC: Mada, KNET, Benefit, Apple Pay


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class ApplicationStatus(str, Enum):
    ANALYZING = "analyzing"          # Bot 3 (Matcher) parsing JD & fit
    MATCHED = "matched"              # Fit score & gaps ready
    PREPARING = "preparing"          # Bot 4 (Prep) generating assets concurrently
    PACKAGE_READY = "package_ready"  # All 4 assets ready, email dispatched
    OUTREACH_SENT = "outreach_sent"  # Candidate has dispatched outreach to hiring manager
    FAILED = "failed"


class AssessmentType(str, Enum):
    SITUATIONAL_JUDGEMENT = "situational_judgement"
    NUMERICAL_REASONING = "numerical_reasoning"
    VERBAL_REASONING = "verbal_reasoning"
    LOGICAL_REASONING = "logical_reasoning"
    TECHNICAL_CODING = "technical_coding"
    BEHAVIORAL_STAR = "behavioral_star"


class RecruiterJobStatus(str, Enum):
    DRAFT = "draft"                  # Saved but not visible to candidates
    OPEN = "open"                    # Actively accepting candidates
    PAUSED = "paused"                # Temporarily not accepting
    CLOSED = "closed"                # Filled or withdrawn


class CandidateStage(str, Enum):
    NEW = "new"                      # Applied / added, not yet reviewed
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview"
    OFFER = "offer"
    HIRED = "hired"
    REJECTED = "rejected"


class GCCCountry(str, Enum):
    UAE = "uae"
    SAUDI_ARABIA = "saudi_arabia"
    QATAR = "qatar"
    KUWAIT = "kuwait"
    BAHRAIN = "bahrain"
    OMAN = "oman"

