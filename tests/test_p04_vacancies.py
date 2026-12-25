import httpx
import pytest
from bots.hunter_bot import check_vacancy


@pytest.mark.parametrize("body,status", [
    ("Engineer <button>Apply</button>", "Open"),
    ("Engineer applications closed", "Expired"),
    ("Sign in", "Unverified"),
])
def test_source_evidence(monkeypatch, body, status):
    url = "https://jobs.lever.co/example/123"
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(200, text=body))
    result = check_vacancy(url, "Engineer")
    assert result["vacancy_status"] == status
    assert bool(result["verified_live_at"]) == (status != "Unverified")
    assert result["verified_source_url"] == (None if status == "Unverified" else url)
