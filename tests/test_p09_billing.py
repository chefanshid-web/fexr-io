import pytest
from config import settings
from enums import PaymentProvider, PaymentStatus, PlanType
from services.payment_service import PaymentGateway
from models import PaymentTransaction, CreditLedger


@pytest.mark.parametrize("provider", list(PaymentProvider))
def test_no_mock_in_production(client, auth_headers, monkeypatch, provider):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, provider.name + "_WEBHOOK_SECRET", "")
    response = client.post("/api/v1/payments/topup", headers=auth_headers,
                           json={"tier": "topup_25", "provider": provider.value})
    assert response.status_code == 503


def test_settlement_identity_and_rollback(db_session, test_user, monkeypatch):
    tx = PaymentTransaction(user_id=test_user.id, provider=PaymentProvider.STRIPE,
                            provider_transaction_id="cs_order", amount=11.5, currency="AED",
                            purchase_tier="tier_single_unlock_10", vacancy_credits_granted=10,
                            plan_type=PlanType.STARTER, idempotency_key="stripe_order")
    db_session.add(tx)
    db_session.commit()
    gateway = PaymentGateway(db_session)
    meta = dict(transaction_id=str(tx.id), tier=tx.purchase_tier, user_id=str(tx.user_id))
    event = dict(id="cs_order", amount_total=1150, currency="aed", payment_status="paid", metadata=meta)

    def settle(**changes):
        return gateway._fulfill_payment("cs_order", str(tx.user_id), {**event, **changes},
                                        fallback_tx_id=str(tx.id), provider=tx.provider)

    for change in [dict(amount_total=1), dict(currency="usd"), dict(payment_status="unpaid"),
                   *[dict(metadata={**meta, key: "wrong"}) for key in meta]]:
        assert not settle(**change)
    assert tx.status == PaymentStatus.PENDING
    before = test_user.vacancy_credits

    def fail(*args, **kwargs):
        raise RuntimeError("activity write failed")

    monkeypatch.setattr("services.payment_service.record_activity_event", fail)
    with pytest.raises(RuntimeError):
        settle()
    db_session.rollback()
    assert tx.status == PaymentStatus.PENDING
    assert test_user.vacancy_credits == before
    assert db_session.query(CreditLedger).count() == 0
