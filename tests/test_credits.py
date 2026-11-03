"""
tests/test_credits.py
---------------------
Tests for the atomic credit ledger service, dual-wallet management,
and localized package grants.
"""

from datetime import datetime, timedelta, timezone
import pytest
from enums import PlanType
from models import CreditLedger, User
from services import credit_service


def test_deduct_credits_atomic(db_session, test_user):
    """Verifies atomic deduction updates user balance and writes ledger record."""
    initial = test_user.credits
    success = credit_service.deduct_credits(db_session, test_user, amount=1, reason="test")
    assert success is True
    db_session.refresh(test_user)
    assert test_user.credits == initial - 1
    
    # Ledger must have a matching audit entry
    entry = db_session.query(CreditLedger).filter(
        CreditLedger.user_id == test_user.id,
        CreditLedger.amount == -1,
    ).first()
    assert entry is not None
    assert entry.balance_after == initial - 1
    assert entry.reason == "test"


def test_deduct_insufficient_credits(db_session, test_user):
    """Verifies deduction fails when user has zero credits."""
    test_user.credits = 0
    test_user.vacancy_credits = 0
    db_session.commit()
    
    success = credit_service.deduct_credits(db_session, test_user, amount=1)
    assert success is False
    
    # Ensure no debit entry was recorded in ledger
    ledger_count = db_session.query(CreditLedger).filter(
        CreditLedger.user_id == test_user.id,
        CreditLedger.amount < 0,
    ).count()
    assert ledger_count == 0


def test_grant_credits_creates_ledger_entry(db_session, test_user):
    """Verifies credit grants increment balance and persist positive ledger record."""
    initial = test_user.credits
    new_balance = credit_service.grant_credits(db_session, test_user, amount=10, reason="purchase")
    assert new_balance == initial + 10
    
    entry = db_session.query(CreditLedger).filter(
        CreditLedger.user_id == test_user.id,
        CreditLedger.amount == 10,
    ).first()
    assert entry is not None
    assert entry.balance_after == initial + 10
    assert entry.reason == "purchase"


def test_subscription_bypasses_deduction(db_session, test_user):
    """Verifies active PRO subscription bypasses credit deduction."""
    test_user.subscription_tier = PlanType.PRO_MONTHLY
    test_user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    db_session.commit()
    
    initial = test_user.credits
    success = credit_service.deduct_credits(db_session, test_user, amount=1)
    assert success is True
    db_session.refresh(test_user)
    
    # Credits must NOT be deducted
    assert test_user.credits == initial


def test_expired_subscription_enforces_deduction(db_session, test_user):
    """Verifies expired PRO subscription resumes regular credit deduction."""
    test_user.subscription_tier = PlanType.PRO_MONTHLY
    test_user.subscription_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.commit()
    
    initial = test_user.credits
    success = credit_service.deduct_credits(db_session, test_user, amount=1, reason="post_expiry_run")
    assert success is True
    db_session.refresh(test_user)
    
    assert test_user.credits == initial - 1


def test_dual_wallet_grant_package_and_bonus(db_session, test_user):
    """Verifies grant_credits_package atomically updates vacancy and contact wallets with ledger tracking."""
    initial_vac = test_user.vacancy_credits or test_user.credits
    initial_cont = test_user.contact_credits or 0

    # 10 Vacancies + 10 Free Contacts tier
    new_vac, new_cont = credit_service.grant_credits_package(
        db_session,
        test_user,
        vacancy_amount=10,
        contact_amount=10,
        reason="tier_vacancy_10",
        reference_id="tx_12345",
    )
    assert new_vac == initial_vac + 10
    assert new_cont == initial_cont + 10

    db_session.refresh(test_user)
    assert test_user.vacancy_credits == initial_vac + 10
    assert test_user.contact_credits == initial_cont + 10

    # Verify both ledger entries exist
    vac_ledger = db_session.query(CreditLedger).filter(
        CreditLedger.user_id == test_user.id,
        CreditLedger.wallet_type == "vacancy",
        CreditLedger.reference_id == "tx_12345",
    ).first()
    assert vac_ledger is not None
    assert vac_ledger.amount == 10

    cont_ledger = db_session.query(CreditLedger).filter(
        CreditLedger.user_id == test_user.id,
        CreditLedger.wallet_type == "contact",
        CreditLedger.reference_id == "tx_12345",
    ).first()
    assert cont_ledger is not None
    assert cont_ledger.amount == 10


def test_dual_wallet_contact_credits_metered_even_with_subscription(db_session, test_user):
    """Verifies contact credit deduction is metered and NOT bypassed by active PRO subscription."""
    test_user.subscription_tier = PlanType.PRO_MONTHLY
    test_user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    test_user.contact_credits = 2
    db_session.commit()

    # Contact deduction must consume from contact credits even if subscribed
    success = credit_service.deduct_contact_credits(db_session, test_user, amount=1, reason="unlock_line_manager")
    assert success is True

    db_session.refresh(test_user)
    assert test_user.contact_credits == 1

    # Insufficient contact credits should fail once exhausted
    success2 = credit_service.deduct_contact_credits(db_session, test_user, amount=1)
    assert success2 is True
    db_session.refresh(test_user)
    assert test_user.contact_credits == 0

    # Next attempt with 0 contact credits must fail (subscription does not grant free unlimited contacts)
    test_user.credits = 0  # ensure fallback credits are also 0
    db_session.commit()
    success3 = credit_service.deduct_contact_credits(db_session, test_user, amount=1)
    assert success3 is False
