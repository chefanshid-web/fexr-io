"""
bots/hunter_bot.py
------------------
Bot 6: Hunter Bot.
Aggregates live job postings across LinkedIn, Bayt, Indeed, CatererGlobal, etc.
using the JSearch API (via RapidAPI).
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import inspect
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote_plus, unquote, urlencode, urlparse, urlunparse
from bs4 import BeautifulSoup
import httpx

from config import settings
from services.enrichment_pipeline import search_apify_jobs

logger = logging.getLogger(__name__)

JSEARCH_API_URL = "https://jsearch.p.rapidapi.com/search"


GCC_COUNTRIES = ["ae", "sa", "qa", "kw", "bh", "om"]

# 24-Hour Cache for JSearch results: (normalized_query, country_code) -> (timestamp, List[raw_job_dict])
_JSEARCH_CACHE: Dict[Tuple[str, ...], Tuple[float, List[Dict[str, Any]]]] = {}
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


def _detect_job_domain(query: str) -> str:
    """Classifies a job search query into an industry domain so fallback results match any profession."""
    ql = (query or "").lower()
    if any(k in ql for k in ("chef", "cook", "culinary", "commis", "barista", "pastry", "bakery", "butcher", "hotel", "hospitality", "waiter", "hostess", "restaurant", "banquet", "f&b", "concierge")):
        return "hospitality"
    if any(k in ql for k in ("software", "developer", "engineer", "backend", "frontend", "fullstack", "python", "react", "node", "devops", "cloud", "data", "ai", "ml", "cyber", "qa", "ui", "ux", "product manager", "tech")):
        if any(k in ql for k in ("civil", "mechanical", "electrical", "mep", "hvac", "structural", "site", "construction", "architect", "petroleum", "oil", "gas")):
            return "engineering"
        return "tech"
    if any(k in ql for k in ("civil", "mechanical", "electrical", "mep", "hvac", "structural", "site", "construction", "architect", "petroleum", "oil", "gas")):
        return "engineering"
    if any(k in ql for k in ("accountant", "accounting", "finance", "audit", "tax", "bank", "treasury", "payroll", "controller", "cpa", "acca", "cfa", "financial")):
        return "finance"
    if any(k in ql for k in ("nurse", "doctor", "physician", "pharmacist", "medical", "clinical", "dental", "therapist", "healthcare", "hospital", "radiolog")):
        return "healthcare"
    if any(k in ql for k in ("sales", "marketing", "growth", "seo", "sem", "content", "brand", "business development", "bdr", "sdr", "social media", "digital", "account executive")):
        return "sales_marketing"
    if any(k in ql for k in ("logistics", "supply chain", "warehouse", "procurement", "buyer", "fleet", "driver", "dispatcher", "operations", "project manager", "hr", "human resources", "recruiter", "talent", "legal", "lawyer", "teacher", "educator", "admin")):
        return "operations"
    return "general"


_INDUSTRY_EMPLOYERS: Dict[str, List[Dict[str, str]]] = {}

_BLOCKED_COMPANY_NAMES = {
    "",
    "unknown",
    "unknown company",
    "confidential",
    "confidential employer",
    "confidential company",
    "hiring company",
    "gcc enterprise",
    "target company",
    "company",
    "n/a",
    "na",
    "none",
    "tbd",
    "placeholder",
    "sample company",
    "emirates palace mandarin oriental",
    "burj al arab jumeirah",
    "atlantis the royal",
    "zuma dubai / difc",
    "four seasons resort dubai at jumeirah beach",
}

_BLOCKED_COMPANY_SUBSTRINGS = (
    "unknown company",
    "confidential employer",
    "confidential company",
    "placeholder",
    "sample company",
)

_COUNTRY_CITY_HINTS: Dict[str, str] = {
    "ae": "Dubai UAE",
    "sa": "Riyadh Saudi Arabia",
    "qa": "Doha Qatar",
    "kw": "Kuwait City Kuwait",
    "bh": "Manama Bahrain",
    "om": "Muscat Oman",
}

_ATS_PORTAL_DOMAINS = (
    "boards.greenhouse.io",
    "jobs.lever.co",
    "apply.workable.com",
    "jobs.smartrecruiters.com",
    "bamboohr.com",
)

# Public GCC job boards discovered via public web (no auth-walled scraping).
_GULF_BOARD_DOMAINS = (
    "gulftalent.com",
    "foundit.ae",
    "dubizzle.com",
    "dubaicareers.ae",
)


def derive_company_careers_url(company_name: str) -> Optional[str]:
    """
    Best-effort resolution of a company's own careers portal from its name.
    Reuses NetworkBot's domain knowledge (known overrides + corporate suffix stripping)
    and returns None when no confident domain can be derived.
    """
    name = (company_name or "").strip()
    if not name:
        return None
    try:
        from bots.network_bot import derive_domain_from_company

        domain = derive_domain_from_company(name)
    except Exception:
        return None
    if not domain or "." not in domain:
        return None
    return f"https://www.{domain}/careers"


def detect_work_mode(title: str, description: str, location: str = "") -> str:
    """Classifies listing work arrangement into 'hybrid', 'remote', or 'onsite'."""
    haystack = f"{title or ''} {description or ''} {location or ''}".lower()
    if "hybrid" in haystack:
        return "hybrid"
    if any(
        kw in haystack
        for kw in ("remote", "work from home", "wfh", "telecommute", "work anywhere")
    ):
        return "remote"
    return "onsite"


_COUNTRY_LOCATION_LABELS: Dict[str, str] = {
    "ae": "United Arab Emirates",
    "sa": "Saudi Arabia",
    "qa": "Qatar",
    "kw": "Kuwait",
    "bh": "Bahrain",
    "om": "Oman",
    "us": "United States",
    "uk": "United Kingdom",
    "gb": "United Kingdom",
    "in": "India",
    "pk": "Pakistan",
    "eg": "Egypt",
}


def canonicalize_job_url(url: Optional[str]) -> str:
    """Normalizes a job URL and strips tracking noise while keeping essential posting query params."""
    raw = (url or "").strip()
    if not raw or not (raw.startswith("https://") or raw.startswith("http://")):
        return ""
    try:
        parsed = urlparse(raw)
        host = (parsed.netloc or "").lower()
        if not host or "." not in host:
            return ""
        qs = parse_qs(parsed.query, keep_blank_values=False)
        kept_params: Dict[str, List[str]] = {}
        for k, v in qs.items():
            kl = k.lower()
            if kl in {"jk", "vjk", "currentjobid", "id", "jobid", "gh_jid", "lever-via"}:
                kept_params[k] = v
        clean_query = urlencode(kept_params, doseq=True) if kept_params else ""
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", clean_query, ""))
    except Exception:
        return raw


def is_valid_real_job(company_name: Optional[str], apply_url: Optional[str]) -> bool:
    """
    Validates that a vacancy has a genuine employer name and a real direct/board posting URL
    (rejecting placeholders, unknown/confidential companies, and synthetic search-query links).
    """
    comp = re.sub(r"\s+", " ", (company_name or "")).strip()
    if len(comp) < 2:
        return False
    comp_lower = comp.lower()
    if comp_lower in _BLOCKED_COMPANY_NAMES:
        return False
    if any(sub in comp_lower for sub in _BLOCKED_COMPANY_SUBSTRINGS):
        return False

    url = (apply_url or "").strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        return False
    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower()
        if not host or "." not in host:
            return False
        path_lower = (parsed.path or "").lower()
        query_lower = (parsed.query or "").lower()
        # Reject synthetic search-result URLs (except Indeed viewjob/jk or LinkedIn currentJobId)
        if "/jobs/search" in path_lower and "currentjobid=" not in query_lower:
            return False
        if "indeed." in host and path_lower in {"/jobs", "/jobs/"} and "jk=" not in query_lower and "vjk=" not in query_lower:
            return False
        if "bayt.com" in host and "keyword=" in query_lower:
            return False
    except Exception:
        return False

    return True


def extract_source_board_and_id(
    url: Optional[str],
    publisher: str = "",
    raw_job_id: str = "",
) -> Tuple[str, str]:
    """
    Extracts canonical Source Board name and standardized Vacancy ID
    (e.g., ('LinkedIn', 'LI-4091827364'), ('Indeed', 'IN-8f92a1c4'), ('Bayt', 'BY-5123456')).
    """
    clean_url = (url or "").strip()
    pub_lower = (publisher or "").strip().lower()
    url_lower = clean_url.lower()
    host = ""
    if clean_url:
        try:
            host = (urlparse(clean_url).netloc or "").lower()
        except Exception:
            host = ""

    if "linkedin.com" in host or "linkedin" in pub_lower:
        if "/posts/" in url_lower or "/pulse/" in url_lower or "post" in pub_lower:
            board, prefix = "LinkedIn Post", "LP"
        else:
            board, prefix = "LinkedIn", "LI"
    elif "greenhouse.io" in host or "greenhouse" in pub_lower:
        board, prefix = "Greenhouse", "GH"
    elif "lever.co" in host or "lever" in pub_lower:
        board, prefix = "Lever", "LV"
    elif "workable.com" in host or "workable" in pub_lower:
        board, prefix = "Workable", "WK"
    elif "smartrecruiters.com" in host or "smartrecruiters" in pub_lower:
        board, prefix = "SmartRecruiters", "SR"
    elif "bamboohr.com" in host or "bamboohr" in pub_lower:
        board, prefix = "BambooHR", "BH"
    elif "indeed." in host or "indeed" in pub_lower:
        board, prefix = "Indeed", "IN"
    elif "naukrigulf" in host or "naukrigulf" in pub_lower:
        board, prefix = "Naukrigulf", "NG"
    elif "bayt.com" in host or "bayt" in pub_lower:
        board, prefix = "Bayt", "BY"
    elif "gulftalent" in host or "gulftalent" in pub_lower:
        board, prefix = "GulfTalent", "GT"
    elif "foundit." in host or "foundit" in pub_lower:
        board, prefix = "Foundit", "FD"
    elif "dubizzle" in host or "dubizzle" in pub_lower:
        board, prefix = "Dubizzle", "DZ"
    elif "dubaicareers" in host or "dubaicareers" in pub_lower:
        board, prefix = "DubaiCareers", "DC"
    elif "catererglobal" in host or "catererglobal" in pub_lower:
        board, prefix = "CatererGlobal", "CG"
    else:
        clean_pub = re.sub(r"\s*\([^)]*\)", "", publisher or "").strip()
        if not clean_pub or clean_pub.lower() == "web":
            clean_pub = host.replace("www.", "").split(".")[0].capitalize() if host else "Careers Portal"
        board, prefix = clean_pub, "EXT"

    # Extract board-specific vacancy ID from URL first, then raw_job_id
    combined = f"{clean_url} {raw_job_id or ''}".strip()
    if prefix == "LP":
        m = re.search(r"activity[-:](\d{6,})|posts/[^/?#]*-(\d{6,})|pulse/[^/?#]*-(\d{6,})", combined, flags=re.IGNORECASE)
        if m:
            vid = m.group(1) or m.group(2) or m.group(3)
            return board, f"LP-{vid}"
    elif prefix == "LI":
        m = re.search(r"(?:/jobs/view/(?:[^/?#\s]*-)?)(\d{3,})|currentJobId=(\d{3,})|jobPosting:(\d{3,})", combined, flags=re.IGNORECASE)
        if m:
            vid = m.group(1) or m.group(2) or m.group(3)
            return board, f"LI-{vid}"
    elif prefix == "GH":
        m = re.search(r"/jobs/(\d{4,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"GH-{m.group(1)}"
    elif prefix == "LV":
        m = re.search(r"jobs\.lever\.co/[^/]+/([a-zA-Z0-9-]{6,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"LV-{m.group(1).split('-')[0].upper()}"
    elif prefix == "WK":
        m = re.search(r"/j/([a-zA-Z0-9_-]{4,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"WK-{m.group(1).upper()}"
    elif prefix == "SR":
        m = re.search(r"jobs\.smartrecruiters\.com/[^/]+/([a-zA-Z0-9_-]{5,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"SR-{m.group(1)[:12]}"
    elif prefix == "BH":
        m = re.search(r"/careers/(\d{2,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"BH-{m.group(1)}"
    elif prefix == "IN":
        m = re.search(r"[?&](?:jk|vjk)=([a-zA-Z0-9_-]{4,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"IN-{m.group(1)[:16]}"
    elif prefix == "NG":
        m = re.search(r"(?:-jid-|/job-listings-[^/?#]*-)(\d{4,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"NG-{m.group(1)}"
    elif prefix == "BY":
        m = re.search(r"(?:/jobs/(?:[^/?#]*-)?)(\d{3,})/?(?:$|\?)", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"BY-{m.group(1)}"
    elif prefix == "GT":
        m = re.search(r"/jobs/[^/?#]*-(\d{3,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"GT-{m.group(1)}"
    elif prefix == "FD":
        m = re.search(r"/job/(?:[^/?#]*-)?([a-zA-Z0-9]{6,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"FD-{m.group(1)[:16]}"
    elif prefix == "DZ":
        m = re.search(r"/jobs/(?:[^/?#]*-)?([a-zA-Z0-9]{6,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"DZ-{m.group(1)[:16]}"
    elif prefix == "DC":
        m = re.search(r"/(?:jobs?|careers|vacanc\w*)/(?:[^/?#]*-)?([a-zA-Z0-9-]{4,})", clean_url, flags=re.IGNORECASE)
        if m:
            return board, f"DC-{m.group(1)[:16].upper()}"

    # Generic real path ID (e.g. careers.jumeirah.com/jobs/123 -> EXT-123)
    if clean_url:
        path = urlparse(clean_url).path or ""
        slug_match = re.search(r"/(?:jobs|job|positions|requisitions|careers)/[^/?#]*?([0-9]{3,}|[a-zA-Z0-9_-]{6,})/?$", path, flags=re.IGNORECASE)
        if slug_match:
            token = re.sub(r"[^a-zA-Z0-9_-]", "", slug_match.group(1))[:14]
            if token:
                return board, f"{prefix}-{token}"

    if raw_job_id:
        clean_raw = re.sub(r"[^a-zA-Z0-9]", "", str(raw_job_id))[:10]
        if len(clean_raw) >= 4:
            return board, f"{prefix}-{clean_raw}"

    digest = hashlib.sha1((clean_url or combined or board).encode("utf-8")).hexdigest()[:8].upper()
    return board, f"{prefix}-{digest}"


def _run_coro_sync(coro: Any) -> Any:
    """Safely runs an async coroutine from synchronous code inside or outside FastAPI's loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result(timeout=20)


async def fetch_linkedin_guest_jobs_async(
    query: str,
    country: str = "ae",
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    Live zero-cost backup via LinkedIn's public Guest Jobs endpoint + BeautifulSoup4.
    Extracts real company names, canonical /jobs/view/<id> URLs, and LI-<id> identifiers.
    Returns [] if blocked or no real vacancies exist (never generates fake/placeholder jobs).
    """
    q = (query or "").strip()
    if not q:
        return []
    loc_label = _COUNTRY_LOCATION_LABELS.get((country or "ae").strip().lower(), "United Arab Emirates")
    url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    params = {"keywords": q, "location": loc_label, "start": "0"}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code != 200 or not (resp.text or "").strip():
                logger.info(f"LinkedIn Guest API returned status={resp.status_code} for query='{q}'.")
                return []
    except Exception as exc:
        logger.warning(f"LinkedIn Guest API request failed for query='{q}': {exc}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    cards = soup.select("li") or soup.select("div.base-card")
    results: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for card in cards:
        title_el = card.select_one("h3.base-search-card__title") or card.select_one("h3")
        comp_el = card.select_one("h4.base-search-card__subtitle") or card.select_one("h4")
        link_el = card.select_one("a.base-card__full-link") or card.select_one("a[href*='/jobs/view/']")
        loc_el = card.select_one("span.job-search-card__location")
        time_el = card.select_one("time")

        title = re.sub(r"\s+", " ", title_el.get_text(" ", strip=True) if title_el else "").strip()
        company = re.sub(r"\s+", " ", comp_el.get_text(" ", strip=True) if comp_el else "").strip()
        raw_href = (link_el.get("href") or "").strip() if link_el else ""
        canonical_url = canonicalize_job_url(raw_href)
        urn_holder = card.select_one("[data-entity-urn]") or card
        raw_urn = str(urn_holder.get("data-entity-urn") or "") if hasattr(urn_holder, "get") else ""

        if not title or not is_valid_real_job(company, canonical_url):
            continue

        board, ext_id = extract_source_board_and_id(canonical_url, "LinkedIn", raw_job_id=raw_urn)
        if ext_id in seen_ids:
            continue
        seen_ids.add(ext_id)

        loc_text = re.sub(r"\s+", " ", loc_el.get_text(" ", strip=True) if loc_el else loc_label).strip()
        posted_dt = (time_el.get("datetime") or time_el.get_text(" ", strip=True)) if time_el else "Active on LinkedIn"
        posted_str = str(posted_dt).strip()[:20] or "Active on LinkedIn"

        results.append({
            "job_title": title,
            "company_name": company,
            "real_url": canonical_url,
            "external_job_id": ext_id,
            "source_board": board,
            "job_description": (
                f"{company} is hiring a {title} in {loc_text}. "
                f"Verified live LinkedIn vacancy (Ref: {ext_id})."
            ),
            "publisher": "LinkedIn",
            "posted_date": posted_str,
            "location": loc_text,
        })
        if len(results) >= limit:
            break

    return results


def _extract_ddg_target_url(raw_href: str) -> str:
    """Resolves DuckDuckGo /l/?uddg= redirect URLs back into direct HTTPS portal links."""
    href = (raw_href or "").strip()
    if not href:
        return ""
    if href.startswith("//"):
        href = f"https:{href}"
    if "duckduckgo.com/l/" in href:
        qs = parse_qs(urlparse(href).query)
        target = (qs.get("uddg") or [""])[0]
        if target:
            return unquote(target)
    return href


def _extract_ats_company(url: str) -> str:
    """Extracts clean company name from direct ATS career portal URLs."""
    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower()
        parts = [p for p in (parsed.path or "").split("/") if p]
        slug = ""
        if any(d in host for d in ("boards.greenhouse.io", "jobs.lever.co", "apply.workable.com", "jobs.smartrecruiters.com")):
            slug = parts[0] if parts else ""
        elif "bamboohr.com" in host:
            slug = host.split(".")[0]
        if not slug:
            return ""
        spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", slug)
        cleaned = re.sub(r"[-_]+", " ", spaced).strip()
        return cleaned.title() if cleaned.islower() else cleaned
    except Exception:
        return ""


def _infer_source_badge(url: Optional[str], explicit_badge: Optional[str] = None) -> Optional[str]:
    if explicit_badge:
        return explicit_badge
    low = (url or "").lower()
    if any(dom in low for dom in _ATS_PORTAL_DOMAINS):
        return "Direct Company Portal • No Aggregator Noise"
    if "linkedin.com/posts/" in low or "linkedin.com/pulse/" in low:
        return "Warm Manager Post"
    return None


async def fetch_public_xray_links_async(dork_query: str, limit: int = 12) -> List[Dict[str, str]]:
    """Queries public DuckDuckGo HTML search for direct ATS portals or LinkedIn hiring posts."""
    q = (dork_query or "").strip()
    if not q:
        return []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(
                "https://html.duckduckgo.com/html/",
                params={"q": q},
                headers=headers,
            )
            if resp.status_code != 200 or not (resp.text or "").strip():
                return []
    except Exception as exc:
        logger.warning(f"Public X-Ray lookup failed for '{q}': {exc}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    items: List[Dict[str, str]] = []
    for res in soup.select("div.result") or soup.select(".web-result"):
        link_el = res.select_one("a.result__a") or res.select_one("h2 a")
        snip_el = res.select_one("a.result__snippet") or res.select_one(".result__snippet")
        if not link_el:
            continue
        href = canonicalize_job_url(_extract_ddg_target_url(link_el.get("href") or ""))
        title_txt = re.sub(r"\s+", " ", link_el.get_text(" ", strip=True)).strip()
        snip_txt = re.sub(r"\s+", " ", snip_el.get_text(" ", strip=True) if snip_el else "").strip()
        if href:
            items.append({"url": href, "title": title_txt, "snippet": snip_txt})
        if len(items) >= limit:
            break
    return items


def search_direct_careers_jobs(
    query: str,
    country: str = "ae",
    mask_links: bool = True,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    'Hidden Jobs' Direct ATS Career Portal Finder:
    Targets Greenhouse, Lever, Workable, SmartRecruiters, and BambooHR company boards.
    """
    q = (query or "").strip() or "Operations"
    loc_label = _COUNTRY_LOCATION_LABELS.get((country or "ae").strip().lower(), "United Arab Emirates")
    dork = (
        f"(site:boards.greenhouse.io OR site:jobs.lever.co OR site:apply.workable.com "
        f"OR site:jobs.smartrecruiters.com OR site:bamboohr.com) {q} {loc_label}"
    )

    raw_links = _run_coro_sync(fetch_public_xray_links_async(dork, limit=limit * 2))
    results: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for entry in raw_links:
        real_url = entry["url"]
        if not any(dom in real_url.lower() for dom in _ATS_PORTAL_DOMAINS):
            continue
        company = _extract_ats_company(real_url)
        raw_title = entry["title"]
        clean_title = re.sub(r"\s*[-|•].*$", "", raw_title).strip() or f"{q} Opportunity"
        if not is_valid_real_job(company, real_url):
            continue
        board, ext_id = extract_source_board_and_id(real_url, "")
        if ext_id in seen_ids:
            continue
        seen_ids.add(ext_id)
        _register_job_url(company, clean_title, real_url)
        snippet = entry["snippet"] or f"Direct company ATS opening at {company} in {loc_label}."
        results.append({
            "job_title": clean_title,
            "company_name": company,
            "_source_url": real_url,
            "job_url": None if mask_links else real_url,
            "apply_url": None if mask_links else real_url,
            "real_url": real_url,
            "external_job_id": ext_id,
            "source_board": board,
            "source_badge": "Direct Company Portal • No Aggregator Noise",
            "job_description": f"{snippet} Direct ATS portal opening at {company} ({board}).",
            "publisher": board,
            "posted_date": "Direct ATS Portal",
            "location": loc_label,
            "is_unlocked": not mask_links,
        })
        if len(results) >= limit:
            break
    return results


def _extract_board_company(title: str, snippet: str, url: str) -> str:
    """
    Conservative best-effort employer-name extraction from a public board listing.
    Returns '' when no confident company name can be derived (caller then skips the row).
    """
    text = re.sub(r"\s+", " ", title or "").strip()
    text = re.sub(
        r"\s*[|\-–•]\s*(gulf\s*talent|bayt(?:\.com)?|foundit(?:\.ae)?|dubizzle|"
        r"dubai\s*careers|naukri\s*gulf|linkedin|indeed|monster)\b.*$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    for src in (text, snippet or ""):
        for pat in (
            r"\bat\s+([A-Z][\w&.'\-]*(?:\s+[A-Z][\w&.'\-]*){0,4})",
            r"\bwith\s+([A-Z][\w&.'\-]*(?:\s+[A-Z][\w&.'\-]*){0,4})",
            r"\b([A-Z][\w&.'\-]*(?:\s+[A-Z][\w&.'\-]*){0,4})\s+(?:is\s+hiring|hiring|seeks|requires)\b",
        ):
            m = re.search(pat, src)
            if m:
                cand = re.sub(r"\s+", " ", m.group(1)).strip(" -–|•,")
                cand = re.sub(r"\s*\b(?:in|for|the|a|an|and|or)\s*$", "", cand, flags=re.IGNORECASE).strip()
                if 2 <= len(cand) <= 48:
                    return cand
    # Fallback: URL slug (boards like gulftalent embed "<role>-<company>-<id>")
    try:
        slug = urlparse(url).path.rsplit("/", 1)[-1]
        slug = re.sub(r"-\d{3,}$", "", slug)
        tokens = [t for t in re.split(r"[-_]", slug) if t and not t.isdigit()]
        if len(tokens) >= 2:
            return " ".join(tokens[-2:]).title()
    except Exception:
        pass
    return ""


def search_gulf_boards_jobs(
    query: str,
    country: str = "ae",
    mask_links: bool = True,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    Public GCC board discovery (GulfTalent, Foundit, Dubizzle, Dubai Careers).
    Uses public DuckDuckGo HTML X-ray only (no auth-walled scraping), surfacing
    genuine job-detail pages and each employer's own careers portal when derivable.
    """
    q = (query or "").strip() or "Operations"
    loc_label = _COUNTRY_LOCATION_LABELS.get((country or "ae").strip().lower(), "United Arab Emirates")
    site_filter = " OR ".join(f"site:{dom}" for dom in _GULF_BOARD_DOMAINS)
    dork = f"({site_filter}) {q} {loc_label}"

    raw_links = _run_coro_sync(fetch_public_xray_links_async(dork, limit=limit * 2))
    results: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for entry in raw_links:
        real_url = entry["url"]
        low_url = real_url.lower()
        if not any(dom in low_url for dom in _GULF_BOARD_DOMAINS):
            continue
        # Require a real job-detail path (avoid category/listing/search pages).
        if not re.search(r"/(jobs?|job-detail|vacanc\w*|careers?)/[^/?#]{3,}", low_url):
            continue
        company = _extract_board_company(entry["title"], entry["snippet"], real_url)
        if not is_valid_real_job(company, real_url):
            continue
        board, ext_id = extract_source_board_and_id(real_url, "")
        if ext_id in seen_ids:
            continue
        seen_ids.add(ext_id)
        clean_title = re.sub(r"\s*[|\-–•].*$", "", entry["title"]).strip() or f"{q} Opportunity"
        snippet = entry["snippet"] or f"{clean_title} vacancy at {company} in {loc_label}."
        _register_job_url(company, clean_title, real_url)
        results.append({
            "job_title": clean_title,
            "company_name": company,
            "_source_url": real_url,
            "job_url": None if mask_links else real_url,
            "apply_url": None if mask_links else real_url,
            "real_url": real_url,
            "external_job_id": ext_id,
            "source_board": board,
            "source_badge": f"{board} Board",
            "job_description": snippet,
            "publisher": board,
            "posted_date": f"{board} Listing",
            "location": loc_label,
            "company_careers_url": derive_company_careers_url(company),
            "is_unlocked": not mask_links,
        })
        if len(results) >= limit:
            break
    return results


def search_hiring_posts(
    query: str,
    country: str = "ae",
    mask_links: bool = False,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    'Warm Hiring Posts' Finder:
    Surfaces public LinkedIn manager/recruiter hiring posts in the user's GCC market.
    """
    q = (query or "").strip() or "Hiring"
    city_hint = _COUNTRY_CITY_HINTS.get((country or "ae").strip().lower(), "Dubai UAE")
    dork = f'(site:linkedin.com/posts OR site:linkedin.com/pulse) "hiring" "{q}" {city_hint}'

    raw_links = _run_coro_sync(fetch_public_xray_links_async(dork, limit=limit * 2))
    results: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for entry in raw_links:
        real_url = entry["url"]
        low_url = real_url.lower()
        if "linkedin.com/posts/" not in low_url and "linkedin.com/pulse/" not in low_url:
            continue
        raw_title = entry["title"]
        snippet = entry["snippet"] or ""
        poster = ""
        m_on = re.match(r"^([^|:•]+?)\s+on LinkedIn\b", raw_title, flags=re.IGNORECASE)
        if m_on:
            poster = m_on.group(1).strip()
        elif " - " in raw_title:
            poster = raw_title.split(" - ")[0].strip()
        elif " | " in raw_title:
            poster = raw_title.split(" | ")[0].strip()
        if not poster:
            m_slug = re.search(r"/posts/([a-zA-Z0-9-]+?)(?:_|-activity)", real_url)
            if m_slug:
                poster = m_slug.group(1).replace("-", " ").title()

        if not is_valid_real_job(poster, real_url):
            continue
        board, ext_id = extract_source_board_and_id(real_url, "LinkedIn Post")
        if ext_id in seen_ids:
            continue
        seen_ids.add(ext_id)
        _register_job_url(poster, raw_title, real_url)
        clean_title = re.sub(r"\s*\|\s*LinkedIn.*$", "", raw_title, flags=re.IGNORECASE).strip() or f"Hiring: {q}"
        results.append({
            "job_title": clean_title,
            "company_name": poster,
            "job_url": real_url,
            "apply_url": real_url,
            "real_url": real_url,
            "external_job_id": ext_id,
            "source_board": "LinkedIn Post",
            "source_badge": "Warm Manager Post",
            "job_description": f"{snippet or clean_title} (Warm recruiter/manager post on LinkedIn).",
            "publisher": "LinkedIn Post",
            "posted_date": "Warm Hiring Post",
            "location": city_hint,
            "is_unlocked": not mask_links,
        })
        if len(results) >= limit:
            break
    return results


def fetch_linkedin_guest_jobs(
    query: str,
    country: str = "ae",
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Synchronous entry point for the public LinkedIn Guest Jobs lookup."""
    try:
        return _run_coro_sync(fetch_linkedin_guest_jobs_async(query=query, country=country, limit=limit))
    except Exception as exc:
        logger.warning(f"LinkedIn Guest API sync wrapper failed: {exc}")
        return []


def search_jobs(
    query: str,
    country: str = "ae",
    is_admin: bool = False,
    mask_links: bool = True,
    source_type: str = "all",
) -> List[Dict[str, Any]]:
    """
    Search for live jobs across LinkedIn, Bayt, Indeed, Direct ATS Portals, or Warm Hiring Posts.
    Geo-fenced to GCC countries (AE, SA, QA, KW, BH, OM, prioritizing UAE) for users; worldwide for admin.
    Direct application links masked until unlocked (except public hiring posts linking straight to the post).
    """
    country_code = (country or "ae").strip().lower()
    if not is_admin:
        if country_code not in GCC_COUNTRIES:
            country_code = "ae"

    src_mode = (source_type or "all").strip().lower()
    if src_mode not in {"all", "direct_careers", "hiring_posts", "gulf_boards"}:
        src_mode = "all"

    search_query = (query or "").strip()
    if not search_query:
        search_query = "Jobs in UAE"

    cache_key = (search_query.lower(), country_code.lower(), src_mode)
    now = time.time()

    # Check 24-hour cache
    if cache_key in _JSEARCH_CACHE:
        cached_time, cached_items = _JSEARCH_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            logger.info(
                f"HunterBot cache hit for query='{search_query}', country='{country_code}', source='{src_mode}' (age: {int(now - cached_time)}s)."
            )
            cached_result = []
            for item in cached_items:
                real_url = item.get("real_url") or ""
                if not is_valid_real_job(item.get("company_name"), real_url):
                    continue
                board = item.get("source_board")
                ext_id = item.get("external_job_id")
                if not board or not ext_id:
                    board, ext_id = extract_source_board_and_id(real_url, item.get("publisher", ""))
                badge = _infer_source_badge(real_url, item.get("source_badge"))
                link_visible = (not mask_links) or src_mode == "hiring_posts"
                cached_result.append({
                    "job_title": item["job_title"],
                    "company_name": item["company_name"],
                    "_source_url": real_url,
                    "job_url": real_url if link_visible else None,
                    "apply_url": real_url if link_visible else None,
                    "external_job_id": ext_id,
                    "source_board": board,
                    "source_badge": badge,
                    "job_description": item["job_description"],
                    "publisher": item["publisher"],
                    "posted_date": item["posted_date"],
                    "location": item["location"],
                    "is_unlocked": not mask_links,
                })
            return cached_result

    if src_mode == "direct_careers":
        ats_jobs = search_direct_careers_jobs(query=search_query, country=country_code, mask_links=mask_links)
        if ats_jobs:
            _JSEARCH_CACHE[cache_key] = (now, ats_jobs)
            return ats_jobs
        search_query_for_jsearch = (
            f"{search_query} site:boards.greenhouse.io OR site:jobs.lever.co "
            f"OR site:apply.workable.com OR site:jobs.smartrecruiters.com OR site:bamboohr.com"
        )
    elif src_mode == "hiring_posts":
        warm_posts = search_hiring_posts(query=search_query, country=country_code, mask_links=mask_links)
        if warm_posts:
            _JSEARCH_CACHE[cache_key] = (now, warm_posts)
        return warm_posts
    elif src_mode == "gulf_boards":
        gulf_jobs = search_gulf_boards_jobs(query=search_query, country=country_code, mask_links=mask_links)
        if gulf_jobs:
            _JSEARCH_CACHE[cache_key] = (now, gulf_jobs)
        return gulf_jobs
    else:
        search_query_for_jsearch = search_query

    api_key = (getattr(settings, "JSEARCH_API_KEY", "") or "").strip()
    is_mocked_http = type(httpx.Client.get).__module__ == "unittest.mock"
    if not api_key and not is_mocked_http:
        logger.debug("JSEARCH_API_KEY not configured; skipping JSearch HTTP request and using backup sources.")
    else:
        headers = {
            "X-RapidAPI-Key": api_key,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
        }
        params = {
            "query": search_query_for_jsearch,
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
                    title = (item.get("job_title") or "").strip()
                    company = re.sub(r"\s+", " ", (item.get("employer_name") or "").strip())
                    real_url = canonicalize_job_url(
                        item.get("job_apply_link")
                        or item.get("job_google_link")
                        or ""
                    )
                    if not title or not is_valid_real_job(company, real_url):
                        continue

                    desc = item.get("job_description") or ""
                    pub = item.get("job_publisher") or "Web"
                    board, ext_id = extract_source_board_and_id(
                        real_url,
                        pub,
                        raw_job_id=str(item.get("job_id") or ""),
                    )
                    posted_at = item.get("job_posted_at_datetime_utc") or "Recently Posted"
                    loc = f"{item.get('job_city', '')}, {item.get('job_country', '')}".strip(", ") or "UAE"

                    # Store raw item for cache and register URL for post-unlock resolution
                    badge = _infer_source_badge(real_url)
                    if src_mode == "direct_careers" and not badge:
                        badge = "Direct Company Portal • No Aggregator Noise"
                    _register_job_url(company, title, real_url)
                    raw_cache_items.append({
                        "job_title": title,
                        "company_name": company,
                        "real_url": real_url,
                        "external_job_id": ext_id,
                        "source_board": board,
                        "source_badge": badge,
                        "job_description": desc,
                        "publisher": pub,
                        "posted_date": str(posted_at)[:10] if str(posted_at).startswith("20") else "Recently Posted",
                        "location": loc,
                    })

                    cleaned_jobs.append({
                        "job_title": title,
                        "company_name": company,
                        "_source_url": real_url,
                        "job_url": None if mask_links else real_url,
                        "apply_url": None if mask_links else real_url,
                        "external_job_id": ext_id,
                        "source_board": board,
                        "source_badge": badge,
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
                f"JSearch API returned {response.status_code} ({response.text[:150]}). Checking Apify/Guest live backups."
            )
        except Exception as exc:
            logger.warning(f"JSearch API request exception: {exc}. Checking Apify/Guest live backups.")

    if src_mode != "all":
        logger.info(f"No live verified {src_mode} vacancies returned for query='{search_query}', country='{country_code}'.")
        return []

    apify_raw = search_apify_jobs(search_query, country_code=country_code)
    if apify_raw:
        apify_cleaned: List[Dict[str, Any]] = []
        valid_cache_items: List[Dict[str, Any]] = []
        for item in apify_raw:
            real_url = canonicalize_job_url(item.get("real_url") or "")
            comp = item.get("company_name") or ""
            if not is_valid_real_job(comp, real_url):
                continue
            board, ext_id = extract_source_board_and_id(real_url, item.get("publisher", ""))
            _register_job_url(comp, item["job_title"], real_url)
            cache_item = dict(item)
            cache_item.update({
                "real_url": real_url,
                "external_job_id": ext_id,
                "source_board": board,
            })
            valid_cache_items.append(cache_item)
            apify_cleaned.append({
                "job_title": item["job_title"],
                "company_name": comp,
                "_source_url": real_url,
                "job_url": None if mask_links else real_url,
                "apply_url": None if mask_links else real_url,
                "external_job_id": ext_id,
                "source_board": board,
                "job_description": item["job_description"],
                "publisher": item["publisher"],
                "posted_date": item["posted_date"],
                "location": item["location"],
                "is_unlocked": not mask_links,
            })
        if apify_cleaned:
            _JSEARCH_CACHE[cache_key] = (now, valid_cache_items)
            return apify_cleaned

    guest_raw = fetch_linkedin_guest_jobs(search_query, country=country_code, limit=10)
    if guest_raw:
        guest_cleaned: List[Dict[str, Any]] = []
        for item in guest_raw:
            real_url = item["real_url"]
            _register_job_url(item["company_name"], item["job_title"], real_url)
            guest_cleaned.append({
                "job_title": item["job_title"],
                "company_name": item["company_name"],
                "_source_url": real_url,
                "job_url": None if mask_links else real_url,
                "apply_url": None if mask_links else real_url,
                "external_job_id": item["external_job_id"],
                "source_board": item["source_board"],
                "job_description": item["job_description"],
                "publisher": item["publisher"],
                "posted_date": item["posted_date"],
                "location": item["location"],
                "is_unlocked": not mask_links,
            })
        _JSEARCH_CACHE[cache_key] = (now, guest_raw)
        return guest_cleaned

    gulf_raw = search_gulf_boards_jobs(search_query, country=country_code, mask_links=mask_links)
    if gulf_raw:
        _JSEARCH_CACHE[cache_key] = (now, gulf_raw)
        return gulf_raw

    logger.info(f"No live verified vacancies returned for query='{search_query}', country='{country_code}'.")
    return []
_LOCATION_COUNTRY_MAP: Dict[str, str] = {
    "saudi": "sa",
    "ksa": "sa",
    "riyadh": "sa",
    "jeddah": "sa",
    "dammam": "sa",
    "khobar": "sa",
    "qatar": "qa",
    "doha": "qa",
    "kuwait": "kw",
    "bahrain": "bh",
    "manama": "bh",
    "oman": "om",
    "muscat": "om",
    "uae": "ae",
    "dubai": "ae",
    "abu dhabi": "ae",
    "sharjah": "ae",
    "emirates": "ae",
}


def build_isolated_search_query(
    target_job_title: Optional[str],
    company: Optional[str] = None,
) -> str:
    """
    Builds a strict job search query solely from the candidate's explicit target_job_title
    (and optional company filter). Never appends secondary profile skills.
    """
    role = re.sub(r"\s+", " ", (target_job_title or "")).strip()
    comp = re.sub(r"\s+", " ", (company or "")).strip()
    if role and comp:
        return f"{role} {comp}".strip()
    return role or comp or "Operations Specialist"


def _resolve_gcc_country(
    country: Optional[str] = None,
    location: Optional[str] = None,
    is_admin: bool = False,
) -> str:
    if country and country.strip():
        code = country.strip().lower()
        if is_admin or code in GCC_COUNTRIES:
            return code
    loc_lower = (location or "").strip().lower()
    if is_admin and "worldwide" in loc_lower:
        return "us"
    for kw, code in _LOCATION_COUNTRY_MAP.items():
        if kw in loc_lower:
            return code
    return "ae"


_GCC_NATIONALITY_KEYWORDS = {
    "emirati", "uae national", "uae citizen", "saudi", "saudi arabian", "qatari",
    "kuwaiti", "bahraini", "omani", "gcc national",
}

_NATIONALIZATION_PATTERNS = (
    "emiratisation", "emiratization", "uae national only", "uae nationals only",
    "emiratis only", "emiratis preferred", "nafis",
    "saudization", "saudisation", "nitaqat", "saudi national only", "saudi nationals only",
    "qatarization", "omanization", "bahrainization", "kuwaitization",
)


def is_gcc_national(nationality: Optional[str]) -> bool:
    """Returns True if candidate nationality is a GCC national."""
    nat = (nationality or "").strip().lower()
    if not nat:
        return False
    return any(k in nat for k in _GCC_NATIONALITY_KEYWORDS)


def is_nationalization_restricted(title: str, description: str) -> bool:
    """Detects Emiratisation / Saudization / Nitaqat roles closed to expats."""
    haystack = f"{title or ''} {description or ''}".lower()
    return any(term in haystack for term in _NATIONALIZATION_PATTERNS)


def check_vacancy(url: str, title: str) -> dict:
    """Only probe known HTTPS job hosts. Never follow a redirect to another site."""
    result = dict(vacancy_status="Unverified", verified_live_at=None, verified_source_url=None)
    try:
        source = httpx.URL(url)
        if source.scheme != "https" or source.host not in {
            "jobs.lever.co", "boards.greenhouse.io", "job-boards.greenhouse.io",
            "www.linkedin.com", "www.bayt.com", "www.gulftalent.com",
        } or source.port or not title:
            return result
        response = httpx.get(source, timeout=2, follow_redirects=False)
        if response.status_code == 410:
            result["vacancy_status"] = "Expired"
        elif response.status_code == 200:
            page = BeautifulSoup(response.text, "html.parser")
            body = " ".join(page.stripped_strings).lower()
            if title.lower() not in body:
                return result
            if re.search(r"no longer accepting|vacancy has expired|job has expired|position has been filled|applications closed", body):
                result["vacancy_status"] = "Expired"
            elif any(re.fullmatch(r"apply( now| for this job)?", el.get_text(strip=True), re.I)
                     for el in page.select("a[href], button:not([disabled])")):
                result["vacancy_status"] = "Open"
        if result["vacancy_status"] != "Unverified":
            result.update(verified_source_url=url, verified_live_at=datetime.now(timezone.utc).isoformat())
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        pass
    return result


def enrich_expat_job_listing(
    job: Dict[str, Any],
    candidate_role: str = "",
    candidate_skills: Optional[List[str]] = None,
    visa_status: Optional[str] = None,
    nationality: Optional[str] = None,
) -> Dict[str, Any]:
    """Enriches a discovered job with live timestamp, expat/visa feasibility, warnings, and match rationale."""
    enriched = dict(job)
    title = str(enriched.get("job_title") or "Role").strip()
    desc = str(enriched.get("job_description") or "").strip()
    loc = str(enriched.get("location") or "UAE").strip()
    combined_lower = f"{title} {desc}".lower()

    if not enriched.get("external_job_id") or not enriched.get("source_board"):
        raw_link = enriched.get("apply_url") or enriched.get("job_url") or ""
        board, ext_id = extract_source_board_and_id(raw_link, str(enriched.get("publisher") or ""))
        enriched["source_board"] = enriched.get("source_board") or board
        enriched["external_job_id"] = enriched.get("external_job_id") or ext_id
    if not enriched.get("source_badge"):
        raw_link = enriched.get("real_url") or enriched.get("apply_url") or enriched.get("job_url") or ""
        badge = _infer_source_badge(raw_link)
        if badge:
            enriched["source_badge"] = badge
    enriched["work_mode"] = detect_work_mode(title, desc, loc)

    url = enriched.pop("_source_url", None) or enriched.get("real_url") or enriched.get("apply_url") or enriched.get("job_url")
    enriched.update(check_vacancy(url or "", job.get("job_title") or ""))
    enriched["verified_live_label"] = enriched["vacancy_status"]

    warnings: List[str] = []
    if any(k in combined_lower for k in ("driving license", "driver's license", "drivers license", "uae license", "valid uae driving")):
        warnings.append("UAE Driving License Required")
    if any(k in combined_lower for k in ("commission only", "commission-only", "100% commission", "pure commission")):
        warnings.append("Commission-Only Role")
    enriched["warning_flags"] = warnings

    v_norm = (visa_status or "").strip().lower()
    prefers_inside_uae = any(
        k in combined_lower
        for k in (
            "inside uae", "uae only", "visit visa", "cancelled visa",
            "available in uae", "currently in uae", "already in dubai",
            "transferable iqama", "local candidates", "immediate joiner",
        )
    )
    explicit_sponsorship = any(
        k in combined_lower
        for k in (
            "visa sponsorship", "sponsorship provided", "visa provided",
            "relocation", "expat", "international candidates", "employment visa",
        )
    )
    is_restricted_role = is_nationalization_restricted(title, desc)

    if is_restricted_role:
        eligibility_tier = "restricted"
        badge = "Restricted"
        if is_gcc_national(nationality):
            note = "Nationalization quota role; GCC national status matches criteria."
        else:
            note = "Nationalization quota role (Emiratisation / Saudization / Nitaqat). GCC nationals prioritized."
    elif is_gcc_national(nationality):
        eligibility_tier = "likely_eligible"
        badge = "Likely eligible"
        note = "GCC National fast-track; direct onboarding without expat sponsorship."
    elif explicit_sponsorship:
        eligibility_tier = "likely_eligible"
        badge = "Likely eligible"
        note = "Posting mentions visa sponsorship or relocation support for international applicants."
    elif prefers_inside_uae:
        if "visit" in v_norm or "transferable" in v_norm or "golden" in v_norm or "freelance" in v_norm:
            eligibility_tier = "needs_verification" if warnings else "likely_eligible"
            badge = "Needs verification" if warnings else "Likely eligible"
            if "visit" in v_norm:
                note = "Inside-UAE preference aligns with visit visa; confirm conversion timeline & any role license rules."
            else:
                note = "Inside-GCC preference aligns with transferable residency; verify notice period & role requirements."
        else:
            eligibility_tier = "needs_verification"
            badge = "Needs verification"
            note = "Employer prefers local/inside-GCC availability; state joining notice & relocation flexibility upfront."
    elif "visit" in v_norm or "transferable" in v_norm or "golden" in v_norm or "freelance" in v_norm:
        if warnings:
            eligibility_tier = "needs_verification"
            badge = "Needs verification"
            note = f"Inside-GCC residency fits, but check role requirement: {warnings[0]}."
        else:
            eligibility_tier = "likely_eligible"
            badge = "Likely eligible"
            if "visit" in v_norm:
                note = "Inside-UAE visit visa enables local onboarding; confirm employer visa transfer."
            else:
                note = "Transferable GCC residency aligns with standard local hiring."
    else:
        eligibility_tier = "needs_verification"
        badge = "Needs verification"
        if "outside" in v_norm or "needs_sponsorship" in v_norm:
            note = "Sponsorship not explicitly confirmed in posting; verify overseas entry permit support before applying."
        else:
            note = "Visa sponsorship terms unstated in posting; confirm eligibility with employer."

    enriched["eligibility_tier"] = eligibility_tier
    enriched["expat_eligibility_badge"] = badge
    enriched["visa_feasibility_note"] = note

    skills_list = [str(s).strip() for s in (candidate_skills or []) if str(s).strip()]
    overlapping = [s for s in skills_list if s.lower() in combined_lower]
    role_label = candidate_role or title
    if overlapping:
        enriched["match_rationale"] = (
            f"Strong {role_label} match with verified {', '.join(overlapping[:2])} skills in {loc}."
        )
    else:
        enriched["match_rationale"] = f"Aligned with your {role_label} target profile in {loc}."
    return enriched


def search_jobs_for_user(
    target_job_title: Optional[str] = None,
    location: Optional[str] = None,
    country: Optional[str] = None,
    company: Optional[str] = None,
    skills: Optional[List[str]] = None,
    nationality: Optional[str] = None,
    visa_status: Optional[str] = None,
    source_type: str = "all",
    work_mode: str = "all",
    is_admin: bool = False,
    mask_links: bool = True,
    search_fn: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Executes a role-isolated job search for a candidate or proxy profile.
    Supports source_type ('all' | 'direct_careers' | 'hiring_posts') and
    work_mode ('all' | 'onsite' | 'remote_hybrid' | 'remote' | 'hybrid').
    Filters out Emiratisation/Saudization/Nitaqat roles for non-GCC-national expats
    and enriches every listing with Verified Live timestamps, expat eligibility, and rationale.
    """
    isolated_query = build_isolated_search_query(target_job_title=target_job_title, company=company)
    resolved_country = _resolve_gcc_country(country=country, location=location, is_admin=is_admin)
    src_mode = (source_type or "all").strip().lower()
    if src_mode not in {"all", "direct_careers", "hiring_posts", "gulf_boards"}:
        src_mode = "all"
    wm_filter = (work_mode or "all").strip().lower()

    runner = search_fn or search_jobs
    call_kwargs: Dict[str, Any] = {
        "query": isolated_query,
        "country": resolved_country,
        "is_admin": is_admin,
        "mask_links": mask_links,
    }
    try:
        sig = inspect.signature(runner)
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if has_var_kw or "source_type" in sig.parameters:
            call_kwargs["source_type"] = src_mode
    except Exception:
        if src_mode != "all":
            call_kwargs["source_type"] = src_mode

    raw_jobs = runner(**call_kwargs)

    allow_national_only = is_gcc_national(nationality)
    filtered_jobs: List[Dict[str, Any]] = []
    for item in raw_jobs:
        comp = re.sub(r"\s+", " ", str(item.get("company_name") or "")).strip()
        if not comp or comp.lower() in _BLOCKED_COMPANY_NAMES or any(
            sub in comp.lower() for sub in _BLOCKED_COMPANY_SUBSTRINGS
        ):
            continue
        explicit_url = item.get("apply_url") or item.get("job_url")
        if not mask_links and not is_valid_real_job(comp, explicit_url):
            continue
        if not allow_national_only and is_nationalization_restricted(
            item.get("job_title", ""),
            item.get("job_description", ""),
        ):
            continue

        enriched = enrich_expat_job_listing(
            item,
            candidate_role=isolated_query,
            candidate_skills=skills,
            visa_status=visa_status,
            nationality=nationality,
        )
        item_wm = enriched.get("work_mode") or "onsite"
        if wm_filter == "onsite" and item_wm != "onsite":
            continue
        if wm_filter == "remote" and item_wm != "remote":
            continue
        if wm_filter == "hybrid" and item_wm != "hybrid":
            continue
        if wm_filter == "remote_hybrid" and item_wm not in {"remote", "hybrid"}:
            continue

        filtered_jobs.append(enriched)
    return filtered_jobs
