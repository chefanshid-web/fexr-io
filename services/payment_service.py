"""
services/payment_service.py
---------------------------
Payment Gateway integration for FLEXIR.AI.
Supports:
  * Stripe (Global / Credit Cards)
  * Tap Payments (GCC / Mada / KNET / Apple Pay)
  * Localized AED pricing model and dual-wallet credit packages
"""

from __future__ import annotations

import hmac
import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

import requests
import stripe
from sqlalchemy.orm import Session

from config import settings
from enums import PaymentProvider, PaymentStatus, PlanType
from models import PaymentTransaction, User
from services import credit_service

logger = logging.getLogger(__name__)

stripe.api_key = settings.STRIPE_SECRET_KEY

# Localized AED Pricing Registry
PRICING_TIERS: dict[str, dict[str, Any]] = {
    "tier_vacancy_1": {
        "name": "1 Vacancy Application",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("10.00"),
        "currency": "AED",
        "vacancy_credits": 1,
        "contact_credits": 0,
    },
    "tier_vacancy_5": {
        "name": "5 Vacancy Applications",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("25.00"),
        "currency": "AED",
        "vacancy_credits": 5,
        "contact_credits": 0,
    },
    "tier_vacancy_10": {
        "name": "10 Vacancy Applications + 10 Free Contacts",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("49.00"),
        "currency": "AED",
        "vacancy_credits": 10,
        "contact_credits": 10,
    },
    "tier_unlimited": {
        "name": "Unlimited Monthly Career Co-Pilot",
        "plan_type": PlanType.PRO_MONTHLY,
        "amount": Decimal("99.00"),
        "currency": "AED",
        "vacancy_credits": 0,
        "contact_credits": 20,
    },
    "tier_contact_1": {
        "name": "1 Line Manager Contact Unlock",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("5.00"),
        "currency": "AED",
        "vacancy_credits": 0,
        "contact_credits": 1,
    },
    "tier_single_unlock_10": {
        "name": "Single Job Application Unlock",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("10.00"),
        "currency": "AED",
        "vacancy_credits": 10,
        "contact_credits": 0,
    },
    "tier_bundle_with_manager_20": {
        "name": "Job Application Unlock + UAE Line Manager Add-on",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("20.00"),
        "currency": "AED",
        "vacancy_credits": 10,
        "contact_credits": 1,
    },
    "tier_wallet_topup_25": {
        "name": "Wallet Top-up (25 AED / 25 Credits)",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("25.00"),
        "currency": "AED",
        "vacancy_credits": 25,
        "contact_credits": 0,
    },
    "tier_wallet_topup_50": {
        "name": "Wallet Top-up (50 AED / 55 Bonus Credits)",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("50.00"),
        "currency": "AED",
        "vacancy_credits": 55,
        "contact_credits": 0,
    },
    "topup_25": {
        "name": "Wallet Top-up (25 AED / 25 Credits)",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("25.00"),
        "currency": "AED",
        "vacancy_credits": 25,
        "contact_credits": 0,
    },
    "topup_50": {
        "name": "Wallet Top-up (50 AED / 55 Bonus Credits)",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("50.00"),
        "currency": "AED",
        "vacancy_credits": 55,
        "contact_credits": 0,
    },
    "tier_manager_addon_10": {
        "name": "UAE Line Manager Add-on",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("10.00"),
        "currency": "AED",
        "vacancy_credits": 0,
        "contact_credits": 1,
    },
}


GATEWAY_FEE_AED = Decimal("1.50")


class PaymentGateway:
    """Abstracts payment provider logic for Stripe and Tap Payments."""

    def __init__(self, db: Session):
        self.db = db

    def create_checkout_session(
        self,
        user: User,
        provider: PaymentProvider,
        plan_type: PlanType,
        amount: Decimal,
        credits: int = 0,
        currency: str = "AED",
        purchase_tier: Optional[str] = None,
    ) -> dict[str, Any]:
        """Creates a payment session and returns checkout redirect URL."""
        idempotency_key = f"{provider.value}_{user.id}_{uuid.uuid4().hex[:12]}"

        vacancy_credits_to_grant = credits
        contact_credits_to_grant = 0

        # Resolve tier details if provided
        if purchase_tier and purchase_tier in PRICING_TIERS:
            tier_meta = PRICING_TIERS[purchase_tier]
            plan_type = tier_meta["plan_type"]
            amount = tier_meta["amount"]
            currency = tier_meta["currency"]
            vacancy_credits_to_grant = tier_meta["vacancy_credits"]
            contact_credits_to_grant = tier_meta["contact_credits"]

        # Gateway Fee Pass-Through for paid checkouts in AED: add 1.50 AED processing fee line item
        fee_to_charge = Decimal("0.00")
        is_admin = getattr(user, "is_admin", False) or getattr(user, "role", "") == "admin"
        if not is_admin and amount > Decimal("0.00") and currency.upper() == "AED":
            fee_to_charge = GATEWAY_FEE_AED

        total_amount = amount + fee_to_charge

        # Record pending transaction with total authorized amount
        tx = PaymentTransaction(
            user_id=user.id,
            provider=provider,
            amount=total_amount,
            currency=currency,
            credits_granted=vacancy_credits_to_grant if vacancy_credits_to_grant > 0 else credits,
            purchase_tier=purchase_tier,
            vacancy_credits_granted=vacancy_credits_to_grant,
            contact_credits_granted=contact_credits_to_grant,
            plan_type=plan_type,
            status=PaymentStatus.PENDING,
            idempotency_key=idempotency_key,
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)

        if provider == PaymentProvider.STRIPE:
            checkout_url = self._create_stripe_session(
                user, tx, base_amount=amount, fee_amount=fee_to_charge, currency=currency
            )
        elif provider == PaymentProvider.TAP:
            checkout_url = self._create_tap_charge(user, tx, total_amount, currency)
        else:
            raise ValueError(f"Unsupported provider: {provider}")

        return {
            "checkout_url": checkout_url,
            "transaction_id": str(tx.id),
        }

    def _create_stripe_session(
        self,
        user: User,
        tx: PaymentTransaction,
        base_amount: Decimal,
        fee_amount: Decimal,
        currency: str,
    ) -> str:
        """Generates Stripe Checkout Session with gateway fee pass-through line item."""
        try:
            tier_name = PRICING_TIERS.get(tx.purchase_tier, {}).get("name") if tx.purchase_tier else None
            product_name = tier_name or f"FLEXIR.AI Plan - {tx.plan_type.value}"

            line_items = [
                {
                    "price_data": {
                        "currency": currency.lower(),
                        "unit_amount": int(base_amount * 100),
                        "product_data": {
                            "name": product_name,
                        },
                    },
                    "quantity": 1,
                }
            ]

            if fee_amount > Decimal("0.00"):
                line_items.append({
                    "price_data": {
                        "currency": currency.lower(),
                        "unit_amount": int(fee_amount * 100),
                        "product_data": {
                            "name": "Payment Processing Fee (Gateway Pass-Through)",
                        },
                    },
                    "quantity": 1,
                })

            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                customer_email=user.email,
                client_reference_id=str(user.id),
                line_items=line_items,
                mode="payment",
                success_url=f"{settings.FRONTEND_URL}/dashboard?payment=success&tx={tx.id}",
                cancel_url=f"{settings.FRONTEND_URL}/dashboard?payment=cancelled",
                metadata={"transaction_id": str(tx.id), "user_id": str(user.id)},
            )
            tx.provider_transaction_id = session.id
            self.db.commit()
            return session.url or f"{settings.FRONTEND_URL}/dashboard"
        except Exception as exc:
            logger.exception(f"Stripe session creation failed: {exc}")
            # Mock fallback for development if test key is unconfigured
            tx.provider_transaction_id = f"cs_mock_{uuid.uuid4().hex[:8]}"
            self.db.commit()
            return f"{settings.FRONTEND_URL}/dashboard?mock_payment={tx.id}"

    def _create_tap_charge(
        self, user: User, tx: PaymentTransaction, amount: Decimal, currency: str
    ) -> str:
        """Generates Tap charge URL for GCC Mada/KNET/Benefit."""
        url = "https://api.tap.company/v2/charges"
        headers = {
            "Authorization": f"Bearer {settings.TAP_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "amount": float(amount),
            "currency": currency.upper(),
            "customer": {"email": user.email},
            "source": {"id": "src_all"},
            "redirect": {
                "url": f"{settings.FRONTEND_URL}/dashboard?payment=success&tx={tx.id}"
            },
            "reference": {"transaction": str(tx.id), "order": str(tx.id)},
        }

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=10)
            if resp.status_code in (200, 201):
                data = resp.json()
                tx.provider_transaction_id = data.get("id")
                self.db.commit()
                return data.get("transaction", {}).get("url") or f"{settings.FRONTEND_URL}/dashboard"
        except Exception as exc:
            logger.exception(f"Tap API request failed: {exc}")

        # Fallback redirect for testing
        tx.provider_transaction_id = f"chg_tap_mock_{uuid.uuid4().hex[:8]}"
        self.db.commit()
        return f"{settings.FRONTEND_URL}/dashboard?mock_tap={tx.id}"

    def handle_webhook(
        self,
        provider: PaymentProvider,
        raw_body: bytes,
        signature: Optional[str] = None,
        headers: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Dispatches provider-specific webhook verification and processes credit grants."""
        if provider == PaymentProvider.STRIPE:
            return self._handle_stripe_webhook(raw_body, signature)
        elif provider == PaymentProvider.TAP:
            return self._handle_tap_webhook(raw_body, headers or {})
        return False

    def _handle_stripe_webhook(self, raw_body: bytes, signature: Optional[str]) -> bool:
        """Verifies raw bytes and event signature, grants credits idempotently."""
        if not signature:
            logger.warning("Missing stripe-signature")
            return False

        try:
            event = stripe.Webhook.construct_event(
                payload=raw_body,
                sig_header=signature,
                secret=settings.STRIPE_WEBHOOK_SECRET,
            )
        except Exception as exc:
            logger.warning(f"Stripe signature verification failed: {exc}")
            return False

        if event.get("type") == "checkout.session.completed":
            session_data = event["data"]["object"]
            provider_tx_id = session_data.get("id")
            client_ref_id = session_data.get("client_reference_id")
            return self._fulfill_payment(provider_tx_id, client_ref_id, session_data)

        return True

    def _handle_tap_webhook(self, raw_body: bytes, headers: dict[str, Any]) -> bool:
        """Handles Tap Payments charge webhook."""
        try:
            data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return False

        if not isinstance(data, dict) or not data.get("id"):
            logger.warning("Tap webhook missing required 'id' field in payload")
            return False

        provider_tx_id = data.get("id")
        status_val = data.get("status")

        if status_val == "CAPTURED":
            ref_tx = data.get("reference", {}).get("transaction")
            return self._fulfill_payment(provider_tx_id, None, data, fallback_tx_id=ref_tx)

        return True

    def _fulfill_payment(
        self,
        provider_tx_id: Optional[str],
        user_id_str: Optional[str],
        payload: dict[str, Any],
        fallback_tx_id: Optional[str] = None,
    ) -> bool:
        """Fulfills credits or subscription updates idempotently."""
        query = self.db.query(PaymentTransaction)
        if provider_tx_id:
            tx = query.filter(PaymentTransaction.provider_transaction_id == provider_tx_id).first()
        elif fallback_tx_id:
            try:
                tx = query.filter(PaymentTransaction.id == uuid.UUID(fallback_tx_id)).first()
            except ValueError:
                tx = None
        else:
            tx = None

        if not tx:
            logger.error(f"Transaction not found for provider ID {provider_tx_id}")
            return False

        # Idempotency guard: prevent duplicate credit grants
        if tx.status == PaymentStatus.COMPLETED:
            logger.info(f"Transaction {tx.id} already completed. Skipping credit grant.")
            return True

        user = self.db.query(User).filter(User.id == tx.user_id).first()
        if not user:
            return False

        # Update subscription or grant credits
        if tx.plan_type == PlanType.PRO_MONTHLY or tx.purchase_tier == "tier_unlimited":
            user.subscription_tier = PlanType.PRO_MONTHLY
            now = datetime.now(timezone.utc)
            current_expiry = user.subscription_expires_at or now
            base_date = max(now, current_expiry)
            user.subscription_expires_at = base_date + timedelta(days=30)
            logger.info(f"Updated user {user.id} PRO subscription to {user.subscription_expires_at}")

            # Grant 20 monthly bonus contact credits
            bonus_contacts = tx.contact_credits_granted if tx.contact_credits_granted > 0 else 20
            credit_service.grant_credits_package(
                db=self.db,
                user=user,
                vacancy_amount=0,
                contact_amount=bonus_contacts,
                reason="pro_monthly_bonus",
                reference_id=str(tx.id),
            )
        else:
            vac_to_grant = tx.vacancy_credits_granted
            cont_to_grant = tx.contact_credits_granted
            # Fallback for legacy transactions where vacancy_credits_granted is 0
            if vac_to_grant == 0 and cont_to_grant == 0:
                vac_to_grant = tx.credits_granted if tx.credits_granted > 0 else 5

            credit_service.grant_credits_package(
                db=self.db,
                user=user,
                vacancy_amount=vac_to_grant,
                contact_amount=cont_to_grant,
                reason="package_purchase",
                reference_id=str(tx.id),
            )

        tx.status = PaymentStatus.COMPLETED
        tx.completed_at = datetime.now(timezone.utc)
        tx.raw_payload = payload
        self.db.commit()

        # Option A Paid-Only Referral Reward: trigger +10 credits to referrer on first confirmed AED >= 10 payment
        if (tx.currency or "").upper() == "AED" and (tx.amount or Decimal("0.00")) >= Decimal("10.00"):
            credit_service.reward_referrer_on_first_paid_tx(
                db=self.db,
                referred_user=user,
                paid_amount_aed=tx.amount,
                tx_id=str(tx.id),
            )
        return True
