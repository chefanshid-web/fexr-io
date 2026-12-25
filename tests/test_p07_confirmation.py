from datetime import datetime, timezone
from enums import PaymentProvider, PaymentStatus, PlanType
from models import PaymentTransaction


def test_checkout_requires_owned_settlement(client, auth_headers, db_session, test_user):
    tx = PaymentTransaction(user_id=test_user.id, provider=PaymentProvider.STRIPE,
                            amount=10, plan_type=PlanType.STARTER, idempotency_key="test")
    db_session.add(tx)
    db_session.commit()
    path = f"/api/v1/payments/transactions/{tx.id}"
    assert not client.get(path, headers=auth_headers).json()["settled"]
    tx.status = PaymentStatus.COMPLETED
    tx.completed_at = datetime.now(timezone.utc)
    tx.provider_transaction_id = "cs_123"
    db_session.commit()
    assert client.get(path, headers=auth_headers).json()["settled"]
    import uuid
    tx.user_id = uuid.uuid4()
    db_session.commit()
    assert client.get(path, headers=auth_headers).status_code == 404
