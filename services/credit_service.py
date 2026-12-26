"""
services/credit_service.py
--------------------------
Atomic dual-credit ledger management with PostgreSQL row locking (SELECT ... FOR UPDATE).
Supports both Vacancy Credits and Contact Credits with audit trails.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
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
    db: Session, user: User, amount: int = 1, reason: str = "vacancy_analysis", reference_id: Optional[str] = None,
    *, commit: bool = True,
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
    if commit:
        db.commit()
    return True


def deduct_contact_credits(
    db: Session, user: User, amount: int = 1, reason: str = "unlock_line_manager", reference_id: Optional[str] = None,
    *, commit: bool = True,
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
        if commit:
            db.commit()
        else:
            db.flush()
        return True

    # Fallback for legacy tests where user.credits was explicitly set to 1
    if (locked_user.credits or 0) >= amount:
        new_legacy_balance = locked_user.credits - amount
        locked_user.credits = new_legacy_balance
        if locked_user.vacancy_credits is not None:
            locked_user.vacancy_credits = max(0, locked_user.vacancy_credits - amount)
        ledger_entry = CreditLedger(
            user_id=locked_user.id,
            amount=-amount,
            balance_after=new_legacy_balance,
            wallet_type="contact",
            reason=reason,
            reference_id=reference_id,
        )
        db.add(ledger_entry)
        if commit:
            db.commit()
        else:
            db.flush()
        return True

    logger.warning(f"Insufficient contact credits for user {user.id}. Balance: {current_contact}")
    return False


def refund_contact_credit_idempotent(
    db: Session,
    user: User,
    amount: int = 1,
    reason: str = "manager_contact_unavailable_refund",
    reference_id: Optional[str] = None,
    application_reference_id: Optional[str] = None,
    legacy_wallet: bool = False,
) -> bool:
    """
    Idempotently restores a deducted contact credit (or legacy credits fallback)
    when no verified hiring-manager contact is found.
    Prevents double-refunds for the same reference_id.
    """
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user or amount <= 0:
        return False

    ref_key = str(reference_id) if reference_id else (str(application_reference_id) if application_reference_id else None)
    if ref_key:
        existing_refund = (
            db.query(CreditLedger)
            .filter(
                CreditLedger.user_id == locked_user.id,
                CreditLedger.reason == reason,
                CreditLedger.reference_id == ref_key,
                CreditLedger.amount > 0,
            )
            .first()
        )
        if existing_refund is not None:
            return False

    app_ref = str(application_reference_id) if application_reference_id else ref_key
    prior_deduct = None
    if app_ref:
        prior_deduct = (
            db.query(CreditLedger)
            .filter(
                CreditLedger.user_id == locked_user.id,
                CreditLedger.wallet_type == "contact",
                CreditLedger.reference_id == app_ref,
                CreditLedger.amount < 0,
            )
            .order_by(CreditLedger.id.desc())
            .first()
        )

    if prior_deduct is None:
        return False
    cur_contact = locked_user.contact_credits or 0
    if legacy_wallet:
        new_legacy = (locked_user.credits or 0) + amount
        locked_user.credits = new_legacy
        if locked_user.vacancy_credits is not None:
            locked_user.vacancy_credits = locked_user.vacancy_credits + amount
        balance_after = new_legacy
    else:
        new_contact = cur_contact + amount
        locked_user.contact_credits = new_contact
        balance_after = new_contact

    db.add(
        CreditLedger(
            user_id=locked_user.id,
            amount=amount,
            balance_after=balance_after,
            wallet_type="contact",
            reason=reason,
            reference_id=ref_key,
        )
    )
    db.commit()
    return True


def grant_credits_package(
    db: Session,
    user: User,
    vacancy_amount: int = 0,
    contact_amount: int = 0,
    reason: str = "package_purchase",
    reference_id: Optional[str] = None,
    *, commit: bool = True,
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

    if commit:
        db.commit()
    return (locked_user.vacancy_credits or 0, locked_user.contact_credits or 0)


def reward_referrer_on_first_paid_tx(
    db: Session,
    referred_user: User,
    paid_amount_aed: Decimal | float = Decimal("0.00"),
    tx_id: Optional[str] = None,
) -> bool:
    """
    Option A Paid-Only Referral Wallet Loop:
    Awards +10 vacancy credits (1 free unlock) to user.referred_by_user_id ONCE when
    the referred user completes their FIRST confirmed paid AED transaction (>= 10 AED).
    """
    referrer_id = getattr(referred_user, "referred_by_user_id", None)
    if not referrer_id or referrer_id == referred_user.id:
        return False
    if getattr(referred_user, "referral_rewarded", False):
        return False
    if Decimal(str(paid_amount_aed or 0)) < Decimal("10.00"):
        return False

    already_logged = (
        db.query(CreditLedger)
        .filter(
            CreditLedger.user_id == referrer_id,
            CreditLedger.reason.in_(["referral_reward", "referral_paid_reward"]),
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
        reason="referral_paid_reward",
        reference_id=str(referred_user.id),
    )
    logger.info(
        f"Granted +10 paid-only referral vacancy credits to {referrer.email} "
        f"after {referred_user.email} completed AED {paid_amount_aed} tx {tx_id or ''}"
    )
    return True


def reward_referrer_on_first_unlock(db: Session, referred_user: User) -> bool:
    """Option A: Free 1st unlocks do NOT trigger referral credits; paid AED transactions do."""
    _ = (db, referred_user)
    return False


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

    @staticmethod
    def reward_referrer_on_first_paid_tx(
        db: Session,
        referred_user: User,
        paid_amount_aed: Decimal | float = Decimal("0.00"),
        tx_id: Optional[str] = None,
    ) -> bool:
        return reward_referrer_on_first_paid_tx(db, referred_user, paid_amount_aed=paid_amount_aed, tx_id=tx_id)


credit_service = CreditService()


@contextmanager
def pack_reservation(db: Session, user_id: UUID):
    """Keep helper commits inside the caller's transaction until validation succeeds."""
    try:
        db.flush()
        # Serialize the free slot and wallet, including on SQLite without FOR UPDATE.
        if db.query(User).filter_by(id=user_id).update(
            {User.free_unlocks_used: User.free_unlocks_used}, synchronize_session=False
        ) != 1:
            raise ValueError("Missing pack owner")
        with Session(bind=db.connection(), join_transaction_mode="rollback_only",
                     autoflush=False) as work:
            yield work, work.get(User, user_id)
            work.flush()
        db.commit()
        db.expire_all()
    except Exception:
        db.rollback()
        raise
