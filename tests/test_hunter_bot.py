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


def test_search_direct_careers_hidden_gem_and_source_type():
    """source_type='direct_careers' discovers ATS portal listings tagged 'Direct Company Portal • No Aggregator Noise'."""
    clear_jsearch_cache()
    ddg_ats_html = """
    <div class="result">
      <a class="result__a" href="https://boards.greenhouse.io/careem/jobs/409199911">Senior Backend Engineer - Careem</a>
      <a class="result__snippet">Remote friendly platform role building APIs in Dubai, UAE.</a>
    </div>
    <div class="result">
      <a class="result__a" href="https://jobs.lever.co/tabby/8f92a1c4-0000-4444-aaaa-111122223333">Product Designer - Tabby</a>
      <a class="result__snippet">Hybrid design system role in Dubai, UAE.</a>
    </div>
    """
    mock_ddg = MagicMock()
    mock_ddg.status_code = 200
    mock_ddg.text = ddg_ats_html

    from bots.hunter_bot import search_jobs_for_user

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_ddg)):
        jobs = search_jobs_for_user(
            target_job_title="Engineer",
            country="ae",
            source_type="direct_careers",
            mask_links=False,
        )

    assert len(jobs) == 2
    assert jobs[0]["company_name"] == "Careem"
    assert jobs[0]["external_job_id"] == "GH-409199911"
    assert jobs[0]["source_board"] == "Greenhouse"
    assert jobs[0]["source_badge"] == "Direct Company Portal \u2022 No Aggregator Noise"
    assert jobs[0]["work_mode"] == "remote"
    assert jobs[0]["apply_url"] == "https://boards.greenhouse.io/careem/jobs/409199911"

    assert jobs[1]["company_name"] == "Tabby"
    assert jobs[1]["external_job_id"] == "LV-8F92A1C4"
    assert jobs[1]["source_board"] == "Lever"
    assert jobs[1]["work_mode"] == "hybrid"


def test_search_hiring_posts_warm_leads():
    """source_type='hiring_posts' extracts manager/recruiter LinkedIn posts tagged 'Warm Manager Post'."""
    clear_jsearch_cache()
    ddg_posts_html = """
    <div class="result">
      <a class="result__a" href="https://www.linkedin.com/posts/tariq-mansoor_hiring-backend-dubai-activity-7288112233445566">Tariq Al-Mansoor on LinkedIn: We are hiring a Remote Backend Engineer in Dubai</a>
      <a class="result__snippet">DM me or email directly if you build Python APIs and want remote flexibility in UAE.</a>
    </div>
    """
    mock_ddg = MagicMock()
    mock_ddg.status_code = 200
    mock_ddg.text = ddg_posts_html

    from bots.hunter_bot import search_jobs_for_user

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_ddg)):
        posts = search_jobs_for_user(
            target_job_title="Backend Engineer",
            country="ae",
            source_type="hiring_posts",
            mask_links=True,
        )

    assert len(posts) == 1
    assert posts[0]["company_name"] == "Tariq Al-Mansoor"
    assert posts[0]["external_job_id"] == "LP-7288112233445566"
    assert posts[0]["source_board"] == "LinkedIn Post"
    assert posts[0]["source_badge"] == "Warm Manager Post"
    assert posts[0]["work_mode"] == "remote"
    assert posts[0]["apply_url"].startswith("https://www.linkedin.com/posts/")


def test_work_mode_remote_filtering_and_api_params(client, auth_headers):
    """search_jobs_for_user and GET /api/v1/applications/search filter cleanly by work_mode='remote' and source_type."""
    from bots.hunter_bot import search_jobs_for_user

    mixed_jobs = [
        {
            "job_title": "Cloud Engineer (Remote)",
            "company_name": "Careem",
            "job_url": "https://www.linkedin.com/jobs/view/4092001001",
            "apply_url": "https://www.linkedin.com/jobs/view/4092001001",
            "job_description": "100% remote GCC engineering role.",
            "publisher": "LinkedIn",
            "location": "Dubai, UAE",
        },
        {
            "job_title": "Site Reliability Engineer",
            "company_name": "Noon",
            "job_url": "https://www.linkedin.com/jobs/view/4092001002",
            "apply_url": "https://www.linkedin.com/jobs/view/4092001002",
            "job_description": "Full-time on-site office collaboration in Dubai HQ.",
            "publisher": "LinkedIn",
            "location": "Dubai, UAE",
        },
        {
            "job_title": "Platform Engineer (Hybrid)",
            "company_name": "Talabat",
            "job_url": "https://www.linkedin.com/jobs/view/4092001003",
            "apply_url": "https://www.linkedin.com/jobs/view/4092001003",
            "job_description": "Hybrid work arrangement 3 days in office.",
            "publisher": "LinkedIn",
            "location": "Dubai, UAE",
        },
    ]

    remote_only = search_jobs_for_user(
        target_job_title="Engineer",
        country="ae",
        work_mode="remote",
        mask_links=False,
        search_fn=lambda **kwargs: mixed_jobs,
    )
    assert len(remote_only) == 1
    assert remote_only[0]["company_name"] == "Careem"
    assert remote_only[0]["work_mode"] == "remote"

    remote_or_hybrid = search_jobs_for_user(
        target_job_title="Engineer",
        country="ae",
        work_mode="remote_hybrid",
        mask_links=False,
        search_fn=lambda **kwargs: mixed_jobs,
    )
    assert {j["company_name"] for j in remote_or_hybrid} == {"Careem", "Talabat"}

    with patch("api.v1.applications.search_jobs", return_value=mixed_jobs) as mock_search:
        resp = client.get(
            "/api/v1/applications/search?query=Engineer&country=ae&source_type=direct_careers&work_mode=remote",
            headers=auth_headers,
        )
    assert resp.status_code == 200
    assert mock_search.call_args.kwargs.get("source_type") == "direct_careers"
    body = resp.json()
    assert len(body) == 1
    assert body[0]["company_name"] == "Careem"
    assert body[0]["work_mode"] == "remote"


def test_search_gulf_boards_source_type_surfaces_board_and_careers_url():
    """source_type='gulf_boards' discovers GulfTalent/Foundit public listings with real board + careers URL."""
    clear_jsearch_cache()
    ddg_html = """
    <div class="result">
      <a class="result__a" href="https://www.gulftalent.com/uae/jobs/executive-chef-448811">Executive Chef at Jumeirah Group | GulfTalent</a>
      <a class="result__snippet">Lead the culinary team for a luxury Dubai hotel.</a>
    </div>
    <div class="result">
      <a class="result__a" href="https://www.foundit.ae/job/sous-chef-careem-992211">Sous Chef at Careem | Foundit</a>
      <a class="result__snippet">Kitchen operations role in Dubai, UAE.</a>
    </div>
    <div class="result">
      <a class="result__a" href="https://www.gulftalent.com/uae/jobs">Browse all UAE jobs</a>
      <a class="result__snippet">Category listing page (must be ignored).</a>
    </div>
    """
    mock_ddg = MagicMock()
    mock_ddg.status_code = 200
    mock_ddg.text = ddg_html

    from bots.hunter_bot import search_jobs_for_user

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_ddg)):
        jobs = search_jobs_for_user(
            target_job_title="Chef",
            country="ae",
            source_type="gulf_boards",
            mask_links=False,
        )

    assert len(jobs) == 2
    by_board = {j["source_board"]: j for j in jobs}
    assert set(by_board) == {"GulfTalent", "Foundit"}
    gt = by_board["GulfTalent"]
    assert gt["company_name"] == "Jumeirah Group"
    assert gt["external_job_id"] == "GT-448811"
    assert gt["apply_url"] == "https://www.gulftalent.com/uae/jobs/executive-chef-448811"
    assert gt.get("company_careers_url", "").startswith("https://www.jumeirah")
