from unittest.mock import MagicMock, patch
import pytest
from bots.hunter_bot import clear_jsearch_cache, search_jobs


def _mock_jsearch_ok():
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "status": "OK",
        "data": [
            {
                "job_title": "Executive Head Chef",
                "employer_name": "Jumeirah Group",
                "job_apply_link": "https://www.linkedin.com/jobs/view/4091112233",
                "job_description": "Lead culinary brigade in Dubai, UAE.",
                "job_publisher": "LinkedIn",
                "job_city": "Dubai",
                "job_country": "AE",
            }
        ],
    }
    return resp


def test_hunter_geofences_regular_user_to_gcc():
    # User attempts to search 'us' or 'uk'
    clear_jsearch_cache()
    with patch("httpx.Client.get", return_value=_mock_jsearch_ok()) as mock_get:
        jobs = search_jobs(query="Executive Chef", country="us", is_admin=False, mask_links=True)
        assert mock_get.call_args.kwargs["params"]["country"] == "ae"
    assert len(jobs) > 0
    # Apply links must be hidden/masked
    for j in jobs:
        assert j.get("apply_url") is None or j.get("job_url") is None or j.get("is_unlocked") is False
        assert "publisher" in j
        assert "company_name" in j
        assert "job_title" in j
        assert j.get("external_job_id") == "LI-4091112233"


def test_hunter_allows_admin_worldwide():
    # Admin can search any country without geo-fencing override
    clear_jsearch_cache()
    with patch("httpx.Client.get", return_value=_mock_jsearch_ok()) as mock_get:
        jobs = search_jobs(query="Hotel Manager", country="us", is_admin=True, mask_links=False)
        assert mock_get.call_args.kwargs["params"]["country"] == "us"
    assert len(jobs) > 0
    assert jobs[0]["apply_url"] == "https://www.linkedin.com/jobs/view/4091112233"
