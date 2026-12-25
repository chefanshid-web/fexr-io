"""
api/v1/payments.py
------------------
Payment endpoints for Stripe and Tap, plus cryptographically verified webhook handlers.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from api.deps import get_current_user
from database import get_db
from enums import PaymentProvider
from models import User, PaymentTransaction
from enums import PaymentStatus
from uuid import UUID
from schemas import CheckoutRequest, CheckoutResponse, TopUpRequest
from services.activity_service import record_activity_event
from services.payment_service import PaymentGateway, PRICING_TIERS
from enums import PlanType
from decimal import Decimal

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.get("/methods")
def payment_methods(purchase_tier: str, response: Response):
    """Expose only configured checkout choices, never credentials or failure details."""
    response.headers["Cache-Control"] = "no-store"
    if purchase_tier not in PRICING_TIERS:
        raise HTTPException(400, "Unknown purchase tier")
    return {"providers": [p.value for p in (PaymentProvider.DODO, PaymentProvider.STRIPE, PaymentProvider.TAP)
                          if PaymentGateway.live_checkout_ready(p, purchase_tier)]}


@router.get("/transactions/{transaction_id}")
def transaction_status(transaction_id: UUID, current_user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    tx = db.query(PaymentTransaction).filter_by(id=transaction_id, user_id=current_user.id).first()
    if not tx:
        raise HTTPException(404, "Transaction not found")
    settled = (tx.status == PaymentStatus.COMPLETED and tx.completed_at is not None
               and bool(tx.provider_transaction_id) and tx.amount > 0)
    return {"settled": settled, "status": tx.status.value}


@router.post("/checkout", response_model=CheckoutResponse)
def create_checkout(
    payload: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckoutResponse:
    """Creates a Stripe or Tap checkout session for the authenticated user."""
    gateway = PaymentGateway(db)
    try:
        result = gateway.create_checkout_session(
            user=current_user,
            provider=payload.provider,
            plan_type=payload.plan_type,
            amount=payload.amount,
            credits=payload.credits,
            currency=payload.currency,
            purchase_tier=payload.purchase_tier,
            application_id=payload.application_id,
            add_manager=payload.add_manager,
            return_path=payload.return_path,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(503, "Checkout provider unavailable.") from exc
    except Exception as exc:
        logger.exception(f"Checkout creation failed for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create checkout session. Please try again.",
        )
    record_activity_event(db, "checkout_started", user_id=current_user.id)
    db.commit()
    return CheckoutResponse(
        checkout_url=result["checkout_url"],
        transaction_id=result["transaction_id"],
        provider=payload.provider,
    )


@router.post("/topup", response_model=CheckoutResponse)
def create_topup(
    payload: TopUpRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckoutResponse:
    """Creates a wallet top-up checkout session for 25 AED (25 credits) or 50 AED (55 credits)."""
    tier_key = payload.tier
    if tier_key not in PRICING_TIERS:
        if f"tier_wallet_{tier_key}" in PRICING_TIERS:
            tier_key = f"tier_wallet_{tier_key}"
        elif f"tier_{tier_key}" in PRICING_TIERS:
            tier_key = f"tier_{tier_key}"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid top-up tier: {payload.tier}",
            )

    tier_meta = PRICING_TIERS[tier_key]
    gateway = PaymentGateway(db)
    provider = payload.provider or PaymentProvider.STRIPE
    try:
        result = gateway.create_checkout_session(
            user=current_user,
            provider=provider,
            plan_type=tier_meta.get("plan_type", PlanType.STARTER),
            amount=tier_meta["amount"],
            credits=tier_meta.get("vacancy_credits", 0),
            currency=tier_meta.get("currency", "AED"),
            purchase_tier=tier_key,
        )
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(503, "Checkout provider unavailable.") from exc
    except Exception as exc:
        logger.exception(f"Top-up checkout creation failed for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create top-up checkout session. Please try again.",
        )

    record_activity_event(db, "checkout_started", user_id=current_user.id)
    db.commit()
    return CheckoutResponse(
        checkout_url=result["checkout_url"],
        transaction_id=result["transaction_id"],
        provider=provider,
    )


@router.post("/webhook/stripe", include_in_schema=False)
async def stripe_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(None, alias="stripe-signature"),
    db: Session = Depends(get_db),
) -> Response:
    """
    Stripe webhook listener.
    Requires raw bytes to verify HMAC-SHA256 signature against STRIPE_WEBHOOK_SECRET.
    """
    if not stripe_signature:
        logger.warning("Stripe webhook received without stripe-signature header.")
        return Response(content="Missing signature header", status_code=status.HTTP_400_BAD_REQUEST)

    raw_body = await request.body()
    gateway = PaymentGateway(db)

    try:
        success = gateway.handle_webhook(
            provider=PaymentProvider.STRIPE,
            raw_body=raw_body,
            signature=stripe_signature,
        )
        if not success:
            return Response(content="Signature or payload invalid", status_code=status.HTTP_400_BAD_REQUEST)
        return Response(content="Webhook processed", status_code=status.HTTP_200_OK)

    except Exception as exc:
        logger.exception(f"Unexpected error processing Stripe webhook: {exc}")
        return Response(content="Internal error", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.post("/webhook/tap", include_in_schema=False)
async def tap_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    """
    Tap Payments webhook listener.
    Verifies GCC payment authorization (Mada, KNET, Apple Pay).
    """
    raw_body = await request.body()
    gateway = PaymentGateway(db)

    try:
        success = gateway.handle_webhook(
            provider=PaymentProvider.TAP,
            raw_body=raw_body,
            headers=dict(request.headers),
        )
        if not success:
            return Response(content="Signature or payload invalid", status_code=status.HTTP_400_BAD_REQUEST)
        return Response(content="Webhook processed", status_code=status.HTTP_200_OK)

    except Exception as exc:
        logger.exception(f"Unexpected error processing Tap webhook: {exc}")
        return Response(content="Internal error", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.post("/webhook/paddle", include_in_schema=False)
async def paddle_webhook(
    request: Request,
    paddle_signature: Optional[str] = Header(None, alias="Paddle-Signature"),
    db: Session = Depends(get_db),
) -> Response:
    """
    Paddle Billing webhook listener.
    Requires Paddle-Signature (ts=...;h1=...) verified via HMAC-SHA256 against PADDLE_WEBHOOK_SECRET.
    """
    if not paddle_signature:
        logger.warning("Paddle webhook received without Paddle-Signature header.")
        return Response(content="Missing signature header", status_code=status.HTTP_400_BAD_REQUEST)

    raw_body = await request.body()
    gateway = PaymentGateway(db)

    try:
        success = gateway.handle_webhook(
            provider=PaymentProvider.PADDLE,
            raw_body=raw_body,
            signature=paddle_signature,
            headers=dict(request.headers),
        )
        if not success:
            return Response(content="Signature or payload invalid", status_code=status.HTTP_400_BAD_REQUEST)
        return Response(content="Webhook processed", status_code=status.HTTP_200_OK)

    except Exception as exc:
        logger.exception(f"Unexpected error processing Paddle webhook: {exc}")
        return Response(content="Internal error", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.post("/webhook/dodo", include_in_schema=False)
async def dodo_webhook(
    request: Request,
    webhook_id: Optional[str] = Header(None, alias="webhook-id"),
    webhook_timestamp: Optional[str] = Header(None, alias="webhook-timestamp"),
    webhook_signature: Optional[str] = Header(None, alias="webhook-signature"),
    db: Session = Depends(get_db),
) -> Response:
    """
    Dodo Payments webhook listener.
    Requires Standard Webhooks headers (webhook-id, webhook-timestamp, webhook-signature)
    verified via HMAC-SHA256 against DODO_WEBHOOK_SECRET.
    """
    if not webhook_id or not webhook_timestamp or not webhook_signature:
        logger.warning("Dodo webhook received without required Standard Webhooks headers.")
        return Response(content="Missing signature headers", status_code=status.HTTP_400_BAD_REQUEST)

    raw_body = await request.body()
    gateway = PaymentGateway(db)

    try:
        success = gateway.handle_webhook(
            provider=PaymentProvider.DODO,
            raw_body=raw_body,
            signature=webhook_signature,
            headers=dict(request.headers),
        )
        if not success:
            return Response(content="Signature or payload invalid", status_code=status.HTTP_400_BAD_REQUEST)
        return Response(content="Webhook processed", status_code=status.HTTP_200_OK)

    except Exception as exc:
        logger.exception(f"Unexpected error processing Dodo webhook: {exc}")
        return Response(content="Internal error", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

