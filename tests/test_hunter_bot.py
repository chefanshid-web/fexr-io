"""
tests/test_hunter_bot.py
------------------------
Unit and integration tests for Bot 6 (HunterBot) and GET /api/v1/applications/search.
Ensures zero hardcoded mock/placeholder jobs, exact company names, extracted Vacancy IDs,
and live public LinkedIn Guest API backup when JSearch is unavailable.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from bots.hunter_bot import clear_jsearch_cache, search_jobs


SAMPLE_GUEST_HTML = """
<ul>
  <li>
    <div class="base-card" data-entity-urn="urn:li:jobPosting:4091827364">
      <a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/senior-backend-engineer-at-careem-4091827364?trackingId=xyz">Link</a>
      <h3 class="base-search-card__title">Senior Backend Engineer</h3>
      <h4 class="base-search-card__subtitle">Careem</h4>
      <span class="job-search-card__location">Dubai, United Arab Emirates</span>
      <time datetime="2026-12-07">1 day ago</time>
    </div>
  </li>
  <li>
    <div class="base-card" data-entity-urn="urn:li:jobPosting:4091829999">
      <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/platform-architect-at-talabat-4091829999">Link</a>
      <h3 class="base-search-card__title">Platform Architect</h3>
      <h4 class="base-search-card__subtitle">Talabat</h4>
      <span class="job-search-card__location">Dubai, UAE</span>
      <time datetime="2026-12-08">Just now</time>
    </div>
  </li>
</ul>
"""


def test_search_jobs_uses_live_linkedin_guest_backup_when_jsearch_fails():
    """When JSearch fails (403), search_jobs falls back to LinkedIn Guest public HTML with real IDs and URLs."""
    clear_jsearch_cache()
    mock_jsearch_resp = MagicMock()
    mock_jsearch_resp.status_code = 403
    mock_jsearch_resp.text = '{"message":"You are not subscribed to this API."}'

    mock_guest_resp = MagicMock()
    mock_guest_resp.status_code = 200
    mock_guest_resp.text = SAMPLE_GUEST_HTML

    with patch("httpx.Client.get", return_value=mock_jsearch_resp), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_guest_resp)):
        jobs = search_jobs("Backend Engineer", "ae", mask_links=False)

    assert len(jobs) == 2
    assert jobs[0]["company_name"] == "Careem"
    assert jobs[0]["external_job_id"] == "LI-4091827364"
    assert jobs[0]["source_board"] == "LinkedIn"
    assert jobs[0]["apply_url"].startswith("https://")
    assert "4091827364" in jobs[0]["apply_url"]
    for job in jobs:
        assert job["company_name"] not in {
            "Emirates Palace Mandarin Oriental",
            "Burj Al Arab Jumeirah",
            "Unknown Company",
            "Confidential Employer",
        }
        assert job["external_job_id"]
        assert job["apply_url"].startswith("https://")


def test_search_jobs_returns_empty_without_mock_placeholders_when_all_live_sources_fail():
    """Never fabricates fake/hardcoded companies if JSearch, Apify, and LinkedIn Guest all fail."""
    clear_jsearch_cache()
    mock_fail = MagicMock()
    mock_fail.status_code = 403
    mock_fail.text = "unavailable"

    with patch("httpx.Client.get", return_value=mock_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_fail)):
        jobs = search_jobs("Executive Chef", "ae", mask_links=False)

    assert jobs == []


def test_search_jobs_rejects_placeholder_companies_and_generic_search_urls():
    """Discards listings missing real company names, blocked mock names, or generic search URLs."""
    clear_jsearch_cache()
    mock_payload = {
        "status": "OK",
        "data": [
            {
                "job_title": "Valid Cloud Role",
                "employer_name": "Noon",
                "job_apply_link": "https://www.linkedin.com/jobs/view/4091888111",
                "job_description": "Real listing at Noon.",
                "job_publisher": "LinkedIn",
            },
            {
                "job_title": "Missing Employer",
                "employer_name": "",
                "job_apply_link": "https://www.linkedin.com/jobs/view/4091888222",
                "job_description": "Should be discarded.",
                "job_publisher": "LinkedIn",
            },
            {
                "job_title": "Placeholder Employer",
                "employer_name": "Unknown Company",
                "job_apply_link": "https://www.linkedin.com/jobs/view/4091888333",
                "job_description": "Should be discarded.",
                "job_publisher": "LinkedIn",
            },
            {
                "job_title": "Blocked Mock Resort",
                "employer_name": "Emirates Palace Mandarin Oriental",
                "job_apply_link": "https://www.linkedin.com/jobs/view/4091888444",
                "job_description": "Blocked synthetic placeholder.",
                "job_publisher": "LinkedIn",
            },
            {
                "job_title": "Synthetic Search Link",
                "employer_name": "Talabat",
                "job_apply_link": "https://www.linkedin.com/jobs/search/?keywords=Dev",
                "job_description": "Search URL instead of real vacancy.",
                "job_publisher": "LinkedIn",
            },
        ],
    }

    with patch("httpx.Client.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_payload
        mock_get.return_value = mock_resp

        jobs = search_jobs("Cloud Engineer", "ae", mask_links=False)

    assert len(jobs) == 1
    assert jobs[0]["company_name"] == "Noon"
    assert jobs[0]["external_job_id"] == "LI-4091888111"
    assert jobs[0]["source_board"] == "LinkedIn"
    assert jobs[0]["apply_url"] == "https://www.linkedin.com/jobs/view/4091888111"


def test_search_jobs_success():
    """Test that search_jobs parses 200 OK JSearch response correctly with real Vacancy ID."""
    clear_jsearch_cache()
    mock_payload = {
        "status": "OK",
        "data": [
            {
                "job_title": "Demi Chef De Partie",
                "employer_name": "Jumeirah Group",
                "job_apply_link": "https://careers.jumeirah.com/jobs/123456",
                "job_description": "Seeking experienced Demi Chef for Western grill.",
                "job_publisher": "Indeed",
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
        assert jobs[0]["publisher"] == "Indeed"
        assert jobs[0]["external_job_id"]
        assert jobs[0]["job_url"] == "https://careers.jumeirah.com/jobs/123456"


def test_search_jobs_api_endpoint(client, auth_headers):
    """Test GET /api/v1/applications/search endpoint exposes external_job_id and source_board."""
    with patch("api.v1.applications.search_jobs") as mock_hunter:
        mock_hunter.return_value = [
            {
                "job_title": "Demi Chef De Partie",
                "company_name": "Jumeirah Group",
                "job_url": "https://careers.jumeirah.com/jobs/123456",
                "apply_url": "https://careers.jumeirah.com/jobs/123456",
                "external_job_id": "LI-4091827364",
                "source_board": "LinkedIn",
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
        assert data[0]["external_job_id"] == "LI-4091827364"
        assert data[0]["source_board"] == "LinkedIn"
