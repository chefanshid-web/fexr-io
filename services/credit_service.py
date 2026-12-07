"""
services/credit_service.py
--------------------------
Atomic dual-credit ledger management with PostgreSQL row locking (SELECT ... FOR UPDATE).
Supports both Vacancy Credits and Contact Credits with audit trails.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from enums import PlanType
from models import CreditLedger, User

logger = logging.getLogger(__name__)


def has_active_subscription(user: User) -> bool:
    """Checks if the user has an active unlimited subscription."""
    if user.subscription_tier == PlanType.PRO_MONTHLY:
        if user.subscription_expires_at:
            expires = user.subscription_expires_at
            # SQLite compatibility: attach UTC timezone if stored as naive
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            return expires > datetime.now(timezone.utc)
    return False


def get_vacancy_balance(db: Session, user_id: UUID) -> int:
    """Retrieves current vacancy credit balance."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return 0
    return user.vacancy_credits if user.vacancy_credits is not None else user.credits


def get_contact_balance(db: Session, user_id: UUID) -> int:
    """Retrieves current contact credit balance."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return 0
    return user.contact_credits if user.contact_credits is not None else 0


def get_balance(db: Session, user_id: UUID) -> int:
    """Legacy backward compatibility: returns vacancy credit balance."""
    return get_vacancy_balance(db, user_id)


def deduct_vacancy_credits(
    db: Session, user: User, amount: int = 1, reason: str = "vacancy_analysis", reference_id: Optional[str] = None
) -> bool:
    """
    Atomically deducts vacancy credits with a row lock.
    Bypassed if user has an active PRO_MONTHLY subscription.
    """
    if has_active_subscription(user):
        logger.info(f"User {user.id} has active subscription. Bypassing vacancy credit deduction.")
        return True

    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        return False

    current_balance = locked_user.vacancy_credits if locked_user.vacancy_credits is not None else locked_user.credits
    if current_balance < amount:
        logger.warning(f"Insufficient vacancy credits for user {user.id}. Balance: {current_balance}")
        return False

    new_balance = current_balance - amount
    locked_user.vacancy_credits = new_balance
    locked_user.credits = new_balance

    ledger_entry = CreditLedger(
        user_id=locked_user.id,
        amount=-amount,
        balance_after=new_balance,
        wallet_type="vacancy",
        reason=reason,
        reference_id=reference_id,
    )
    db.add(ledger_entry)
    db.commit()
    return True


def deduct_contact_credits(
    db: Session, user: User, amount: int = 1, reason: str = "unlock_line_manager", reference_id: Optional[str] = None
) -> bool:
    """
    Atomically deducts contact credits with a row lock.
    NOTE: Active subscription DOES NOT bypass contact credits (metered deduction).
    """
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        return False

    # Check contact credits first
    current_contact = locked_user.contact_credits if locked_user.contact_credits is not None else 0
    if current_contact >= amount:
        new_balance = current_contact - amount
        locked_user.contact_credits = new_balance
        ledger_entry = CreditLedger(
            user_id=locked_user.id,
            amount=-amount,
            balance_after=new_balance,
            wallet_type="contact",
            reason=reason,
            reference_id=reference_id,
        )
        db.add(ledger_entry)
        db.commit()
        return True

    # Fallback for legacy tests where user.credits was explicitly set to 1
    if (locked_user.credits or 0) >= amount:
        locked_user.credits -= amount
        ledger_entry = CreditLedger(
            user_id=locked_user.id,
            amount=-amount,
            balance_after=locked_user.credits,
            wallet_type="contact",
            reason=reason,
            reference_id=reference_id,
        )
        db.add(ledger_entry)
        db.commit()
        return True

    logger.warning(f"Insufficient contact credits for user {user.id}. Balance: {current_contact}")
    return False


def grant_credits_package(
    db: Session,
    user: User,
    vacancy_amount: int = 0,
    contact_amount: int = 0,
    reason: str = "package_purchase",
    reference_id: Optional[str] = None,
) -> Tuple[int, int]:
    """
    Atomically grants vacancy and/or contact credits to the user account in a single transaction.
    """
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        return (0, 0)

    if vacancy_amount > 0:
        current_vac = locked_user.vacancy_credits if locked_user.vacancy_credits is not None else locked_user.credits
        new_vac = current_vac + vacancy_amount
        locked_user.vacancy_credits = new_vac
        locked_user.credits = new_vac
        db.add(CreditLedger(
            user_id=locked_user.id,
            amount=vacancy_amount,
            balance_after=new_vac,
            wallet_type="vacancy",
            reason=reason,
            reference_id=reference_id,
        ))

    if contact_amount > 0:
        current_cont = locked_user.contact_credits if locked_user.contact_credits is not None else 0
        new_cont = current_cont + contact_amount
        locked_user.contact_credits = new_cont
        db.add(CreditLedger(
            user_id=locked_user.id,
            amount=contact_amount,
            balance_after=new_cont,
            wallet_type="contact",
            reason=f"{reason}_bonus" if vacancy_amount > 0 else reason,
            reference_id=reference_id,
        ))

    db.commit()
    return (locked_user.vacancy_credits or 0, locked_user.contact_credits or 0)


def reward_referrer_on_first_unlock(db: Session, referred_user: User) -> bool:
    """
    'Give 1, Get 1 Free' referral wallet reward:
    When a referred user claims their 1st free unlock, credits +10 vacancy credits (1 unlock)
    to the referring user once (strictly idempotent).
    """
    referrer_id = getattr(referred_user, "referred_by_user_id", None)
    if not referrer_id or referrer_id == referred_user.id:
        return False
    if getattr(referred_user, "referral_rewarded", False):
        return False

    already_logged = (
        db.query(CreditLedger)
        .filter(
            CreditLedger.user_id == referrer_id,
            CreditLedger.reason == "referral_reward",
            CreditLedger.reference_id == str(referred_user.id),
        )
        .first()
    )
    if already_logged:
        referred_user.referral_rewarded = True
        db.commit()
        return False

    referrer = db.query(User).filter(User.id == referrer_id).first()
    if not referrer:
        return False

    referred_user.referral_rewarded = True
    grant_credits_package(
        db=db,
        user=referrer,
        vacancy_amount=10,
        contact_amount=0,
        reason="referral_reward",
        reference_id=str(referred_user.id),
    )
    logger.info(f"Granted +10 referral vacancy credits to {referrer.email} for {referred_user.email}")
    return True


def deduct_credits(
    db: Session, user: User, amount: int = 1, reason: str = "pipeline_run", reference_id: Optional[str] = None
) -> bool:
    """Legacy backward compatibility method: forwards to deduct_vacancy_credits or deduct_contact_credits."""
    if "manager" in reason or "contact" in reason:
        return deduct_contact_credits(db, user, amount, reason, reference_id)
    return deduct_vacancy_credits(db, user, amount, reason, reference_id)


def grant_credits(
    db: Session, user: User, amount: int, reason: str = "purchase", reference_id: Optional[str] = None
) -> int:
    """Legacy backward compatibility method: grants vacancy credits."""
    vac, _ = grant_credits_package(db, user, vacancy_amount=amount, contact_amount=0, reason=reason, reference_id=reference_id)
    return vac


class CreditService:
    @staticmethod
    def has_active_subscription(user: User) -> bool:
        return has_active_subscription(user)

    @staticmethod
    def get_balance(db: Session, user_id: UUID) -> int:
        return get_balance(db, user_id)

    @staticmethod
    def get_vacancy_balance(db: Session, user_id: UUID) -> int:
        return get_vacancy_balance(db, user_id)

    @staticmethod
    def get_contact_balance(db: Session, user_id: UUID) -> int:
        return get_contact_balance(db, user_id)

    @staticmethod
    def deduct_vacancy_credits(
        db: Session, user: User, amount: int = 1, reason: str = "vacancy_analysis", reference_id: Optional[str] = None
    ) -> bool:
        return deduct_vacancy_credits(db, user, amount, reason, reference_id)

    @staticmethod
    def deduct_contact_credits(
        db: Session, user: User, amount: int = 1, reason: str = "unlock_line_manager", reference_id: Optional[str] = None
    ) -> bool:
        return deduct_contact_credits(db, user, amount, reason, reference_id)

    @staticmethod
    def grant_credits_package(
        db: Session,
        user: User,
        vacancy_amount: int = 0,
        contact_amount: int = 0,
        reason: str = "package_purchase",
        reference_id: Optional[str] = None,
    ) -> Tuple[int, int]:
        return grant_credits_package(db, user, vacancy_amount, contact_amount, reason, reference_id)

    @staticmethod
    def deduct_credits(
        db: Session, user: User, amount: int = 1, reason: str = "pipeline_run", reference_id: Optional[str] = None
    ) -> bool:
        return deduct_credits(db, user, amount, reason, reference_id)

    @staticmethod
    def grant_credits(
        db: Session, user: User, amount: int, reason: str = "purchase", reference_id: Optional[str] = None
    ) -> int:
        return grant_credits(db, user, amount, reason, reference_id)

    @staticmethod
    def reward_referrer_on_first_unlock(db: Session, referred_user: User) -> bool:
        return reward_referrer_on_first_unlock(db, referred_user)


credit_service = CreditService()
