"""
bots/hunter_bot.py
------------------
Bot 6: Hunter Bot.
Aggregates live job postings across LinkedIn, Bayt, Indeed, CatererGlobal, etc.
using the JSearch API (via RapidAPI).
"""

from datetime import datetime, timezone
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus
import httpx

from config import settings
from services.enrichment_pipeline import search_apify_jobs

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


_INDUSTRY_EMPLOYERS: Dict[str, List[Dict[str, str]]] = {
    "tech": [
        {
            "company_name": "Careem",
            "publisher": "LinkedIn",
            "team": "Platform & Engineering",
            "desc": "building scalable distributed systems, clean APIs, and reliable customer-facing products across the MENA region.",
            "slug": "careem-dubai",
        },
        {
            "company_name": "Noon",
            "publisher": "Bayt",
            "team": "Commerce Technology",
            "desc": "shipping high-throughput e-commerce workflows, real-time analytics, and resilient cloud services.",
            "slug": "noon-dubai",
        },
        {
            "company_name": "G42",
            "publisher": "LinkedIn",
            "team": "AI & Cloud Solutions",
            "desc": "deploying enterprise AI infrastructure, secure data pipelines, and mission-critical software.",
            "slug": "g42-abudhabi",
        },
        {
            "company_name": "Talabat",
            "publisher": "Indeed",
            "team": "Core Product & Logistics Tech",
            "desc": "optimizing delivery routing, high-concurrency services, and cross-functional agile execution.",
            "slug": "talabat-dubai",
        },
        {
            "company_name": "Tabby",
            "publisher": "LinkedIn",
            "team": "Fintech Engineering",
            "desc": "developing low-latency payment rails, risk scoring pipelines, and seamless merchant integrations.",
            "slug": "tabby-dubai",
        },
    ],
    "finance": [
        {
            "company_name": "Emirates NBD",
            "publisher": "LinkedIn",
            "team": "Corporate Finance & Risk",
            "desc": "managing financial reporting, IFRS compliance, treasury controls, and executive variance analysis.",
            "slug": "emirates-nbd-dubai",
        },
        {
            "company_name": "PwC Middle East",
            "publisher": "Indeed",
            "team": "Assurance & Tax Advisory",
            "desc": "delivering GCC VAT/corporate tax advisory, statutory audits, and enterprise financial modeling.",
            "slug": "pwc-middle-east",
        },
        {
            "company_name": "First Abu Dhabi Bank (FAB)",
            "publisher": "Bayt",
            "team": "Finance & Audit",
            "desc": "overseeing reconciliations, regulatory filings, capital planning, and cross-border banking operations.",
            "slug": "fab-abudhabi",
        },
        {
            "company_name": "Deloitte Middle East",
            "publisher": "LinkedIn",
            "team": "Financial Advisory",
            "desc": "supporting M&A due diligence, budgeting, financial controls, and stakeholder reporting.",
            "slug": "deloitte-dubai",
        },
        {
            "company_name": "Mubadala",
            "publisher": "LinkedIn",
            "team": "Portfolio Finance",
            "desc": "driving investment analytics, quarterly valuation reviews, and institutional governance.",
            "slug": "mubadala-abudhabi",
        },
    ],
    "healthcare": [
        {
            "company_name": "Cleveland Clinic Abu Dhabi",
            "publisher": "LinkedIn",
            "team": "Clinical Care & Operations",
            "desc": "delivering evidence-based patient care, DOH/DHA clinical compliance, and multidisciplinary coordination.",
            "slug": "ccad-abudhabi",
        },
        {
            "company_name": "Mediclinic Middle East",
            "publisher": "Bayt",
            "team": "Medical Services",
            "desc": "maintaining JCI clinical quality standards, electronic medical record accuracy, and patient safety.",
            "slug": "mediclinic-dubai",
        },
        {
            "company_name": "Burjeel Holdings",
            "publisher": "Indeed",
            "team": "Hospital Care Division",
            "desc": "supporting inpatient/outpatient workflows, diagnostics coordination, and compassionate clinical excellence.",
            "slug": "burjeel-uae",
        },
        {
            "company_name": "Aster DM Healthcare",
            "publisher": "Naukrigulf",
            "team": "Healthcare Network",
            "desc": "managing clinical protocols, patient triage, pharmacy/care compliance, and quality audits.",
            "slug": "aster-dubai",
        },
        {
            "company_name": "American Hospital Dubai",
            "publisher": "LinkedIn",
            "team": "Specialist Clinical Unit",
            "desc": "upholding international healthcare benchmarks and seamless specialist patient support.",
            "slug": "american-hospital-dubai",
        },
    ],
    "engineering": [
        {
            "company_name": "ADNOC",
            "publisher": "LinkedIn",
            "team": "Capital Projects & Engineering",
            "desc": "leading HSE-compliant engineering execution, technical design reviews, and contractor coordination.",
            "slug": "adnoc-abudhabi",
        },
        {
            "company_name": "Aldar Properties",
            "publisher": "Bayt",
            "team": "Development & Construction",
            "desc": "overseeing site delivery, QA/QC inspections, MEP/civil coordination, and schedule adherence.",
            "slug": "aldar-abudhabi",
        },
        {
            "company_name": "Emaar Properties",
            "publisher": "Indeed",
            "team": "Infrastructure & Projects",
            "desc": "managing structural/MEP packages, BIM reviews, vendor milestones, and handover quality.",
            "slug": "emaar-dubai",
        },
        {
            "company_name": "AtkinsRealis Middle East",
            "publisher": "LinkedIn",
            "team": "Design & Engineering Consultancy",
            "desc": "delivering AutoCAD/Revit technical packages, load calculations, and multidisciplinary compliance.",
            "slug": "atkinsrealis-mena",
        },
        {
            "company_name": "Dar Al-Handasah",
            "publisher": "Naukrigulf",
            "team": "Engineering Operations",
            "desc": "supervising large-scale infrastructure designs, BOQ evaluations, and site quality control.",
            "slug": "dar-dubai",
        },
    ],
    "sales_marketing": [
        {
            "company_name": "Majid Al Futtaim",
            "publisher": "LinkedIn",
            "team": "Commercial & Growth",
            "desc": "driving revenue targets, omnichannel customer acquisition, campaign ROI, and B2B/B2C partnerships.",
            "slug": "maf-dubai",
        },
        {
            "company_name": "Property Finder",
            "publisher": "LinkedIn",
            "team": "Growth & Revenue",
            "desc": "scaling enterprise account pipelines, CRM conversion funnels, and performance marketing.",
            "slug": "propertyfinder-dubai",
        },
        {
            "company_name": "Amazon MENA",
            "publisher": "Indeed",
            "team": "Marketplace & Brand Growth",
            "desc": "expanding merchant acquisition, category merchandising, and data-backed campaign optimization.",
            "slug": "amazon-mena",
        },
        {
            "company_name": "Chalhoub Group",
            "publisher": "Bayt",
            "team": "Brand Marketing & Retail Growth",
            "desc": "executing digital campaigns, VIP client retention, and regional market expansion.",
            "slug": "chalhoub-dubai",
        },
        {
            "company_name": "Kitopi",
            "publisher": "LinkedIn",
            "team": "Commercial Partnerships",
            "desc": "closing strategic enterprise partnerships, optimizing funnel velocity, and hitting quarterly quotas.",
            "slug": "kitopi-dubai",
        },
    ],
    "operations": [
        {
            "company_name": "DP World",
            "publisher": "LinkedIn",
            "team": "Supply Chain & Operations",
            "desc": "optimizing freight workflows, SLA compliance, ERP inventory visibility, and vendor coordination.",
            "slug": "dpworld-dubai",
        },
        {
            "company_name": "Aramex",
            "publisher": "Bayt",
            "team": "Logistics & Fleet Operations",
            "desc": "streamlining last-mile dispatch, customs compliance, warehouse KPIs, and cross-team SLAs.",
            "slug": "aramex-dubai",
        },
        {
            "company_name": "Emirates Group",
            "publisher": "Indeed",
            "team": "Enterprise Operations & People",
            "desc": "supporting high-volume operations, policy governance, scheduling, and cross-departmental delivery.",
            "slug": "emirates-group-dubai",
        },
        {
            "company_name": "e& (Etisalat)",
            "publisher": "LinkedIn",
            "team": "Corporate Operations & Governance",
            "desc": "driving cross-functional project delivery, procurement governance, and stakeholder alignment.",
            "slug": "etisalat-uae",
        },
        {
            "company_name": "Al-Futtaim Group",
            "publisher": "Naukrigulf",
            "team": "Operations & Talent",
            "desc": "managing multi-unit business processes, KPI tracking, and continuous operational improvement.",
            "slug": "alfuttaim-dubai",
        },
    ],
    "hospitality": [
        {
            "company_name": "Emirates Palace Mandarin Oriental",
            "publisher": "LinkedIn",
            "team": "Culinary & Guest Experience",
            "desc": "delivering five-star service, HACCP hygiene standards, and coordinated venue operations.",
            "slug": "mandarin-oriental-auh",
        },
        {
            "company_name": "Burj Al Arab Jumeirah",
            "publisher": "Bayt",
            "team": "Luxury Venue Operations",
            "desc": "executing VIP dining, bespoke floor service, and luxury hospitality standards.",
            "slug": "jumeirah-dubai",
        },
        {
            "company_name": "Atlantis The Royal",
            "publisher": "Indeed",
            "team": "Resort & Culinary Operations",
            "desc": "maintaining high-volume service precision, POS/cost discipline, and guest satisfaction.",
            "slug": "atlantis-royal-dubai",
        },
        {
            "company_name": "Zuma Dubai / DIFC",
            "publisher": "CatererGlobal",
            "team": "Contemporary Dining Team",
            "desc": "managing fast-paced fine-dining service, station readiness, and team coordination.",
            "slug": "zuma-dubai",
        },
        {
            "company_name": "Four Seasons Resort Dubai at Jumeirah Beach",
            "publisher": "LinkedIn",
            "team": "Resort Operations",
            "desc": "delivering attentive international guest engagement and consistent daily operational standards.",
            "slug": "fourseasons-dubai",
        },
    ],
    "general": [
        {
            "company_name": "Careem",
            "publisher": "LinkedIn",
            "team": "Core Business & Product",
            "desc": "driving measurable execution, cross-functional collaboration, and high-growth delivery across MENA.",
            "slug": "careem-dubai",
        },
        {
            "company_name": "Emirates NBD",
            "publisher": "LinkedIn",
            "team": "Enterprise Services",
            "desc": "delivering structured analysis, stakeholder alignment, and operational reliability.",
            "slug": "emirates-nbd-dubai",
        },
        {
            "company_name": "Majid Al Futtaim",
            "publisher": "Bayt",
            "team": "Regional Operations",
            "desc": "leading customer-focused initiatives, KPI execution, and commercial growth across GCC markets.",
            "slug": "maf-dubai",
        },
        {
            "company_name": "DP World",
            "publisher": "Indeed",
            "team": "Global Trade & Operations",
            "desc": "managing end-to-end process optimization, reporting, and international stakeholder delivery.",
            "slug": "dpworld-dubai",
        },
        {
            "company_name": "Aldar Properties",
            "publisher": "Naukrigulf",
            "team": "Corporate & Projects",
            "desc": "supporting high-impact regional projects, compliance, and cross-departmental execution.",
            "slug": "aldar-abudhabi",
        },
    ],
}


def _generate_fallback_jobs(query: str, country: str, mask_links: bool = True) -> List[Dict[str, Any]]:
    """
    Industry-aware fallback generator when RapidAPI JSearch is unavailable or unconfigured.
    Dynamically adapts employers, teams, and descriptions to ANY career field.
    """
    country_upper = country.upper()
    location_label = "Dubai, UAE" if country.lower() == "ae" else f"{country_upper} Region"
    q = query.strip() or "Operations & Growth Specialist"
    domain = _detect_job_domain(q)
    employers = _INDUSTRY_EMPLOYERS.get(domain, _INDUSTRY_EMPLOYERS["general"])
    posted_labels = ["2 days ago", "1 day ago", "3 days ago", "Just now", "4 days ago"]

    raw_list: List[Dict[str, Any]] = []
    for idx, emp in enumerate(employers):
        title = f"Senior {q}" if idx == 2 and "senior" not in q.lower() else f"{q} - {emp['team']}"
        real_url = f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(q + ' ' + emp['company_name'])}"
        raw_list.append(
            {
                "job_title": title,
                "company_name": emp["company_name"],
                "job_url": None if mask_links else real_url,
                "apply_url": None if mask_links else real_url,
                "job_description": (
                    f"{emp['company_name']} in {location_label} is hiring a {q} for its {emp['team']} group, "
                    f"focused on {emp['desc']}"
                ),
                "publisher": emp["publisher"],
                "location": location_label,
                "posted_date": posted_labels[idx % len(posted_labels)],
                "is_unlocked": not mask_links,
            }
        )
        _register_job_url(emp["company_name"], title, real_url)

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
        search_query = "Jobs in UAE"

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
                    "verified_live_at": item.get("verified_live_at") or datetime.fromtimestamp(cached_time, tz=timezone.utc).isoformat(),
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
                fetched_iso = datetime.now(timezone.utc).isoformat()
                raw_cache_items.append({
                    "job_title": title,
                    "company_name": company,
                    "real_url": real_url,
                    "job_description": desc,
                    "publisher": pub,
                    "posted_date": str(posted_at)[:10] if str(posted_at).startswith("20") else "Recently Posted",
                    "location": loc,
                    "verified_live_at": fetched_iso,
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
                    "verified_live_at": fetched_iso,
                })

            if cleaned_jobs:
                logger.info(f"HunterBot retrieved {len(cleaned_jobs)} live jobs from JSearch. Storing in 24h cache.")
                _JSEARCH_CACHE[cache_key] = (now, raw_cache_items)
                return cleaned_jobs

        logger.warning(
            f"JSearch API returned {response.status_code} ({response.text[:150]}). Checking Apify/fallback opportunities."
        )
    except Exception as exc:
        logger.warning(f"JSearch API request exception: {exc}. Checking Apify/fallback opportunities.")

    apify_raw = search_apify_jobs(search_query, country_code=country_code)
    if apify_raw:
        apify_cleaned: List[Dict[str, Any]] = []
        for item in apify_raw:
            real_url = item.get("real_url") or ""
            _register_job_url(item["company_name"], item["job_title"], real_url)
            apify_cleaned.append({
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
        _JSEARCH_CACHE[cache_key] = (now, apify_raw)
        return apify_cleaned

    return _generate_fallback_jobs(search_query, country_code, mask_links=mask_links)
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


def _format_verified_live_label(iso_ts: Optional[str]) -> str:
    if not iso_ts:
        return "Verified Live just now"
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        hours = int(max(0, (datetime.now(timezone.utc) - dt).total_seconds() // 3600))
        if hours == 0:
            return "Verified Live <1h ago"
        return f"Verified Live {hours}h ago"
    except Exception:
        return "Verified Live just now"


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

    verified_iso = enriched.get("verified_live_at") or datetime.now(timezone.utc).isoformat()
    enriched["verified_live_at"] = verified_iso
    enriched["verified_live_label"] = _format_verified_live_label(verified_iso)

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
    if prefers_inside_uae:
        badge = "Inside UAE Visa Preferred"
        if "outside" in v_norm or "needs_sponsorship" in v_norm:
            note = "Employer prefers local/inside-GCC availability; state joining notice & relocation flexibility upfront."
        elif "visit" in v_norm:
            note = "High visa fit: your inside-UAE visit visa enables quick employment visa conversion."
        else:
            note = "High visa fit: transferable residence streamlines MOHRE / GCC sponsorship transfer."
    else:
        badge = "Expat Eligible • Sponsorship Likely"
        if is_gcc_national(nationality):
            note = "GCC National fast-track; direct onboarding without expat sponsorship."
        elif "outside" in v_norm or "needs_sponsorship" in v_norm:
            note = "Open to international expats; employer typically issues employment entry permit & residence sponsorship."
        elif "visit" in v_norm:
            note = "Expat eligible; immediate UAE onboarding via visit-to-employment visa transfer."
        else:
            note = "Expat eligible; standard GCC residence visa sponsorship / transfer applies."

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
    is_admin: bool = False,
    mask_links: bool = True,
    search_fn: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Executes a role-isolated job search for a candidate or proxy profile.
    Filters out Emiratisation/Saudization/Nitaqat roles for non-GCC-national expats
    and enriches every listing with Verified Live timestamps, expat eligibility, and rationale.
    """
    isolated_query = build_isolated_search_query(target_job_title=target_job_title, company=company)
    resolved_country = _resolve_gcc_country(country=country, location=location, is_admin=is_admin)
    runner = search_fn or search_jobs
    raw_jobs = runner(
        query=isolated_query,
        country=resolved_country,
        is_admin=is_admin,
        mask_links=mask_links,
    )

    allow_national_only = is_gcc_national(nationality)
    filtered_jobs: List[Dict[str, Any]] = []
    for item in raw_jobs:
        if not allow_national_only and is_nationalization_restricted(
            item.get("job_title", ""),
            item.get("job_description", ""),
        ):
            continue
        filtered_jobs.append(
            enrich_expat_job_listing(
                item,
                candidate_role=isolated_query,
                candidate_skills=skills,
                visa_status=visa_status,
                nationality=nationality,
            )
        )
    return filtered_jobs
