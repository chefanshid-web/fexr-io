import pytest
from services.gcc_eligibility import evaluate


@pytest.mark.parametrize("code,nat", list(zip("ae sa qa kw bh om".split(), "Emirati Saudi Qatari Kuwaiti Bahraini Omani".split())))
def test_country_specific(code, nat):
    jd = f"{nat} nationals only"
    assert evaluate(code, jd, nat)[0] == "likely_eligible"
    assert evaluate(code, jd, "Indian")[0] == "restricted"
    assert evaluate(code, jd)[0] == "uncertain"
    assert evaluate(code, "No sponsorship", "Indian", "visit")[0] == "restricted"
    assert evaluate(code, "3 years experience", nat, years=2)[0] == "restricted"
    assert evaluate(code, "Driving licence required", nat)[0] == "uncertain"
