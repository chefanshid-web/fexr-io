import pytest
from fastapi import HTTPException
from api.v1.applications import _validate_pack
from services.credit_service import pack_reservation, deduct_vacancy_credits
from models import CreditLedger


@pytest.mark.parametrize("free", [True, False])
def test_partial_generation_rolls_back_nested_commits(db_session, test_user, free):
    test_user.vacancy_credits = 10
    test_user.free_unlocks_used = int(not free)
    db_session.commit()
    with pytest.raises(HTTPException):
        with pack_reservation(db_session, test_user.id) as (work, owner):
            if free:
                owner.free_unlocks_used = 1
            else:
                assert deduct_vacancy_credits(work, owner, 10)
            work.commit()
            _validate_pack([])
    db_session.refresh(test_user)
    assert test_user.vacancy_credits == 10
    assert test_user.free_unlocks_used == int(not free)
    assert not db_session.query(CreditLedger).count()
