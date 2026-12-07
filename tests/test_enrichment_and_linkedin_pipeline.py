"""
tests/test_enrichment_and_linkedin_pipeline.py
----------------------------------------------
End-to-end tests for the unified API enrichment architecture:
  - LinkedIn ID parsing & ?lipi= query stripping (e.g. truthfilter-byanshid-2b3966454)
  - Apify LinkedIn Profile/Jobs + Bright Data + Apollo People Match connectors
  - Hunter.io Email Finder + Apollo backup + Permutation Guessing + Hunter Email Verifier
  - SendGrid / Mailgun / Resend / SMTP outreach dispatch with GDPR unsubscribe link
  - LinkedIn-ID public instant-match (with optional target_role) & /applications/pipeline
"""

from unittest.mock import AsyncMock, MagicMock, patch

from config import settings
from services.email_service import EmailService
from services.enrichment_pipeline import (
    _LINKEDIN_PROFILE_CACHE,
    extract_linkedin_slug,
    fetch_linkedin_profile_by_id,
    find_and_verify_work_email,
    normalize_linkedin_profile_url,
)


def test_linkedin_id_normalization_strips_tracking_params():
    raw_url = (
        "https://www.linkedin.com/in/truthfilter-byanshid-2b3966454/"
        "?lipi=urn%3Ali%3Apage%3Ad_flagship3_profile_view_base_contact_details%3BSSateRzTT%2FKPuwV%2FdGGqvA%3D%3D"
    )
    assert extract_linkedin_slug(raw_url) == "truthfilter-byanshid-2b3966454"
    assert normalize_linkedin_profile_url(raw_url) == "https://www.linkedin.com/in/truthfilter-byanshid-2b3966454"
    assert extract_linkedin_slug("truthfilter-byanshid-2b3966454") == "truthfilter-byanshid-2b3966454"


def test_linkedin_id_enrichment_with_apify_and_public_search(client):
    _LINKEDIN_PROFILE_CACHE.clear()
    apify_payload = [
        {
            "fullName": "Anshid Truthfilter",
            "headline": "AI Product Builder & Full Stack Engineer",
            "skills": ["Python", "Next.js", "API Integration", "Automation"],
            "location": "Dubai, UAE",
            "experience": [{"title": "Lead AI Systems Engineer", "companyName": "TruthFilter AI"}],
        }
    ]
    mock_apify_resp = MagicMock()
    mock_apify_resp.status_code = 200
    mock_apify_resp.json.return_value = apify_payload

    mock_jsearch_fail = MagicMock()
    mock_jsearch_fail.status_code = 403
    mock_jsearch_fail.text = "mock"
    mock_guest_ai = MagicMock()
    mock_guest_ai.status_code = 200
    mock_guest_ai.text = (
        '<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4091555111">'
        '<a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/ai-systems-engineer-4091555111">Link</a>'
        '<h3 class="base-search-card__title">Lead AI Systems Engineer</h3>'
        '<h4 class="base-search-card__subtitle">G42</h4>'
        '<span class="job-search-card__location">Abu Dhabi, UAE</span>'
        '</div></li></ul>'
    )

    with patch.object(settings, "APIFY_API_TOKEN", "apify_live_test_token_12345"), \
         patch("services.enrichment_pipeline.requests.post", return_value=mock_apify_resp), \
         patch("httpx.Client.get", return_value=mock_jsearch_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_guest_ai)):
        resp = client.post(
            "/api/v1/public/instant-match",
            json={
                "linkedin_url": "https://www.linkedin.com/in/truthfilter-byanshid-2b3966454/?lipi=abc123",
                "country": "ae",
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["linkedin_url"] == "https://www.linkedin.com/in/truthfilter-byanshid-2b3966454"
    assert data["candidate_name"] == "Anshid Truthfilter"
    assert "Lead AI Systems Engineer" in data["inferred_role"]
    assert "apify" in data["enrichment_sources"]
    assert data["total_matches"] >= 1


def test_email_discovery_cascade_hunter_apollo_permutation_and_verifier():
    # Case 1: Hunter Email Finder misses -> Apollo absent -> Permutation + Hunter Verifier verifies f.lastname@shipa.ae
    mock_finder_miss = MagicMock()
    mock_finder_miss.status_code = 200
    mock_finder_miss.json.return_value = {"data": {}}

    def fake_get(url, params=None, timeout=6):
        if "email-finder" in url:
            return mock_finder_miss
        if "email-verifier" in url:
            resp = MagicMock()
            resp.status_code = 200
            if params.get("email") == "b.benmena@shipa.ae":
                resp.json.return_value = {"data": {"status": "valid", "result": "deliverable"}}
            else:
                resp.json.return_value = {"data": {"status": "invalid", "result": "undeliverable"}}
            return resp
        raise AssertionError(f"Unexpected URL: {url}")

    with patch.object(settings, "HUNTER_API_KEY", "hunter_live_test_key_12345"), \
         patch("services.enrichment_pipeline.requests.get", side_effect=fake_get):
        res = find_and_verify_work_email(
            first_name="Bullet",
            last_name="Benmena",
            company="Shipa",
            domain="shipa.ae",
        )

    assert res["email"] == "b.benmena@shipa.ae"
    assert res["verified"] is True
    assert res["provider"] == "hunter_verifier_permutation"


def test_authenticated_linkedin_pipeline_and_search_endpoint(client, auth_headers):
    _LINKEDIN_PROFILE_CACHE.clear()
    mock_jsearch_fail = MagicMock()
    mock_jsearch_fail.status_code = 403
    mock_jsearch_fail.text = "mock"

    mock_jsearch_fail = MagicMock()
    mock_jsearch_fail.status_code = 403
    mock_jsearch_fail.text = "mock"
    mock_guest_shipa = MagicMock()
    mock_guest_shipa.status_code = 200
    mock_guest_shipa.text = (
        '<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4091555222">'
        '<a class="base-card__full-link" href="https://ae.linkedin.com/jobs/view/ai-lead-4091555222">Link</a>'
        '<h3 class="base-search-card__title">AI &amp; Supply Chain Lead</h3>'
        '<h4 class="base-search-card__subtitle">Shipa</h4>'
        '<span class="job-search-card__location">Dubai, UAE</span>'
        '</div></li></ul>'
    )

    with patch("httpx.Client.get", return_value=mock_jsearch_fail), \
         patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_guest_shipa)):
        search_resp = client.get(
            "/api/v1/applications/search?linkedin_id=linkedin.com/in/truthfilter-byanshid-2b3966454&company=Shipa&country=ae",
            headers=auth_headers,
        )
        assert search_resp.status_code == 200
        jobs = search_resp.json()
        assert len(jobs) >= 1

        pipe_resp = client.post(
            "/api/v1/applications/pipeline",
            headers=auth_headers,
            json={
                "linkedin_id": "https://www.linkedin.com/in/truthfilter-byanshid-2b3966454/?lipi=test",
                "company_name": "Shipa",
                "country": "ae",
                "send_outreach": False,
            },
        )
        assert pipe_resp.status_code == 200
        pdata = pipe_resp.json()
        assert pdata["linkedin_slug"] == "truthfilter-byanshid-2b3966454"
        assert pdata["decision_gate_passed"] is True
        assert pdata["vacancies_found"] >= 1
        assert pdata["line_manager"] is not None
        assert "subject" not in (pdata["outreach_body"] or "").lower()[:10]
        assert "connector_status" in pdata


def test_outreach_dispatch_includes_gdpr_footer_via_sendgrid():
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=10, **kwargs):
        captured["url"] = url
        captured["json"] = json
        resp = MagicMock()
        resp.status_code = 202
        return resp

    with patch.object(settings, "SENDGRID_API_KEY", "sg_live_test_key_12345"), \
         patch.object(settings, "SENDGRID_FROM_EMAIL", "founder@flexir.ai"), \
         patch("requests.post", side_effect=fake_post):
        out = EmailService.send_outreach_email(
            to_email="hiring@shipa.ae",
            subject="quick note re: Supply Chain Lead at Shipa",
            body_text="Hey Team, saw Shipa is hiring. Open to a quick 15-min chat next week?",
        )

    assert out["sent"] is True
    assert out["provider"] == "sendgrid"
    assert "opt out" in captured["json"]["content"][0]["value"].lower()
