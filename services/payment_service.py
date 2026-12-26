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

import base64
import hmac
import hashlib
import json
import logging
import uuid
import time
from fastapi import HTTPException
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

import requests
import stripe
from sqlalchemy.orm import Session

from config import settings
from enums import ApplicationStatus, PaymentProvider, PaymentStatus, PlanType
from models import JobApplication, PaymentTransaction, Profile, User
from services import credit_service
from services.activity_service import record_activity_event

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
        "name": "Unlimited 30-day pass (one-time payment)",
        "plan_type": PlanType.PRO_MONTHLY,
        "amount": Decimal("99.00"),
        "currency": "AED",
        "vacancy_credits": 0,
        "contact_credits": 20,
    },
    "tier_contact_1": {
        "name": "1 Line Manager Contact Unlock",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("10.00"),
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
    "tier_cv_download_10": {
        "name": "CV Download Unlock (one-time)",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("10.00"),
        "currency": "AED",
        "vacancy_credits": 0,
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
    "tier_visa_sprint_3_25": {
        "name": "3-Pack Visa Sprint",
        "plan_type": PlanType.STARTER,
        "amount": Decimal("25.00"),
        "currency": "AED",
        "vacancy_credits": 30,
        "contact_credits": 0,
    },
}


GATEWAY_FEE_AED = Decimal("1.50")


class PaymentGateway:
    """Abstracts payment provider logic for Stripe and Tap Payments."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _resolve_frontend_base() -> str:
        raw = (settings.FRONTEND_URL or "https://flexir-ai.pages.dev").strip().rstrip("/")
        if not raw or "vercel.app" in raw.lower():
            return "https://flexir-ai.pages.dev"
        return raw

    @staticmethod
    def _resolve_api_base() -> str:
        raw = (settings.API_URL or "https://fexr-io.onrender.com").strip().rstrip("/")
        return raw or "https://fexr-io.onrender.com"

    @staticmethod
    def _checkout_return_url(
        frontend_base: str, pending_ctx: dict[str, Any], fallback: str
    ) -> str:
        """Honours a same-origin return_path so purchases can land back where they started."""
        path = str((pending_ctx or {}).get("return_path") or "").strip()
        if not path.startswith("/") or path.startswith("//"):
            return f"{frontend_base}{fallback}"
        joiner = "&" if "?" in path else "?"
        return f"{frontend_base}{path}{joiner}payment=success"

    @staticmethod
    def live_checkout_ready(provider: PaymentProvider, purchase_tier: Optional[str]) -> bool:
        if purchase_tier == "tier_unlimited" and provider not in (PaymentProvider.STRIPE, PaymentProvider.TAP):
            return False
        if purchase_tier and purchase_tier not in PRICING_TIERS:
            return False
        key, secret, live = {
            PaymentProvider.STRIPE: (settings.STRIPE_SECRET_KEY, settings.STRIPE_WEBHOOK_SECRET,
                                     settings.STRIPE_SECRET_KEY.startswith("sk_live_")),
            PaymentProvider.TAP: (settings.TAP_API_KEY, settings.TAP_WEBHOOK_SECRET,
                                  settings.TAP_API_KEY.startswith("sk_live_")),
            PaymentProvider.PADDLE: (settings.PADDLE_API_KEY, settings.PADDLE_WEBHOOK_SECRET,
                                     settings.PADDLE_ENVIRONMENT == "production" and PaymentGateway._resolve_paddle_price_id(purchase_tier)),
            PaymentProvider.DODO: (settings.DODO_API_KEY, settings.DODO_WEBHOOK_SECRET,
                                   settings.DODO_ENVIRONMENT == "live_mode" and PaymentGateway._resolve_dodo_product_id(purchase_tier)),
        }[provider]
        if not live or any(not value.strip() or any(x in value.lower() for x in ("mock", "sandbox", "your_key"))
                           for value in (key, secret)):
            return False
        return True

    def create_checkout_session(
        self,
        user: User,
        provider: PaymentProvider,
        plan_type: PlanType,
        amount: Decimal,
        credits: int = 0,
        currency: str = "AED",
        purchase_tier: Optional[str] = None,
        application_id: Optional[str] = None,
        add_manager: bool = False,
        return_path: Optional[str] = None,
    ) -> dict[str, Any]:
        """Creates a payment session and returns checkout redirect URL."""
        idempotency_key = f"{provider.value}_{user.id}_{uuid.uuid4().hex[:12]}"

        # Enforce server-authoritative pricing from PRICING_TIERS (never trust client price/credits).
        if not purchase_tier or purchase_tier not in PRICING_TIERS:
            raise ValueError(f"Invalid or unsupported purchase_tier: {purchase_tier!r}")

        if purchase_tier == "tier_unlimited" and provider not in (PaymentProvider.STRIPE, PaymentProvider.TAP):
            raise HTTPException(400, "This pass requires a one-time checkout.")
        if settings.production_billing and not self.live_checkout_ready(provider, purchase_tier):
            raise HTTPException(503, "Live checkout or webhook configuration is missing.")
        if application_id:
            app = self.db.query(JobApplication).filter_by(id=uuid.UUID(str(application_id)), user_id=user.id).first()
            if not app or purchase_tier not in {"tier_single_unlock_10", "tier_bundle_with_manager_20", "tier_manager_addon_10"}:
                raise ValueError("Invalid application or product")
            if purchase_tier == "tier_manager_addon_10" and not app.is_unlocked:
                raise ValueError("Unlock the application before purchasing an add-on")
            add_manager = purchase_tier != "tier_single_unlock_10"

        tier_meta = PRICING_TIERS[purchase_tier]
        plan_type = tier_meta["plan_type"]
        amount = tier_meta["amount"]
        currency = tier_meta["currency"]
        vacancy_credits_to_grant = tier_meta["vacancy_credits"]
        contact_credits_to_grant = tier_meta["contact_credits"]

        # Gateway Fee Pass-Through for paid checkouts in AED: add 1.50 AED processing fee line item
        fee_to_charge = Decimal("0.00")
        is_admin = (
            getattr(user, "is_admin", False)
            or getattr(user, "is_superuser", False)
            or getattr(user, "role", "") == "admin"
        )
        if not is_admin and amount > Decimal("0.00") and currency.upper() == "AED":
            fee_to_charge = GATEWAY_FEE_AED

        total_amount = amount + fee_to_charge
        pending_ctx: Optional[dict[str, Any]] = None
        if application_id:
            pending_ctx = {
                "pending_application_id": str(application_id),
                "add_manager": bool(add_manager),
            }
        safe_return_path = (return_path or "").strip()
        if safe_return_path.startswith("/") and not safe_return_path.startswith("//"):
            pending_ctx = pending_ctx or {}
            pending_ctx["return_path"] = safe_return_path

        # Record pending transaction with total authorized amount
        tx = PaymentTransaction(
            user_id=user.id,
            provider=provider,
            amount=total_amount,
            currency=currency,
            credits_granted=vacancy_credits_to_grant,
            purchase_tier=purchase_tier,
            vacancy_credits_granted=vacancy_credits_to_grant,
            contact_credits_granted=contact_credits_to_grant,
            plan_type=plan_type,
            status=PaymentStatus.PENDING,
            idempotency_key=idempotency_key,
            raw_payload=pending_ctx,
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)

        if provider == PaymentProvider.DODO:
            checkout_url = self._create_dodo_checkout(user, tx)
        elif provider == PaymentProvider.PADDLE:
            checkout_url = self._create_paddle_transaction(user, tx)
        elif provider == PaymentProvider.STRIPE:
            checkout_url = self._create_stripe_session(
                user, tx, base_amount=amount, fee_amount=fee_to_charge, currency=currency
            )
        elif provider == PaymentProvider.TAP:
            checkout_url = self._create_tap_charge(user, tx, total_amount, currency)
        else:
            raise ValueError(f"Unsupported provider: {provider}")

        if settings.production_billing and (
            not tx.provider_transaction_id or not checkout_url or not checkout_url.startswith("https://")
            or "mock" in checkout_url.lower() or "mock" in tx.provider_transaction_id.lower()
            or checkout_url.startswith(self._resolve_frontend_base() + "/")
        ):
            raise HTTPException(503, "Payment provider did not return a live checkout.")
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
        frontend_base = self._resolve_frontend_base()
        pending_ctx = tx.raw_payload if isinstance(tx.raw_payload, dict) else {}
        metadata = {
            "transaction_id": str(tx.id),
            "user_id": str(user.id),
            "tier": tx.purchase_tier,
            "application_id": str(pending_ctx.get("pending_application_id") or ""),
            "add_manager": str(bool(pending_ctx.get("add_manager"))).lower(),
        }
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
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
                success_url=self._checkout_return_url(
                    frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                ),
                cancel_url=f"{frontend_base}/dashboard?payment=cancelled",
                metadata=metadata,
            )
            tx.provider_transaction_id = session.id
            self.db.commit()
            return session.url or f"{frontend_base}/dashboard"
        except Exception as exc:
            stripe_key = (settings.STRIPE_SECRET_KEY or "").strip()
            if stripe_key and not stripe_key.startswith("sk_test_mock"):
                logger.exception(f"Stripe session creation failed with live key: {exc}")
                raise RuntimeError("Stripe checkout session creation failed.") from exc
            logger.warning("Stripe mock/sandbox mode active (no live key configured); returning sandbox checkout URL.")
            # Mock fallback for development when live key is unconfigured
            if settings.production_billing:
                raise HTTPException(503, "Live checkout is unavailable.")
            tx.provider_transaction_id = f"cs_mock_{uuid.uuid4().hex[:8]}"
            self.db.commit()
            return f"{frontend_base}/dashboard?mock_payment={tx.id}"

    def _create_tap_charge(
        self, user: User, tx: PaymentTransaction, amount: Decimal, currency: str
    ) -> str:
        """Generates Tap charge URL for GCC Mada/KNET/Benefit with redirect + post webhook URL."""
        frontend_base = self._resolve_frontend_base()
        api_base = self._resolve_api_base()
        pending_ctx = tx.raw_payload if isinstance(tx.raw_payload, dict) else {}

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
                "url": self._checkout_return_url(
                    frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                )
            },
            "post": {
                "url": f"{api_base}/api/v1/payments/webhook/tap"
            },
            "reference": {"transaction": str(tx.id), "order": str(tx.id)},
            "metadata": {
                "transaction_id": str(tx.id),
                "user_id": str(user.id),
                "tier": tx.purchase_tier,
                "application_id": str(pending_ctx.get("pending_application_id") or ""),
                "add_manager": str(bool(pending_ctx.get("add_manager"))).lower(),
            },
        }

        tap_key = (settings.TAP_API_KEY or "").strip()
        is_tap_live = bool(tap_key) and not tap_key.startswith("sk_test_mock")
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=10)
            if resp.status_code in (200, 201):
                data = resp.json()
                tx.provider_transaction_id = data.get("id")
                self.db.commit()
                return data.get("transaction", {}).get("url") or f"{frontend_base}/dashboard"
            if is_tap_live:
                raise RuntimeError(f"Tap API returned HTTP {resp.status_code}")
        except Exception as exc:
            if is_tap_live:
                logger.exception(f"Tap API request failed with live key: {exc}")
                raise RuntimeError("Tap checkout creation failed.") from exc
            logger.warning("Tap mock/sandbox mode active (no live key configured); returning sandbox checkout URL.")

        # Fallback redirect for unconfigured sandbox/dev
        if settings.production_billing:
            raise HTTPException(503, "Live checkout is unavailable.")
        tx.provider_transaction_id = f"chg_tap_mock_{uuid.uuid4().hex[:8]}"
        self.db.commit()
        return f"{frontend_base}/dashboard?mock_tap={tx.id}"

    @staticmethod
    def _resolve_paddle_price_id(purchase_tier: Optional[str]) -> str:
        """Maps internal tier identifier to configured Paddle Price ID."""
        tier_map = {
            "tier_single_unlock_10": settings.PADDLE_PRICE_SINGLE,
            "tier_cv_download_10": settings.PADDLE_PRICE_SINGLE,
            "tier_vacancy_1": settings.PADDLE_PRICE_SINGLE,
            "tier_bundle_with_manager_20": settings.PADDLE_PRICE_BUNDLE,
            "tier_manager_addon_10": settings.PADDLE_PRICE_ADDON_MANAGER,
            "tier_contact_1": settings.PADDLE_PRICE_ADDON_MANAGER,
            "topup_25": settings.PADDLE_PRICE_TOPUP_25,
            "tier_wallet_topup_25": settings.PADDLE_PRICE_TOPUP_25,
            "tier_visa_sprint_3_25": settings.PADDLE_PRICE_TOPUP_25,
            "tier_vacancy_5": settings.PADDLE_PRICE_TOPUP_25,
            "topup_50": settings.PADDLE_PRICE_TOPUP_50,
            "tier_wallet_topup_50": settings.PADDLE_PRICE_TOPUP_50,
            "tier_vacancy_10": settings.PADDLE_PRICE_TOPUP_50,
            "tier_unlimited": settings.PADDLE_PRICE_PRO_MONTHLY,
        }
        return (tier_map.get(purchase_tier or "", "") or "").strip()

    def _create_paddle_transaction(self, user: User, tx: PaymentTransaction) -> str:
        """Creates a Paddle Billing Merchant-of-Record transaction and returns checkout URL."""
        frontend_base = self._resolve_frontend_base()
        pending_ctx = tx.raw_payload if isinstance(tx.raw_payload, dict) else {}
        paddle_key = (settings.PADDLE_API_KEY or "").strip()
        price_id = self._resolve_paddle_price_id(tx.purchase_tier)
        is_prod = (settings.PADDLE_ENVIRONMENT or "").strip().lower() == "production"
        api_url = "https://api.paddle.com/transactions" if is_prod else "https://sandbox-api.paddle.com/transactions"

        if paddle_key and not paddle_key.startswith("pdl_mock") and price_id:
            # Note: Paddle catalog price_id MUST include GATEWAY_FEE_AED (1.50 AED) for AED paid tiers;
            # _matches_order strictly verifies grand_total == tx.amount * 100.
            headers = {
                "Authorization": f"Bearer {paddle_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "items": [{"price_id": price_id, "quantity": 1}],
                "collection_mode": "automatic",
                "custom_data": {
                    "transaction_id": str(tx.id),
                    "user_id": str(user.id),
                    "tier": tx.purchase_tier or "",
                    "application_id": str(pending_ctx.get("pending_application_id") or ""),
                    "include_manager": bool(pending_ctx.get("add_manager")),
                },
                "checkout": {
                    "url": self._checkout_return_url(
                        frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                    )
                },
            }
            try:
                resp = requests.post(api_url, json=payload, headers=headers, timeout=10)
                if resp.status_code in (200, 201):
                    data = resp.json()
                    tx_data = data.get("data") if isinstance(data.get("data"), dict) else data
                    if isinstance(tx_data, dict):
                        tx.provider_transaction_id = tx_data.get("id")
                        self.db.commit()
                        checkout_url = (tx_data.get("checkout") or {}).get("url")
                        return checkout_url or self._checkout_return_url(
                            frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                        )
                raise RuntimeError(f"Paddle transaction creation returned HTTP {resp.status_code}")
            except Exception as exc:
                logger.exception(f"Paddle API request failed: {exc}")
                raise RuntimeError("Paddle checkout creation failed.") from exc

        # Clean sandbox/mock fallback when live Paddle API key or price ID is unset
        if settings.production_billing:
            raise HTTPException(503, "Live checkout is unavailable.")
        tx.provider_transaction_id = f"txn_paddle_mock_{uuid.uuid4().hex[:8]}"
        self.db.commit()
        return f"{frontend_base}/dashboard?mock_paddle={tx.id}"

    @staticmethod
    def _resolve_dodo_product_id(purchase_tier: Optional[str]) -> str:
        """Maps internal tier identifier to configured Dodo Payments Product ID."""
        tier_map = {
            "tier_single_unlock_10": settings.DODO_PRODUCT_SINGLE,
            "tier_cv_download_10": settings.DODO_PRODUCT_SINGLE,
            "tier_vacancy_1": settings.DODO_PRODUCT_SINGLE,
            "tier_bundle_with_manager_20": settings.DODO_PRODUCT_BUNDLE,
            "tier_manager_addon_10": settings.DODO_PRODUCT_ADDON_MANAGER,
            "tier_contact_1": settings.DODO_PRODUCT_ADDON_MANAGER,
            "topup_25": settings.DODO_PRODUCT_TOPUP_25,
            "tier_wallet_topup_25": settings.DODO_PRODUCT_TOPUP_25,
            "tier_visa_sprint_3_25": settings.DODO_PRODUCT_TOPUP_25,
            "tier_vacancy_5": settings.DODO_PRODUCT_TOPUP_25,
            "topup_50": settings.DODO_PRODUCT_TOPUP_50,
            "tier_wallet_topup_50": settings.DODO_PRODUCT_TOPUP_50,
            "tier_vacancy_10": settings.DODO_PRODUCT_TOPUP_50,
            "tier_unlimited": settings.DODO_PRODUCT_PRO_MONTHLY,
        }
        return (tier_map.get(purchase_tier or "", "") or "").strip()

    def _create_dodo_checkout(self, user: User, tx: PaymentTransaction) -> str:
        """Creates a Dodo Payments Merchant-of-Record Checkout Session and returns hosted checkout URL."""
        frontend_base = self._resolve_frontend_base()
        pending_ctx = tx.raw_payload if isinstance(tx.raw_payload, dict) else {}
        dodo_key = (settings.DODO_API_KEY or "").strip()
        product_id = self._resolve_dodo_product_id(tx.purchase_tier)
        is_live = (settings.DODO_ENVIRONMENT or "").strip().lower() == "live_mode"
        api_url = (
            "https://live.dodopayments.com/checkouts"
            if is_live
            else "https://test.dodopayments.com/checkouts"
        )

        if dodo_key and not dodo_key.startswith(("dodo_mock", "mock_")) and product_id:
            # Note: Dodo catalog product_id MUST include GATEWAY_FEE_AED (1.50 AED) for AED paid tiers;
            # _matches_order strictly verifies total_amount == tx.amount * 100.
            headers = {
                "Authorization": f"Bearer {dodo_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "product_cart": [{"product_id": product_id, "quantity": 1}],
                "customer": {"email": user.email},
                "metadata": {
                    "transaction_id": str(tx.id),
                    "user_id": str(user.id),
                    "tier": tx.purchase_tier or "",
                    "application_id": str(pending_ctx.get("pending_application_id") or ""),
                    "include_manager": str(bool(pending_ctx.get("add_manager"))).lower(),
                },
                "return_url": self._checkout_return_url(
                    frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                ),
            }
            try:
                resp = requests.post(api_url, json=payload, headers=headers, timeout=10)
                if resp.status_code in (200, 201):
                    data = resp.json()
                    tx_data = data.get("data") if isinstance(data.get("data"), dict) else data
                    if isinstance(tx_data, dict):
                        sess_id = tx_data.get("session_id") or tx_data.get("id")
                        if sess_id:
                            tx.provider_transaction_id = sess_id
                            self.db.commit()
                        checkout_url = tx_data.get("checkout_url") or tx_data.get("url")
                        return checkout_url or self._checkout_return_url(
                            frontend_base, pending_ctx, f"/dashboard?payment=success&tx={tx.id}"
                        )
                raise RuntimeError(f"Dodo checkout creation returned HTTP {resp.status_code}")
            except Exception as exc:
                logger.exception(f"Dodo Payments API request failed: {exc}")
                raise RuntimeError("Dodo checkout creation failed.") from exc

        # Clean sandbox/mock fallback when live Dodo API key or product ID is unset
        if settings.production_billing:
            raise HTTPException(503, "Live checkout is unavailable.")
        tx.provider_transaction_id = f"dodo_mock_{uuid.uuid4().hex[:8]}"
        self.db.commit()
        return f"{frontend_base}/dashboard?mock_dodo={tx.id}"

    def handle_webhook(
        self,
        provider: PaymentProvider,
        raw_body: bytes,
        signature: Optional[str] = None,
        headers: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Dispatches provider-specific webhook verification and processes credit grants."""
        if provider == PaymentProvider.DODO:
            return self._handle_dodo_webhook(raw_body, headers or {})
        elif provider == PaymentProvider.PADDLE:
            return self._handle_paddle_webhook(raw_body, signature, headers or {})
        elif provider == PaymentProvider.STRIPE:
            return self._handle_stripe_webhook(raw_body, signature)
        elif provider == PaymentProvider.TAP:
            return self._handle_tap_webhook(raw_body, headers or {})
        return False

    @staticmethod
    def _verify_dodo_signature(raw_body: bytes, headers: dict[str, Any]) -> bool:
        """Verifies Standard Webhooks HMAC-SHA256 signature (webhook-id, webhook-timestamp, webhook-signature)."""
        secret = (settings.DODO_WEBHOOK_SECRET or "").strip()
        if not secret or "mock" in secret.lower():
            return False

        lower_headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        wh_id = (lower_headers.get("webhook-id") or "").strip()
        wh_ts = (lower_headers.get("webhook-timestamp") or "").strip()
        wh_sig = (lower_headers.get("webhook-signature") or "").strip()
        if not wh_id or not wh_sig or not wh_ts.isdecimal() or len(wh_ts) > 12 or abs(time.time() - int(wh_ts)) > 300:
            return False

        raw_secret = secret[6:] if secret.startswith("whsec_") else secret
        try:
            key_bytes = base64.b64decode(raw_secret) if secret.startswith("whsec_") else raw_secret.encode("utf-8")
        except Exception:
            return False

        signed_payload = f"{wh_id}.{wh_ts}.".encode("utf-8") + raw_body
        expected_b64 = base64.b64encode(hmac.new(key_bytes, signed_payload, hashlib.sha256).digest()).decode("utf-8")

        for token in wh_sig.split():
            sig_part = token.split(",", 1)[1].strip() if "," in token else token.strip()
            if hmac.compare_digest(sig_part, expected_b64):
                return True
        return False

    def _handle_dodo_webhook(self, raw_body: bytes, headers: dict[str, Any]) -> bool:
        """Verifies Standard Webhooks signature and fulfills Dodo payment.succeeded / subscription.active events idempotently."""
        if not self._verify_dodo_signature(raw_body, headers):
            logger.warning("Dodo webhook signature verification failed.")
            return False

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return False

        if not isinstance(event, dict):
            return False

        event_type = (event.get("type") or event.get("event_type") or "").strip().lower()
        if event_type == "payment.succeeded":
            data_obj = event.get("data") or {}
            if not isinstance(data_obj, dict):
                return False
            provider_tx_id = (
                data_obj.get("checkout_session_id")
                or data_obj.get("payment_id")
                or data_obj.get("subscription_id")
                or data_obj.get("id")
            )
            meta = data_obj.get("metadata") if isinstance(data_obj.get("metadata"), dict) else {}
            fallback_tx_id = meta.get("transaction_id")
            user_id_str = meta.get("user_id")
            if not provider_tx_id and not fallback_tx_id:
                return False
            return self._fulfill_payment(
                provider=PaymentProvider.DODO, provider_tx_id=provider_tx_id,
                user_id_str=user_id_str,
                payload=data_obj,
                fallback_tx_id=fallback_tx_id,
            )

        return True

    @staticmethod
    def _verify_paddle_signature(raw_body: bytes, signature: Optional[str]) -> bool:
        """Verifies Paddle-Signature (ts=...;h1=...) HMAC-SHA256 against PADDLE_WEBHOOK_SECRET."""
        secret = (settings.PADDLE_WEBHOOK_SECRET or "").strip()
        if not secret or "mock" in secret.lower() or not signature:
            return False

        ts_val = ""
        h1_vals: list[str] = []
        for part in str(signature).split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip().lower()
            v = v.strip()
            if k == "ts":
                ts_val = v
            elif k == "h1":
                h1_vals.append(v)

        if not h1_vals or not ts_val.isdecimal() or len(ts_val) > 12 or abs(time.time() - int(ts_val)) > 300:
            return False

        signed_payload = f"{ts_val}:".encode("utf-8") + raw_body
        expected_sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(cand.lower(), expected_sig.lower()) for cand in h1_vals)

    def _handle_paddle_webhook(
        self, raw_body: bytes, signature: Optional[str], headers: dict[str, Any]
    ) -> bool:
        """Verifies Paddle-Signature and fulfills transaction.completed events idempotently."""
        lower_headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        sig_header = signature or lower_headers.get("paddle-signature")
        if not self._verify_paddle_signature(raw_body, sig_header):
            logger.warning("Paddle webhook signature verification failed.")
            return False

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return False

        if not isinstance(event, dict):
            return False

        event_type = event.get("event_type") or event.get("type")
        if event_type == "transaction.completed":
            tx_obj = event.get("data") or {}
            if not isinstance(tx_obj, dict) or not tx_obj.get("id"):
                return False
            provider_tx_id = tx_obj.get("id")
            custom_data = tx_obj.get("custom_data") if isinstance(tx_obj.get("custom_data"), dict) else {}
            fallback_tx_id = custom_data.get("transaction_id")
            user_id_str = custom_data.get("user_id")
            return self._fulfill_payment(
                provider_tx_id=provider_tx_id,
                user_id_str=user_id_str,
                payload=tx_obj, provider=PaymentProvider.PADDLE,
                fallback_tx_id=fallback_tx_id,
            )

        return True

    def _handle_stripe_webhook(self, raw_body: bytes, signature: Optional[str]) -> bool:
        """Verifies raw bytes and event signature, grants credits idempotently."""
        if not signature or not settings.STRIPE_WEBHOOK_SECRET.strip() or "mock" in settings.STRIPE_WEBHOOK_SECRET.lower():
            logger.warning("Missing stripe-signature")
            return False

        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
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
            payment_status = session_data.get("payment_status")
            if payment_status != "paid":
                logger.info(f"Stripe checkout session {session_data.get('id')} status={payment_status}; awaiting settlement.")
                return True
            provider_tx_id = session_data.get("id")
            client_ref_id = session_data.get("client_reference_id")
            fallback_tx_id = (session_data.get("metadata") or {}).get("transaction_id")
            return self._fulfill_payment(
                provider_tx_id,
                client_ref_id,
                session_data, provider=PaymentProvider.STRIPE,
                fallback_tx_id=fallback_tx_id,
            )

        return True

    def _verify_tap_signature(self, data: dict[str, Any], raw_body: bytes, headers: dict[str, Any]) -> bool:
        """Verifies Tap webhook hashstring header via HMAC-SHA256. Never honors missing/mock secrets."""
        secret = (settings.TAP_WEBHOOK_SECRET or "").strip()
        if not secret or secret.startswith("mock_"):
            logger.error("Tap webhook rejected: TAP_WEBHOOK_SECRET is missing or mock.")
            return False

        lower_headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        sig = (lower_headers.get("hashstring") or lower_headers.get("x-tap-signature") or "").strip()
        if not sig:
            logger.warning("Missing Tap webhook hashstring signature header.")
            return False

        # Tap canonical hashstring fields + raw-body fallback digest
        ref = data.get("reference") or {}
        tx_meta = data.get("transaction") or {}
        amount_val = data.get("amount", "")
        if isinstance(amount_val, float):
            amount_str = f"{amount_val:.2f}"
        else:
            amount_str = str(amount_val or "")

        canonical = (
            f"x_id{data.get('id', '')}"
            f"x_amount{amount_str}"
            f"x_currency{data.get('currency', '')}"
            f"x_gateway_reference{ref.get('gateway', '')}"
            f"x_payment_reference{ref.get('payment', '')}"
            f"x_status{data.get('status', '')}"
            f"x_created{tx_meta.get('created', '')}"
        ).encode("utf-8")

        expected_canonical = hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
        expected_raw = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig.lower(), expected_canonical.lower()) or hmac.compare_digest(
            sig.lower(), expected_raw.lower()
        )

    def _handle_tap_webhook(self, raw_body: bytes, headers: dict[str, Any]) -> bool:
        """Handles Tap Payments charge webhook with signature validation and idempotency."""
        try:
            data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return False

        if not isinstance(data, dict) or not data.get("id"):
            logger.warning("Tap webhook missing required 'id' field in payload")
            return False

        if not self._verify_tap_signature(data, raw_body, headers):
            logger.warning("Tap webhook signature verification failed.")
            return False

        provider_tx_id = data.get("id")
        status_val = data.get("status")

        if status_val == "CAPTURED":
            ref_tx = (data.get("reference") or {}).get("transaction") or (data.get("metadata") or {}).get("transaction_id")
            return self._fulfill_payment(provider_tx_id, (data.get("metadata") or {}).get("user_id"),
                                         data, provider=PaymentProvider.TAP, fallback_tx_id=ref_tx)

        return True

    def _matches_order(self, tx, data):
        meta = data.get("custom_data" if tx.provider == PaymentProvider.PADDLE else "metadata")
        if tx.status == PaymentStatus.PENDING:
            expected_app = (tx.raw_payload or {}).get("pending_application_id")
            if isinstance(meta, dict) and (meta.get("application_id") or None) != expected_app:
                return False
        if not isinstance(meta, dict) or tx.purchase_tier not in PRICING_TIERS or (
            meta.get("tier") != tx.purchase_tier or meta.get("user_id") != str(tx.user_id)
            or meta.get("transaction_id") != str(tx.id)
        ):
            return False
        currency = data.get("currency")
        total = tx.amount * 100
        if tx.provider == PaymentProvider.STRIPE:
            received_amount = data.get("amount_total")
            if received_amount != total:
                logger.error(
                    "Webhook amount mismatch [STRIPE] tx_id=%s tier=%s expected=%s received=%s",
                    tx.id, tx.purchase_tier, total, received_amount,
                )
            return (data.get("payment_status") == "paid" and received_amount == total
                    and currency == tx.currency.lower() and data.get("id") == tx.provider_transaction_id)
        if tx.provider == PaymentProvider.TAP:
            raw_amount = data.get("amount", "")
            amount_ok = (
                str(raw_amount).replace(".", "", 1).isdigit()
                and Decimal(str(raw_amount)) == tx.amount
            )
            if not amount_ok:
                logger.error(
                    "Webhook amount mismatch [TAP] tx_id=%s tier=%s expected=%s received=%s",
                    tx.id, tx.purchase_tier, tx.amount, raw_amount,
                )
            return (data.get("status") == "CAPTURED" and currency == tx.currency
                    and data.get("id") == tx.provider_transaction_id
                    and amount_ok)
        if tx.provider == PaymentProvider.PADDLE:
            items = data.get("items") or []
            price = self._resolve_paddle_price_id(tx.purchase_tier)
            received_total = data.get("details", {}).get("totals", {}).get("grand_total")
            expected_total = str(int(total))
            if received_total != expected_total:
                logger.error(
                    "Webhook amount mismatch [PADDLE] tx_id=%s tier=%s expected=%s received=%s (verify catalog includes 1.50 AED gateway fee)",
                    tx.id, tx.purchase_tier, expected_total, received_total,
                )
            return (bool(price) and data.get("status") == "completed" and data.get("currency_code") == tx.currency
                    and data.get("id") == tx.provider_transaction_id
                    and received_total == expected_total
                    and len(items) == 1 and items[0].get("quantity") == 1
                    and items[0].get("price", {}).get("id") == price)
        cart = data.get("product_cart") or []
        product = self._resolve_dodo_product_id(tx.purchase_tier)
        received_dodo_total = data.get("total_amount")
        if received_dodo_total != total:
            logger.error(
                "Webhook amount mismatch [DODO] tx_id=%s tier=%s expected=%s received=%s (verify catalog includes 1.50 AED gateway fee)",
                tx.id, tx.purchase_tier, total, received_dodo_total,
            )
        return (bool(product) and data.get("status") == "succeeded" and currency == tx.currency
                and data.get("checkout_session_id") == tx.provider_transaction_id and bool(data.get("payment_id"))
                and received_dodo_total == total and len(cart) == 1
                and cart[0].get("quantity") == 1 and cart[0].get("product_id") == product)

    def _fulfill_payment(self, provider_tx_id, user_id_str, payload, fallback_tx_id=None, *, provider):
        if settings.production_billing and "mock" in str(provider_tx_id).lower():
            return False
        if not provider_tx_id or not fallback_tx_id:
            return False
        tx = self.db.query(PaymentTransaction).populate_existing().filter_by(
            provider=provider, provider_transaction_id=provider_tx_id
        ).with_for_update().first()
        if not tx or str(tx.id) != fallback_tx_id or str(tx.user_id) != user_id_str:
            return False
        try:
            if not self._matches_order(tx, payload):
                return False
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            return False

        # Idempotency guard: prevent duplicate credit grants or duplicate unlock dispatches
        if tx.status == PaymentStatus.COMPLETED:
            logger.info(f"Transaction {tx.id} already completed. Skipping credit grant.")
            return True

        if tx.status != PaymentStatus.PENDING:
            return False
        user = self.db.query(User).populate_existing().filter(User.id == tx.user_id).with_for_update().first()
        if not user:
            return False

        pending_ctx = dict(tx.raw_payload) if isinstance(tx.raw_payload, dict) else {}
        app_id_str = pending_ctx.get("pending_application_id")
        wants_manager = tx.purchase_tier in ("tier_bundle_with_manager_20", "tier_manager_addon_10")

        target_app: Optional[JobApplication] = None
        if app_id_str:
            try:
                target_app = (
                    self.db.query(JobApplication)
                    .filter(
                        JobApplication.id == uuid.UUID(str(app_id_str)),
                        JobApplication.user_id == user.id,
                    )
                    .first()
                )
            except ValueError:
                target_app = None

        if app_id_str and target_app is None:
            return False
        if target_app is not None:
            now_utc = datetime.now(timezone.utc)
            if not target_app.is_unlocked:
                target_app.is_unlocked = True
                target_app.unlocked_at = now_utc
                if not getattr(target_app, "application_status", None):
                    target_app.application_status = "unlocked"
                if target_app.status == ApplicationStatus.MATCHED:
                    target_app.status = ApplicationStatus.PACKAGE_READY
            if wants_manager:
                target_app.has_manager_addon = True
        elif tx.plan_type == PlanType.PRO_MONTHLY or tx.purchase_tier == "tier_unlimited":
            user.subscription_tier = PlanType.PRO_MONTHLY
            now = datetime.now(timezone.utc)
            current_expiry = user.subscription_expires_at or now
            if current_expiry.tzinfo is None:
                current_expiry = current_expiry.replace(tzinfo=timezone.utc)
            base_date = max(now, current_expiry)
            user.subscription_expires_at = base_date + timedelta(days=30)
            logger.info(f"Updated user {user.id} PRO subscription to {user.subscription_expires_at}")

            # Grant 20 monthly bonus contact credits
            bonus_contacts = tx.contact_credits_granted if tx.contact_credits_granted > 0 else 20
            credit_service.grant_credits_package(
                db=self.db, commit=False,
                user=user,
                vacancy_amount=0,
                contact_amount=bonus_contacts,
                reason="pro_monthly_bonus",
                reference_id=str(tx.id),
            )
        elif tx.purchase_tier == "tier_cv_download_10":
            profile = self.db.query(Profile).filter(Profile.user_id == user.id).first()
            if profile is not None:
                profile.cv_download_unlocked = True
                profile.cv_unlocked_at = datetime.now(timezone.utc)
                logger.info(f"Granted CV download entitlement to user {user.id}")
            else:
                return False
        else:
            vac_to_grant = tx.vacancy_credits_granted
            cont_to_grant = tx.contact_credits_granted
            if not vac_to_grant and not cont_to_grant:
                return False

            credit_service.grant_credits_package(
                db=self.db, commit=False,
                user=user,
                vacancy_amount=vac_to_grant,
                contact_amount=cont_to_grant,
                reason="package_purchase",
                reference_id=str(tx.id),
            )

        claimed = self.db.query(PaymentTransaction).filter_by(
            id=tx.id, status=PaymentStatus.PENDING
        ).update({"status": PaymentStatus.COMPLETED}, synchronize_session="fetch")
        if not claimed:
            self.db.rollback()
            return False
        tx.completed_at = datetime.now(timezone.utc)
        tx.raw_payload = payload
        record_activity_event(self.db, "payment_succeeded", user_id=user.id)
        self.db.commit()

        # Dispatch 5-file email bundle via HeadBot immediately after unlocking target application
        if target_app is not None:
            try:
                from bots.head_bot import HeadBot

                head_bot = HeadBot(self.db)
                head_bot.process_application_ready(target_app)
            except Exception as exc:
                logger.warning(f"Failed to dispatch 5-file email bundle after payment for {target_app.id}: {exc}")

        # Option A Paid-Only Referral Reward: trigger +10 credits to referrer on first confirmed AED >= 10 payment
        if (tx.currency or "").upper() == "AED" and (tx.amount or Decimal("0.00")) >= Decimal("10.00"):
            credit_service.reward_referrer_on_first_paid_tx(
                db=self.db,
                referred_user=user,
                paid_amount_aed=tx.amount,
                tx_id=str(tx.id),
            )
        return True
