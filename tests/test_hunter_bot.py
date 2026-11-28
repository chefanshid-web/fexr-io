"""
tests/test_hunter_bot.py
------------------------
Unit and integration tests for Bot 6 (HunterBot) and GET /api/v1/applications/search.
"""

from unittest.mock import patch, MagicMock
from bots.hunter_bot import search_jobs


def test_search_jobs_fallback_when_api_fails():
    """Test that search_jobs returns fallback vacancies when JSearch is unavailable or 403."""
    with patch("httpx.Client.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.text = '{"message":"You are not subscribed to this API."}'
        mock_get.return_value = mock_resp

        jobs = search_jobs("Executive Chef", "ae")
        assert len(jobs) > 0
        assert "job_title" in jobs[0]
        assert "company_name" in jobs[0]
        assert "job_url" in jobs[0]
        assert "job_description" in jobs[0]
        assert "publisher" in jobs[0]


def test_search_jobs_success():
    """Test that search_jobs parses 200 OK JSearch response correctly."""
    mock_payload = {
        "status": "OK",
        "data": [
            {
                "job_title": "Demi Chef De Partie",
                "employer_name": "Jumeirah Group",
                "job_apply_link": "https://careers.jumeirah.com/jobs/123",
                "job_description": "Seeking experienced Demi Chef for Western grill.",
                "job_publisher": "LinkedIn",
            }
        ],
    }

    with patch("httpx.Client.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_payload
        mock_get.return_value = mock_resp

        jobs = search_jobs("Demi Chef", "ae", mask_links=False)
        assert len(jobs) == 1
        assert jobs[0]["job_title"] == "Demi Chef De Partie"
        assert jobs[0]["company_name"] == "Jumeirah Group"
        assert jobs[0]["publisher"] == "LinkedIn"
        assert jobs[0]["job_url"] == "https://careers.jumeirah.com/jobs/123"


def test_search_jobs_api_endpoint(client, auth_headers):
    """Test GET /api/v1/applications/search endpoint."""
    with patch("api.v1.applications.search_jobs") as mock_hunter:
        mock_hunter.return_value = [
            {
                "job_title": "Demi Chef De Partie",
                "company_name": "Jumeirah Group",
                "job_url": "https://careers.jumeirah.com/jobs/123",
                "job_description": "Seeking experienced Demi Chef for Western grill.",
                "publisher": "LinkedIn",
            }
        ]
        response = client.get("/api/v1/applications/search?query=Chef&country=ae", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert data[0]["job_title"] == "Demi Chef De Partie"
        assert data[0]["company_name"] == "Jumeirah Group"
        assert data[0]["publisher"] == "LinkedIn"
