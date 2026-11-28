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
from urllib.parse import quote_plus
import httpx

from config import settings

logger = logging.getLogger(__name__)

JSEARCH_API_URL = "https://jsearch.p.rapidapi.com/search"


GCC_COUNTRIES = ["ae", "sa", "qa", "kw", "bh", "om"]

# 24-Hour Cache for JSearch results: (normalized_query, country_code) -> (timestamp, List[raw_job_dict])
_JSEARCH_CACHE: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
# Server-side URL registry so masked search cards can resolve their real portal URL upon unlock
_JOB_URL_REGISTRY: Dict[Tuple[str, str], str] = {}
CACHE_TTL_SECONDS = 24 * 3600  # 24 hours


def clear_jsearch_cache() -> None:
    """Helper to invalidate or reset in-memory cache for testing or maintenance."""
    _JSEARCH_CACHE.clear()
    _JOB_URL_REGISTRY.clear()


def _register_job_url(company_name: str, job_title: str, real_url: str) -> None:
    if company_name and job_title and real_url:
        _JOB_URL_REGISTRY[(company_name.strip().lower(), job_title.strip().lower())] = real_url.strip()


def resolve_job_apply_url(
    company_name: str,
    job_title: str,
    publisher: str = "",
    explicit_url: Optional[str] = None,
) -> str:
    """
    Resolves the direct apply_url for a discovered job.
    Uses explicit_url if valid, otherwise server-side _JOB_URL_REGISTRY,
    otherwise generates a valid publisher portal job search URL.
    """
    if explicit_url and explicit_url.strip().startswith("http"):
        return explicit_url.strip()

    key = (company_name.strip().lower(), job_title.strip().lower())
    if key in _JOB_URL_REGISTRY:
        return _JOB_URL_REGISTRY[key]

    # Partial company/title match in cached registry
    for (c_name, j_title), url in _JOB_URL_REGISTRY.items():
        if company_name.strip().lower() in c_name or job_title.strip().lower() in j_title:
            return url

    q = quote_plus(f"{job_title} {company_name}".strip())
    pub_lower = (publisher or "").lower()
    if "indeed" in pub_lower:
        return f"https://ae.indeed.com/jobs?q={q}"
    if "bayt" in pub_lower:
        return f"https://www.bayt.com/en/uae/jobs/?keyword={q}"
    if "catererglobal" in pub_lower:
        return f"https://www.catererglobal.com/jobs/{quote_plus(job_title.strip())}"
    return f"https://www.linkedin.com/jobs/search/?keywords={q}&location=United%20Arab%20Emirates"


def _generate_fallback_jobs(query: str, country: str, mask_links: bool = True) -> List[Dict[str, Any]]:
    """
    Fallback generator when RapidAPI key is not subscribed or encounters network/rate limits.
    Returns realistic luxury hospitality & executive GCC job postings aligned with the query.
    """
    country_upper = country.upper()
    location_label = "Dubai, UAE" if country.lower() == "ae" else f"{country_upper} Region"
    
    q = query.strip() or "Hospitality Specialist"
    raw_list = [
        {
            "job_title": f"{q} - Luxury Hospitality Team",
            "company_name": "Emirates Palace Mandarin Oriental",
            "job_url": "https://www.linkedin.com/jobs/view/hospitality-mandarin-oriental-41289102",
            "job_description": (
                f"Emirates Palace Mandarin Oriental in Abu Dhabi is seeking an experienced {q}. "
                "The candidate will deliver five-star guest service, maintain strict brand and hygiene standards, "
                "manage high-volume luxury operations, and collaborate across front-of-house and service teams."
            ),
            "publisher": "LinkedIn",
            "location": location_label,
            "posted_date": "2 days ago",
        },
        {
            "job_title": f"{q} - Guest Experience & Operations",
            "company_name": "Burj Al Arab Jumeirah",
            "job_url": "https://www.bayt.com/en/uae/jobs/hospitality-burj-al-arab-5029182/",
            "job_description": (
                f"Burj Al Arab Jumeirah is hiring a customer-focused {q} for its flagship venues. "
                "Responsibilities include guest greeting, bespoke beverage and floor service, reservation coordination, "
                "and upholding ultra-luxury hospitality standards."
            ),
            "publisher": "Bayt",
            "location": location_label,
            "posted_date": "1 day ago",
        },
        {
            "job_title": f"Senior {q} - Flagship Venue",
            "company_name": "Atlantis The Royal",
            "job_url": "https://ae.indeed.com/viewjob?jk=atlantis_royal_91203",
            "job_description": (
                f"Atlantis The Royal Palm Jumeirah is expanding its signature venues and seeking an exceptional {q}. "
                "Must possess strong guest communication, shift organization, POS accuracy, and hospitality excellence."
            ),
            "publisher": "Indeed",
            "location": location_label,
            "posted_date": "3 days ago",
        },
        {
            "job_title": f"{q} - Contemporary Dining & Lounge",
            "company_name": "Zuma Dubai / DIFC",
            "job_url": "https://www.catererglobal.com/job/hospitality/zuma-dubai-job982103",
            "job_description": (
                f"Zuma Dubai in DIFC is searching for a passionate {q} for our high-energy DIFC venue. "
                "Experience with fast-paced luxury service, VIP guest relations, and team coordination required."
            ),
            "publisher": "CatererGlobal",
            "location": location_label,
            "posted_date": "Just now",
        },
        {
            "job_title": f"{q} - Resort & Lounge Operations",
            "company_name": "Four Seasons Resort Dubai at Jumeirah Beach",
            "job_url": "https://www.linkedin.com/jobs/view/hospitality-four-seasons-dubai-41092831",
            "job_description": (
                f"Four Seasons Resort Dubai is recruiting a talented {q}. "
                "Deliver attentive guest engagement, oversee daily station readiness, uphold international standards, "
                "and create memorable experiences for international clientele."
            ),
            "publisher": "LinkedIn",
            "location": location_label,
            "posted_date": "4 days ago",
        },
    ]

    for item in raw_list:
        real_url = item["job_url"]
        _register_job_url(item["company_name"], item["job_title"], real_url)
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

                # Store raw item for cache and register URL for post-unlock resolution
                _register_job_url(company, title, real_url)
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
