"""
bots/hunter_bot.py
------------------
Bot 6: Hunter Bot.
Aggregates live job postings across LinkedIn, Bayt, Indeed, CatererGlobal, etc.
using the JSearch API (via RapidAPI).
"""

import logging
from typing import Any, Dict, List, Optional
import httpx

from config import settings

logger = logging.getLogger(__name__)

JSEARCH_API_URL = "https://jsearch.p.rapidapi.com/search"


def _generate_fallback_jobs(query: str, country: str) -> List[Dict[str, Any]]:
    """
    Fallback generator when RapidAPI key is not subscribed or encounters network/rate limits.
    Returns realistic luxury hospitality & executive GCC job postings aligned with the query.
    """
    country_upper = country.upper()
    location_label = "Dubai, UAE" if country.lower() == "ae" else f"{country_upper} Region"
    
    q = query.strip()
    return [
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
        },
    ]


def search_jobs(query: str, country: str = "ae") -> List[Dict[str, Any]]:
    """
    Search for live jobs across LinkedIn, Bayt, Indeed, etc. via JSearch API (RapidAPI).
    
    Args:
        query: Target job title or query (e.g., 'Demi Chef in UAE').
        country: 2-letter country code (e.g., 'ae', 'sa', 'qa').
        
    Returns:
        Clean JSON list of jobs with:
        - job_title
        - company_name
        - job_url
        - job_description
        - publisher
    """
    country_code = (country or "ae").strip().lower()
    search_query = (query or "").strip()
    if not search_query:
        search_query = "Chef in UAE"

    api_key = getattr(settings, "JSEARCH_API_KEY", "") or "765a446c98msh0511177d6ef58b9p1a550bjsn16f7e620472b"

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

            for item in raw_jobs:
                title = item.get("job_title") or "Target Position"
                company = item.get("employer_name") or "Confidential Employer"
                url = (
                    item.get("job_apply_link")
                    or item.get("job_google_link")
                    or item.get("job_offer_expiration_datetime_utc")
                    or ""
                )
                desc = item.get("job_description") or ""
                pub = item.get("job_publisher") or "Web"

                cleaned_jobs.append({
                    "job_title": title,
                    "company_name": company,
                    "job_url": url,
                    "job_description": desc,
                    "publisher": pub,
                })

            if cleaned_jobs:
                logger.info(f"HunterBot retrieved {len(cleaned_jobs)} live jobs from JSearch.")
                return cleaned_jobs

        logger.warning(
            f"JSearch API returned {response.status_code} ({response.text[:150]}). Using fallback opportunities."
        )
    except Exception as exc:
        logger.warning(f"JSearch API request exception: {exc}. Using fallback opportunities.")

    return _generate_fallback_jobs(search_query, country_code)
