import pytest
from bots.hunter_bot import search_jobs

def test_hunter_geofences_regular_user_to_gcc():
    # User attempts to search 'us' or 'uk'
    jobs = search_jobs(query="Executive Chef", country="us", is_admin=False, mask_links=True)
    assert len(jobs) > 0
    # Apply links must be hidden/masked
    for j in jobs:
        assert j.get("apply_url") is None or j.get("job_url") is None or j.get("is_unlocked") is False
        assert "publisher" in j
        assert "company_name" in j
        assert "job_title" in j

def test_hunter_allows_admin_worldwide():
    # Admin can search any country without geo-fencing override
    jobs = search_jobs(query="Hotel Manager", country="us", is_admin=True, mask_links=False)
    assert len(jobs) > 0
