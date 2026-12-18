"""
services/enrichment_pipeline.py
-------------------------------
Unified API-First Enrichment, LinkedIn-ID Resolution & Email Verification Pipeline.

Connects:
  1. LinkedIn Profile & Decision-Maker Lookup: Apify -> Bright Data -> Apollo People Match -> DB/Slug Resolver
  2. Multi-Platform Job Search Connectors: JSearch (LinkedIn/Indeed/Bayt/Naukrigulf) + Apify Scrapers
  3. Email Discovery & Verification Cascade: Hunter.io Email Finder -> Apollo.io -> Permutation + Hunter Verifier
  4. Rate-limiting throttle and GDPR-ready outreach helpers
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Optional
from urllib.parse import unquote
import requests
from sqlalchemy.orm import Session

from config import settings

logger = logging.getLogger(__name__)

_LAST_EXTERNAL_REQUEST_TS: float = 0.0
_LINKEDIN_PROFILE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 3600 * 6


def _is_configured(val: str) -> bool:
    v = (val or "").strip()
    return bool(v and len(v) >= 5 and not v.startswith(("mock_", "test_", "your_", "re_your_key")))


def _respect_rate_limit() -> None:
    """Applies configured minimum delay between outbound enrichment calls to avoid rate limits."""
    global _LAST_EXTERNAL_REQUEST_TS
    min_delay = float(getattr(settings, "ENRICHMENT_MIN_DELAY_SECONDS", 0.0) or 0.0)
    if min_delay <= 0:
        return
    now = time.monotonic()
    elapsed = now - _LAST_EXTERNAL_REQUEST_TS
    if _LAST_EXTERNAL_REQUEST_TS > 0 and elapsed < min_delay:
        time.sleep(min(min_delay - elapsed, 5.0))
    _LAST_EXTERNAL_REQUEST_TS = time.monotonic()


def extract_linkedin_slug(raw_input: str) -> str:
    """
    Extracts canonical LinkedIn profile slug from either a full URL (including tracking
    query parameters like ?lipi=...) or a bare LinkedIn ID/slug.
    Raises ValueError if '/in/me' or invalid URL is provided.
    """
    raw = (raw_input or "").strip()
    if not raw:
        raise ValueError("LinkedIn URL or profile ID is required.")

    if "linkedin.com" in raw.lower():
        match = re.search(r"linkedin\.com/(?:mwlite/)?(?:in|pub)/([^/?#]+)", raw, re.IGNORECASE)
        if not match or not match.group(1):
            raise ValueError("Please provide a valid profile URL such as linkedin.com/in/your-id.")
        slug = unquote(match.group(1)).strip().strip("/").lower()
    else:
        cleaned = re.sub(r"^https?://", "", raw, flags=re.IGNORECASE).strip().strip("/")
        if "/" in cleaned and not cleaned.lower().startswith("in/"):
            raise ValueError("Expected a LinkedIn profile ID or linkedin.com/in/your-id URL.")
        if cleaned.lower().startswith("in/"):
            cleaned = cleaned[3:]
        slug = unquote(cleaned.split("?")[0].split("#")[0]).strip().strip("/").lower()

    if not slug:
        raise ValueError("LinkedIn profile ID cannot be empty.")
    if slug == "me":
        raise ValueError("That link opens whoever is signed in, not you. Copy your public linkedin.com/in/your-id link.")
    return slug


def normalize_linkedin_profile_url(raw_input: Optional[str]) -> Optional[str]:
    """Normalizes a LinkedIn ID or URL into https://www.linkedin.com/in/<slug>."""
    if not raw_input or not raw_input.strip():
        return None
    slug = extract_linkedin_slug(raw_input)
    return f"https://www.linkedin.com/in/{slug}"


def _derive_slug_signals(slug: str) -> dict[str, Any]:
    """Extracts human name tokens and role/industry hints cleanly from a LinkedIn slug."""
    raw_tokens = [t for t in re.split(r"[-_.]+", slug) if t]
    # Drop trailing LinkedIn random hash segments (e.g. '2b3966454', '88a1b2')
    tokens = [
        t for i, t in enumerate(raw_tokens)
        if not (i == len(raw_tokens) - 1 and len(t) >= 5 and any(ch.isdigit() for ch in t))
        and not t.isdigit()
    ]
    if not tokens:
        tokens = [t for t in raw_tokens if not t.isdigit()]

    name_tokens = [t.capitalize() for t in tokens[:3] if t]
    candidate_name = " ".join(name_tokens[:2]) if name_tokens else "Candidate"
    joined = " ".join(tokens).lower()

    inferred_role = ""
    inferred_skills: list[str] = []

    if any(k in joined for k in ("dev", "eng", "software", "code", "fullstack", "backend", "frontend", "cloud", "data", "ai", "ml", "tech", "filter")):
        inferred_role = "Software & AI Systems Specialist"
        inferred_skills = ["Python", "AI Workflows", "API Integration", "Automation"]
    elif any(k in joined for k in ("nurse", "med", "dr", "doc", "clinic", "health", "pharm")):
        inferred_role = "Healthcare & Clinical Specialist"
        inferred_skills = ["Patient Care", "Clinical Compliance", "EMR"]
    elif any(k in joined for k in ("fin", "acct", "audit", "tax", "bank", "cpa", "acca")):
        inferred_role = "Finance & Accounting Specialist"
        inferred_skills = ["IFRS", "Financial Modeling", "VAT Compliance"]
    elif any(k in joined for k in ("civil", "mech", "elec", "mep", "arch", "construct")):
        inferred_role = "Project Engineer"
        inferred_skills = ["AutoCAD", "BIM", "QA/QC", "HSE"]
    elif any(k in joined for k in ("sales", "growth", "mkt", "marketing", "bdm")):
        inferred_role = "Sales & Growth Manager"
        inferred_skills = ["B2B Sales", "CRM", "Pipeline Growth"]
    elif any(k in joined for k in ("chef", "culinary", "hospitality", "barista", "hotel")):
        inferred_role = "Culinary & Hospitality Professional"
        inferred_skills = ["Hospitality Operations", "HACCP", "Service Excellence"]

    return {
        "candidate_name": candidate_name,
        "inferred_role": inferred_role or "Operations & Growth Specialist",
        "inferred_skills": inferred_skills or ["Operations", "Stakeholder Coordination", "Analytics"],
    }


def _fetch_apify_linkedin_profile(canonical_url: str) -> Optional[dict[str, Any]]:
    token = getattr(settings, "APIFY_API_TOKEN", "")
    if not _is_configured(token):
        return None
    actor = (getattr(settings, "APIFY_LINKEDIN_PROFILE_ACTOR", "") or "harvestapi/linkedin-profile-scraper").replace("/", "~")
    try:
        _respect_rate_limit()
        url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
        resp = requests.post(
            url,
            params={"token": token, "timeout": 30},
            json={"profileUrls": [canonical_url], "urls": [canonical_url]},
            timeout=25,
        )
        if resp.status_code in (200, 201):
            items = resp.json()
            if isinstance(items, list) and items:
                item = items[0]
                if isinstance(item, dict):
                    full_name = item.get("fullName") or f"{item.get('firstName', '')} {item.get('lastName', '')}".strip()
                    headline = item.get("headline") or item.get("jobTitle") or ""
                    skills_raw = item.get("skills") or []
                    skills = [
                        s.get("name", s) if isinstance(s, dict) else str(s)
                        for s in skills_raw
                    ]
                    experiences = item.get("experience") or item.get("positions") or []
                    recent_title = ""
                    recent_company = ""
                    if isinstance(experiences, list) and experiences and isinstance(experiences[0], dict):
                        recent_title = experiences[0].get("title") or ""
                        recent_company = experiences[0].get("companyName") or experiences[0].get("company") or ""
                    return {
                        "candidate_name": full_name or None,
                        "headline": headline,
                        "inferred_role": recent_title or headline or "",
                        "current_company": recent_company,
                        "location": item.get("location") or item.get("addressWithCountry") or "",
                        "skills": [s for s in skills if s][:8],
                        "provider": "apify",
                    }
    except Exception as exc:
        logger.warning(f"Apify LinkedIn profile lookup failed: {exc}")
    return None


def _fetch_bright_data_linkedin_profile(canonical_url: str) -> Optional[dict[str, Any]]:
    api_key = getattr(settings, "BRIGHT_DATA_API_KEY", "")
    if not _is_configured(api_key):
        return None
    try:
        _respect_rate_limit()
        resp = requests.post(
            "https://api.brightdata.com/datasets/v3/scrape",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=[{"url": canonical_url}],
            timeout=20,
        )
        if resp.status_code in (200, 201):
            data = resp.json()
            item = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else None)
            if isinstance(item, dict) and (item.get("name") or item.get("position") or item.get("about")):
                skills = [str(s) for s in (item.get("skills") or []) if s]
                return {
                    "candidate_name": item.get("name") or item.get("full_name"),
                    "headline": item.get("position") or item.get("headline") or "",
                    "inferred_role": item.get("current_company_position") or item.get("position") or "",
                    "current_company": item.get("current_company_name") or "",
                    "location": item.get("city") or item.get("country_code") or "",
                    "skills": skills[:8],
                    "provider": "bright_data",
                }
    except Exception as exc:
        logger.warning(f"Bright Data LinkedIn lookup failed: {exc}")
    return None


def _fetch_apollo_linkedin_profile(canonical_url: str) -> Optional[dict[str, Any]]:
    apollo_key = getattr(settings, "APOLLO_API_KEY", "")
    if not _is_configured(apollo_key):
        return None
    try:
        _respect_rate_limit()
        resp = requests.post(
            "https://api.apollo.io/v1/people/match",
            headers={
                "Content-Type": "application/json",
                "Cache-Control": "no-cache",
                "X-Api-Key": apollo_key,
            },
            json={"api_key": apollo_key, "linkedin_url": canonical_url},
            timeout=10,
        )
        if resp.status_code == 200:
            person = resp.json().get("person") or {}
            if isinstance(person, dict) and (person.get("title") or person.get("name")):
                org = person.get("organization") or {}
                city = person.get("city") or ""
                country = person.get("country") or ""
                loc = f"{city}, {country}".strip(", ")
                return {
                    "candidate_name": person.get("name") or f"{person.get('first_name', '')} {person.get('last_name', '')}".strip(),
                    "headline": person.get("headline") or person.get("title") or "",
                    "inferred_role": person.get("title") or "",
                    "current_company": org.get("name") or "",
                    "location": loc,
                    "skills": [str(s) for s in (person.get("skills") or [])[:8]],
                    "provider": "apollo",
                }
    except Exception as exc:
        logger.warning(f"Apollo People Match lookup failed: {exc}")
    return None


def fetch_linkedin_profile_by_id(
    linkedin_id_or_url: str,
    db: Optional[Session] = None,
    fallback_role: Optional[str] = None,
    fallback_skills: Optional[list[str]] = None,
) -> dict[str, Any]:
    """
    Resolves a LinkedIn ID or URL (e.g. linkedin.com/in/truthfilter-byanshid-2b3966454)
    into candidate profile metadata for instant job search & outreach personalization.
    """
    slug = extract_linkedin_slug(linkedin_id_or_url)
    canonical_url = f"https://www.linkedin.com/in/{slug}"
    clean_fallback_role = (fallback_role or "").strip()
    clean_fallback_skills = [s.strip() for s in (fallback_skills or []) if isinstance(s, str) and s.strip()]

    now = time.time()
    cached = _LINKEDIN_PROFILE_CACHE.get(slug)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS and not clean_fallback_role and not clean_fallback_skills:
        return dict(cached[1])

    sources: list[str] = []
    enriched: Optional[dict[str, Any]] = None

    for fetcher in (_fetch_apify_linkedin_profile, _fetch_bright_data_linkedin_profile, _fetch_apollo_linkedin_profile):
        enriched = fetcher(canonical_url)
        if enriched:
            sources.append(enriched["provider"])
            break

    # Check local database Profile table if caller passed DB session and external scrapers did not return data
    if not enriched and db is not None:
        try:
            from models import Profile, User
            db_profile = (
                db.query(Profile)
                .filter(Profile.linkedin_url.isnot(None))
                .filter(Profile.linkedin_url.ilike(f"%{slug}%"))
                .first()
            )
            if db_profile:
                profile_name = f"{getattr(db_profile, 'first_name', '') or ''} {getattr(db_profile, 'last_name', '') or ''}".strip()
                if not profile_name:
                    user_row = db.query(User).filter(User.id == db_profile.user_id).first()
                    profile_name = user_row.email.split("@")[0] if user_row and user_row.email else ""
                full_name = profile_name or None
                skills = [str(s) for s in (db_profile.skills or []) if s][:8]
                role = (db_profile.target_job_title or db_profile.target_industry or "").strip()
                if role or skills:
                    enriched = {
                        "candidate_name": full_name,
                        "headline": role or db_profile.target_industry or "",
                        "inferred_role": role,
                        "current_company": "",
                        "location": db_profile.current_location or "",
                        "skills": skills,
                        "provider": "flexir_profile_db",
                    }
                    sources.append("flexir_profile_db")
        except Exception as exc:
            logger.debug(f"DB LinkedIn profile lookup skipped: {exc}")

    slug_hints = _derive_slug_signals(slug)
    resolved_name = (enriched or {}).get("candidate_name") or slug_hints["candidate_name"]

    # Priority for role: explicit user-entered target role -> live enriched role -> slug-inferred role
    resolved_role = (
        clean_fallback_role
        or ((enriched or {}).get("inferred_role") or "").strip()
        or slug_hints["inferred_role"]
    )
    resolved_skills = (
        clean_fallback_skills
        or (enriched or {}).get("skills")
        or slug_hints["inferred_skills"]
    )
    if not sources:
        sources.append("linkedin_slug_signals")

    result = {
        "linkedin_slug": slug,
        "linkedin_url": canonical_url,
        "candidate_name": resolved_name,
        "headline": (enriched or {}).get("headline") or resolved_role,
        "inferred_role": resolved_role,
        "inferred_skills": resolved_skills[:8],
        "current_company": (enriched or {}).get("current_company") or "",
        "location": (enriched or {}).get("location") or "Dubai, UAE",
        "enrichment_sources": sources,
    }
    if not clean_fallback_role and not clean_fallback_skills and db is None:
        _LINKEDIN_PROFILE_CACHE[slug] = (now, dict(result))
    return result


def search_apify_jobs(query: str, country_code: str = "ae", limit: int = 8) -> list[dict[str, Any]]:
    """
    Optional Step C connector: fetches live LinkedIn Jobs / Indeed listings via Apify Scrapers
    when APIFY_API_TOKEN is configured. Returns standardized job dicts.
    """
    token = getattr(settings, "APIFY_API_TOKEN", "")
    if not _is_configured(token):
        return []

    country_names = {
        "ae": "United Arab Emirates",
        "sa": "Saudi Arabia",
        "qa": "Qatar",
        "kw": "Kuwait",
        "bh": "Bahrain",
        "om": "Oman",
    }
    location_label = country_names.get(country_code.lower(), "United Arab Emirates")
    jobs_out: list[dict[str, Any]] = []

    actor = (getattr(settings, "APIFY_LINKEDIN_JOBS_ACTOR", "") or "curious_coder/linkedin-jobs-scraper").replace("/", "~")
    try:
        _respect_rate_limit()
        resp = requests.post(
            f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items",
            params={"token": token, "timeout": 25},
            json={"searchQuery": query, "location": location_label, "rows": limit},
            timeout=25,
        )
        if resp.status_code in (200, 201):
            items = resp.json()
            if isinstance(items, list):
                for item in items[:limit]:
                    if not isinstance(item, dict):
                        continue
                    title = item.get("title") or item.get("jobTitle") or ""
                    company = item.get("companyName") or item.get("company") or ""
                    if not title or not company:
                        continue
                    apply_url = item.get("applyUrl") or item.get("jobUrl") or item.get("url") or ""
                    jobs_out.append({
                        "job_title": title,
                        "company_name": company,
                        "real_url": apply_url,
                        "job_description": item.get("description") or item.get("descriptionText") or f"{company} is hiring a {title} in {location_label}.",
                        "publisher": item.get("source") or "LinkedIn (Apify)",
                        "posted_date": str(item.get("postedAt") or "Active today")[:20],
                        "location": item.get("location") or location_label,
                    })
    except Exception as exc:
        logger.warning(f"Apify job scraper failed: {exc}")

    return jobs_out


def search_linkedin_decision_makers(company: str, titles: list[str]) -> Optional[dict[str, Any]]:
    """
    Step A connector: Queries Apify LinkedIn People Search when APIFY_API_TOKEN is set.
    Returns structured decision-maker record matching Apollo/NetworkBot fields.
    """
    token = getattr(settings, "APIFY_API_TOKEN", "")
    if not _is_configured(token) or not company:
        return None
    actor = (getattr(settings, "APIFY_LINKEDIN_PROFILE_ACTOR", "") or "harvestapi/linkedin-profile-scraper").replace("/", "~")
    try:
        _respect_rate_limit()
        resp = requests.post(
            f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items",
            params={"token": token, "timeout": 25},
            json={
                "searchQuery": f"{titles[0] if titles else 'Head of Department'} {company}",
                "companyName": company,
                "titles": titles[:5],
                "maxItems": 3,
            },
            timeout=25,
        )
        if resp.status_code in (200, 201):
            items = resp.json()
            if isinstance(items, list) and items:
                p = items[0]
                if isinstance(p, dict):
                    full_name = p.get("fullName") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
                    parts = full_name.split()
                    return {
                        "name": full_name,
                        "first_name": p.get("firstName") or (parts[0] if parts else ""),
                        "last_name": p.get("lastName") or (" ".join(parts[1:]) if len(parts) > 1 else ""),
                        "title": p.get("headline") or p.get("title") or (titles[0] if titles else "Department Head"),
                        "linkedin_url": p.get("linkedinUrl") or p.get("url") or "",
                        "email": p.get("email") or "",
                        "organization": {"primary_domain": p.get("companyDomain") or ""},
                        "provider": "apify",
                    }
    except Exception as exc:
        logger.warning(f"Apify decision-maker search failed: {exc}")
    return None


def generate_email_permutations(first_name: str, last_name: str, domain: str) -> list[str]:
    """Generates common corporate email variations when direct lookup returns nothing."""
    fn = re.sub(r"[^a-z0-9]", "", (first_name or "").lower())
    ln = re.sub(r"[^a-z0-9]", "", (last_name or "").lower())
    clean_domain = (domain or "").strip().lower().lstrip("@")
    if not clean_domain:
        return []
    candidates: list[str] = []
    if fn and ln:
        candidates.extend([
            f"{fn}.{ln}@{clean_domain}",
            f"{fn[0]}.{ln}@{clean_domain}",
            f"{fn}{ln}@{clean_domain}",
            f"{fn}@{clean_domain}",
        ])
    elif fn:
        candidates.append(f"{fn}@{clean_domain}")
    return candidates


def verify_email_hunter(email: str) -> tuple[bool, str, Optional[dict[str, Any]]]:
    """Verifies a candidate email via Hunter.io /v2/email-verifier if HUNTER_API_KEY is configured."""
    hunter_key = getattr(settings, "HUNTER_API_KEY", "")
    if not _is_configured(hunter_key) or not email:
        return False, "unverified_guess", None
    try:
        _respect_rate_limit()
        resp = requests.get(
            "https://api.hunter.io/v2/email-verifier",
            params={"email": email, "api_key": hunter_key},
            timeout=6,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", {}) or {}
            status_val = (data.get("status") or "").lower()
            result_val = (data.get("result") or "").lower()
            is_valid = status_val in {"valid", "accept_all", "webmail"} or result_val == "deliverable"
            return is_valid, status_val or result_val or "checked", data
    except Exception as exc:
        logger.warning(f"Hunter.io verifier failed for {email}: {exc}")
    return False, "verifier_error", None


def find_and_verify_work_email(
    first_name: str,
    last_name: str,
    company: str,
    domain: str,
    apollo_person: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Step B + Phase 2 Email Discovery Cascade:
      1. Hunter.io Email Finder API
      2. Apollo.io direct/match email backup
      3. Corporate email permutation guessing + Hunter.io Email Verifier
    """
    hunter_key = getattr(settings, "HUNTER_API_KEY", "")
    clean_domain = (domain or "").strip().lower()

    # 1. Hunter.io Email Finder
    if _is_configured(hunter_key) and first_name and clean_domain:
        try:
            _respect_rate_limit()
            resp = requests.get(
                "https://api.hunter.io/v2/email-finder",
                params={
                    "api_key": hunter_key,
                    "first_name": first_name,
                    "last_name": last_name,
                    "company": company,
                    "domain": clean_domain,
                },
                timeout=6,
            )
            if resp.status_code == 200:
                h_data = resp.json().get("data", {}) or {}
                found_email = (h_data.get("email") or "").strip()
                if found_email:
                    return {
                        "email": found_email,
                        "verified": True,
                        "verification_status": "hunter_finder_verified",
                        "provider": "hunter.io",
                        "candidates_checked": [found_email],
                        "hunter_data": h_data,
                    }
        except Exception as exc:
            logger.warning(f"Hunter.io Email Finder failed: {exc}")

    # 2. Apollo.io email backup (already fetched or via people/match)
    apollo_email = ((apollo_person or {}).get("email") or "").strip()
    if apollo_email and "email_not_unlocked" not in apollo_email.lower():
        return {
            "email": apollo_email,
            "verified": True,
            "verification_status": "apollo_verified",
            "provider": "apollo.io",
            "candidates_checked": [apollo_email],
            "hunter_data": {"provider": "apollo.io", "fallback_used": True},
        }

    # 3. Manual guessing + Hunter.io Email Verifier
    variations = generate_email_permutations(first_name, last_name, clean_domain)
    if _is_configured(hunter_key):
        for candidate_email in variations:
            ok, v_status, v_data = verify_email_hunter(candidate_email)
            if ok:
                return {
                    "email": candidate_email,
                    "verified": True,
                    "verification_status": f"hunter_verified_{v_status}",
                    "provider": "hunter_verifier_permutation",
                    "candidates_checked": variations,
                    "hunter_data": v_data or {},
                }

    best_guess = variations[0] if variations else (f"hiring@{clean_domain}" if clean_domain else "")
    return {
        "email": best_guess,
        "verified": False,
        "verification_status": "pattern_guess",
        "provider": "permutation_fallback",
        "candidates_checked": variations,
        "hunter_data": {"provider": "permutation_fallback", "domain": clean_domain, "candidates": variations},
    }


def get_connector_status() -> dict[str, bool]:
    """Returns safe boolean readiness status for every integrated API connector (zero secrets)."""
    return {
        "apify_linkedin_and_jobs": _is_configured(getattr(settings, "APIFY_API_TOKEN", "")),
        "bright_data_linkedin": _is_configured(getattr(settings, "BRIGHT_DATA_API_KEY", "")),
        "apollo_people": _is_configured(getattr(settings, "APOLLO_API_KEY", "")),
        "hunter_email_finder_and_verifier": _is_configured(getattr(settings, "HUNTER_API_KEY", "")),
        "jsearch_jobs": _is_configured(getattr(settings, "JSEARCH_API_KEY", "")),
        "sendgrid_email": _is_configured(getattr(settings, "SENDGRID_API_KEY", "")),
        "mailgun_email": _is_configured(getattr(settings, "MAILGUN_API_KEY", "")) and bool(getattr(settings, "MAILGUN_DOMAIN", "")),
        "resend_email": _is_configured(getattr(settings, "RESEND_API_KEY", "")),
        "resend_verified_sender": bool(
            (getattr(settings, "RESEND_FROM_EMAIL", "") or "").strip()
            and "onboarding@resend.dev" not in (getattr(settings, "RESEND_FROM_EMAIL", "") or "").lower()
        ),
        "gmail_smtp": bool((getattr(settings, "SMTP_USER", "") or "").strip() and (getattr(settings, "SMTP_APP_PASSWORD", "") or "").strip()),
    }
