import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import main
from api.v1 import applications as routes
from enums import ApplicationStatus, PaymentProvider
from models import CreditLedger, JobApplication, JobPosting, User
from services.payment_service import PaymentGateway


def test_readiness_recovery(client, monkeypatch):
    with monkeypatch.context() as patch:
        def offline():
            raise RuntimeError("private database error")
        patch.setattr(main, "_probe_database", offline)
        response = client.get("/ready")
        assert response.status_code == 503 and "private" not in response.text
        assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


@pytest.mark.parametrize("provider", [PaymentProvider.PADDLE, PaymentProvider.DODO])
def test_pass_requires_one_time_gateway(provider):
    assert not PaymentGateway.live_checkout_ready(provider, "tier_unlimited")
    with pytest.raises(HTTPException) as error:
        PaymentGateway(None).create_checkout_session(
            User(), provider, None, 99, purchase_tier="tier_unlimited")
    assert error.value.status_code == 400


@pytest.mark.skipif(not os.getenv("AUDIT_POSTGRES_URL"), reason="requires disposable migrated PostgreSQL")
@pytest.mark.parametrize("case", ["paid", "free", "rollback"])
def test_postgres_unlock(case, monkeypatch):
    engine = create_engine(os.environ["AUDIT_POSTGRES_URL"])
    monkeypatch.setattr(routes.HeadBot, "process_application_ready", lambda *args: None)
    with Session(engine) as db:
        user = User(email=f"{uuid4()}@example.invalid", vacancy_credits=30,
                    credits=30, free_unlocks_used=int(case != "free"))
        db.add(user)
        db.flush()
        job = JobPosting(user_id=user.id, job_title="Chef", company_name="Hotel",
                         description_text="Hotel kitchen", source_url="https://example.org/jobs/1")
        db.add(job)
        db.flush()
        app = JobApplication(user_id=user.id, job_posting_id=job.id, status=ApplicationStatus.MATCHED)
        db.add(app)
        db.flush()
        uid, aid = user.id, app.id
        db.commit()

    barrier = Barrier(2, timeout=15)

    def unlock(_):
        with Session(engine) as db:
            user = db.get(User, uid)
            stale = db.get(JobApplication, aid)
            assert not stale.is_unlocked
            if case != "rollback":
                barrier.wait()
            return routes.unlock_application_bundle(
                aid, routes.ApplicationUnlockRequest(add_manager=False), user, db).is_unlocked

    if case == "rollback":
        original = routes.credit_service.deduct_vacancy_credits

        def fail(**kwargs):
            assert original(**kwargs)
            kwargs["db"].flush()
            raise RuntimeError("after debit")

        monkeypatch.setattr(routes.credit_service, "deduct_vacancy_credits", fail)
        with pytest.raises(RuntimeError, match="after debit"):
            unlock(0)
    else:
        with ThreadPoolExecutor(2) as pool:
            assert list(pool.map(unlock, range(2))) == [True, True]
    with Session(engine) as db:
        assert db.get(User, uid).vacancy_credits == (20 if case == "paid" else 30)
        assert db.get(User, uid).free_unlocks_used == 1
        assert db.get(JobApplication, aid).is_unlocked == (case != "rollback")
        assert db.query(CreditLedger).filter_by(user_id=uid).count() == int(case == "paid")
    engine.dispose()
