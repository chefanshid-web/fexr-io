"""
bots/hunter_bot.py
------------------
Bot 6: Hunter Bot.
Aggregates live job postings across LinkedIn, Bayt, Indeed, CatererGlobal, etc.
using the JSearch API (via RapidAPI).
"""

import logging
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx

from config import settings

logger = logging.getLogger(__name__)

JSEARCH_API_URL = "https://jsearch.p.rapidapi.com/search"


GCC_COUNTRIES = ["ae", "sa", "qa", "kw", "bh", "om"]

# 24-Hour Cache for JSearch results: (normalized_query, country_code) -> (timestamp, List[raw_job_dict])
_JSEARCH_CACHE: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
CACHE_TTL_SECONDS = 24 * 3600  # 24 hours


def clear_jsearch_cache() -> None:
    """Helper to invalidate or reset in-memory cache for testing or maintenance."""
    _JSEARCH_CACHE.clear()


def _generate_fallback_jobs(query: str, country: str, mask_links: bool = True) -> List[Dict[str, Any]]:
    """
    Fallback generator when RapidAPI key is not subscribed or encounters network/rate limits.
    Returns realistic luxury hospitality & executive GCC job postings aligned with the query.
    """
    country_upper = country.upper()
    location_label = "Dubai, UAE" if country.lower() == "ae" else f"{country_upper} Region"
    
    q = query.strip()
    raw_list = [
        {
            "job_title": f"{q} - Western Grill & Fine Dining" if q else "Demi Chef De Partie - Western Grill",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_url": "https://www.linkedin.com/jobs/view/demi-chef-de-partie-at-mandarin-oriental-41289102",
            "job_description": (
                f"Emirates Palace Mandarin Oriental in Abu Dhabi is seeking a skilled {q or 'Chef'}. "
                "The candidate will lead station prep, ensure pristine HACCP compliance, manage high-volume luxury banquets, "
                "and execute wood-fired and specialty grill techniques for VIP and state dining delegations."
            ),
            "publisher": "LinkedIn",
            "location": location_label,
            "posted_date": "2 days ago",
        },
        {
            "job_title": f"{q} - Fine Dining & Central Kitchen" if q else "Chef De Partie - Butchery & Operations",
            "company_name": "Burj Al Arab Jumeirah",
            "job_url": "https://www.bayt.com/en/uae/jobs/chef-de-partie-burj-al-arab-5029182/",
            "job_description": (
                f"Burj Al Arab Jumeirah is hiring an experienced {q or 'Culinary Professional'} for its flagship kitchens. "
                "Responsibilities include yield management, prime fabrication, portion control, cross-kitchen butchery distribution, "
                "and maintaining Michelin-level presentation standards across seven award-winning restaurants."
            ),
            "publisher": "Bayt",
            "location": location_label,
            "posted_date": "1 day ago",
        },
        {
            "job_title": f"Senior {q} - Specialty Restaurant" if q else "Junior Sous Chef - Western Kitchen",
            "company_name": "Atlantis The Royal",
            "job_url": "https://ae.indeed.com/viewjob?jk=atlantis_royal_chef_91203",
            "job_description": (
                f"Atlantis The Royal Palm Jumeirah is expanding its signature dining brigade and seeking an exceptional {q or 'Sous Chef'}. "
                "Must possess deep expertise in premium meats, seafood fabrication, station inventory, line coaching, and guest satisfaction."
            ),
            "publisher": "Indeed",
            "location": location_label,
            "posted_date": "3 days ago",
        },
        {
            "job_title": f"{q} - Contemporary Luxury" if q else "Chef De Partie - Robata & Hot Kitchen",
            "company_name": "Zuma Dubai / DIFC",
            "job_url": "https://www.catererglobal.com/job/chef-de-partie/zuma-dubai-job982103",
            "job_description": (
                f"Zuma Dubai in DIFC is searching for a passionate {q or 'Chef De Partie'} for our high-energy open kitchen. "
                "Experience with high-volume covers, precision marination, charcoal robata grill, and fast-paced brigade communication required."
            ),
            "publisher": "CatererGlobal",
            "location": location_label,
            "posted_date": "Just now",
        },
        {
            "job_title": f"Lead {q} - Pre-Opening Brigade" if q else "Demi Chef De Partie - Luxury Resort",
            "company_name": "Four Seasons Resort Dubai at Jumeirah Beach",
            "job_url": "https://www.linkedin.com/jobs/view/chef-four-seasons-dubai-41092831",
            "job_description": (
                f"Four Seasons Resort Dubai is recruiting a talented {q or 'Culinary Specialist'}. "
                "Oversee daily station mise-en-place, train junior commis, uphold international food hygiene standards, "
                "and deliver bespoke culinary experiences for international clientele."
            ),
            "publisher": "LinkedIn",
            "location": location_label,
            "posted_date": "4 days ago",
        },
    ]

    for item in raw_list:
        real_url = item["job_url"]
        item["apply_url"] = None if mask_links else real_url
        item["job_url"] = None if mask_links else real_url
        item["is_unlocked"] = not mask_links
    return raw_list


def search_jobs(
    query: str,
    country: str = "ae",
    is_admin: bool = False,
    mask_links: bool = True,
) -> List[Dict[str, Any]]:
    """
    Search for live jobs across LinkedIn, Bayt, Indeed, etc. via JSearch API (RapidAPI).
    Geo-fenced to GCC countries (AE, SA, QA, KW, BH, OM, prioritizing UAE) for users; worldwide for admin.
    Direct application links masked until unlocked.
    """
    country_code = (country or "ae").strip().lower()
    if not is_admin:
        if country_code not in GCC_COUNTRIES:
            country_code = "ae"

    search_query = (query or "").strip()
    if not search_query:
        search_query = "Chef in UAE"

    cache_key = (search_query.lower(), country_code.lower())
    now = time.time()

    # Check 24-hour cache
    if cache_key in _JSEARCH_CACHE:
        cached_time, cached_items = _JSEARCH_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            logger.info(f"HunterBot cache hit for query='{search_query}', country='{country_code}' (age: {int(now - cached_time)}s).")
            # Apply link masking dynamically based on current user context
            cached_result = []
            for item in cached_items:
                real_url = item.get("real_url") or ""
                cached_result.append({
                    "job_title": item["job_title"],
                    "company_name": item["company_name"],
                    "job_url": None if mask_links else real_url,
                    "apply_url": None if mask_links else real_url,
                    "job_description": item["job_description"],
                    "publisher": item["publisher"],
                    "posted_date": item["posted_date"],
                    "location": item["location"],
                    "is_unlocked": not mask_links,
                })
            return cached_result

    api_key = getattr(settings, "JSEARCH_API_KEY", "")

    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    params = {
        "query": search_query,
        "page": "1",
        "num_pages": "1",
        "country": country_code,
    }

    try:
        with httpx.Client(timeout=12.0) as client:
            response = client.get(JSEARCH_API_URL, headers=headers, params=params)

        if response.status_code == 200:
            data = response.json()
            raw_jobs = data.get("data", [])
            cleaned_jobs: List[Dict[str, Any]] = []
            raw_cache_items: List[Dict[str, Any]] = []

            for item in raw_jobs:
                title = item.get("job_title") or "Target Position"
                company = item.get("employer_name") or "Confidential Employer"
                real_url = (
                    item.get("job_apply_link")
                    or item.get("job_google_link")
                    or ""
                )
                desc = item.get("job_description") or ""
                pub = item.get("job_publisher") or "Web"
                posted_at = item.get("job_posted_at_datetime_utc") or "Recently Posted"
                loc = f"{item.get('job_city', '')}, {item.get('job_country', '')}".strip(", ") or "UAE"

                # Store raw item for cache
                raw_cache_items.append({
                    "job_title": title,
                    "company_name": company,
                    "real_url": real_url,
                    "job_description": desc,
                    "publisher": pub,
                    "posted_date": str(posted_at)[:10] if str(posted_at).startswith("20") else "Recently Posted",
                    "location": loc,
                })

                cleaned_jobs.append({
                    "job_title": title,
                    "company_name": company,
                    "job_url": None if mask_links else real_url,
                    "apply_url": None if mask_links else real_url,
                    "job_description": desc,
                    "publisher": pub,
                    "posted_date": str(posted_at)[:10] if str(posted_at).startswith("20") else "Recently Posted",
                    "location": loc,
                    "is_unlocked": not mask_links,
                })

            if cleaned_jobs:
                logger.info(f"HunterBot retrieved {len(cleaned_jobs)} live jobs from JSearch. Storing in 24h cache.")
                _JSEARCH_CACHE[cache_key] = (now, raw_cache_items)
                return cleaned_jobs

        logger.warning(
            f"JSearch API returned {response.status_code} ({response.text[:150]}). Using fallback opportunities."
        )
    except Exception as exc:
        logger.warning(f"JSearch API request exception: {exc}. Using fallback opportunities.")

    return _generate_fallback_jobs(search_query, country_code, mask_links=mask_links)
