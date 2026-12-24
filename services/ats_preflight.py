"""
services/ats_preflight.py
-------------------------
Production-locked 8-Rule Pre-Flight Audit, OOM Guardrails, OCR Rescue,
Allowlist Spacing Fixer, Immutable Entity Lock (Rule 7), Seeded Spellcheck Gate,
Chronology & Overlapping Present Audit, GCC Contact Check (Rule 6),
Career-Track Alignment / Link Filtering / Education Reframing (Rule 1),
and Non-Blocking Metrics HITL Builder (Rule 5).
"""

from __future__ import annotations

from datetime import date, datetime
import io
import logging
import re
from typing import Any, Iterable, Optional

from dateutil import parser as dateutil_parser
from dateutil.relativedelta import relativedelta
import docx
from fastapi import HTTPException, status
from google import genai
from google.genai import types as genai_types
try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None
import pypdf
from spellchecker import SpellChecker

from config import settings
from services.cv_normalizer import (
    clean_bullets,
    is_internal_platform_email,
    is_placeholder_text,
    normalize_date_token,
    normalize_duration_range,
    normalize_resume_text,
    strip_placeholders,
    strip_white_label_artifacts,
)

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB hard boundary
MAX_PAGE_COUNT = 10
MIN_WORDS_PER_PAGE_FOR_PARSEABLE = 50

# Protected spacing allowlist (Rule 2)
SPACING_ALLOWLIST: tuple[str, ...] = (
    "P&L",
    "R&D",
    "H&M",
    "AT&T",
    "UI/UX",
    "CI/CD",
    "B2B/B2C",
    "24/7",
    "UAE/GCC",
    "Q&A",
    "F&B",
    "M&A",
    "S&P",
)

# Domain acronyms & standard CV tokens seeded into SpellChecker (Rule 7)
DOMAIN_ACRONYM_SEED: tuple[str, ...] = (
    "POS", "BCA", "KPI", "KPIs", "CSAT", "ATS", "CRM", "UAE", "GCC", "PDF", "DOCX",
    "SQL", "API", "APIs", "HR", "HRIS", "B2B", "B2C", "UI", "UX", "CI", "CD",
    "ERP", "SAP", "SKU", "SKUs", "FIFO", "VAT", "IFRS", "MEP", "HSE", "HACCP",
    "ISO", "ROI", "SLA", "SLAs", "SOP", "SOPs", "SaaS", "AI", "ML", "IT", "DBA",
    "QA", "QC", "AED", "SAR", "QAR", "OMR", "KWD", "BHD", "USD", "EUR", "GBP",
    "LLC", "PVT", "LTD", "INC", "MNC", "FMCG", "PRO", "DHA", "MOH", "HAAD",
    "HTML", "CSS", "FastAPI", "PostgreSQL", "Pytest", "Next.js", "TypeScript",
    "JavaScript", "GitHub", "LinkedIn", "Excel", "PowerBI", "Tableau", "Shopify",
    "Oracle", "Tally", "Zoho", "QuickBooks", "Salesforce", "HubSpot", "Odoo",
    "Micros", "Opera", "Relocation", "Multitasking", "Onboarding", "Replenishment",
    "Checkout", "Cashiering", "Merchandising", "Stocktaking", "Hypermarket",
    "Retail", "Coursework", "Deliverables", "Stakeholder", "Stakeholders",
    "Workflow", "Workflows", "Restocking", "Upselling", "Metrics", "Analytics",
    "Present", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Sept", "Oct", "Nov", "Dec", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun",
)

_GCC_PHONE_PREFIXES: tuple[str, ...] = (
    "+971", "00971", "971",
    "+966", "00966", "966",
    "+974", "00974", "974",
    "+968", "00968", "968",
    "+965", "00965", "965",
    "+973", "00973", "973",
)

_GCC_LOCATION_TOKENS: tuple[str, ...] = (
    "uae", "united arab emirates", "dubai", "abu dhabi", "sharjah", "ajman",
    "ras al khaimah", "fujairah", "umm al quwain", "al ain",
    "saudi arabia", "ksa", "riyadh", "jeddah", "dammam", "khobar", "al khobar", "neom",
    "qatar", "doha", "lusail",
    "oman", "muscat", "salalah", "sohar",
    "kuwait", "kuwait city", "salmiya", "hawalli",
    "bahrain", "manama", "muharraq",
    "gcc",
)

_PROTECTED_URL_EMAIL_DATE_RE = re.compile(
    r"(?i)(?:https?://\S+|(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?|[a-z0-9_.+-]+@[a-z0-9-]+\.[a-z0-9-.]+|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2}/\d{4}\b)"
)

_DATE_RANGE_LINE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s*(?:19|20)\d{2}|\d{1,2}/(?:19|20)\d{2}|(?:19|20)\d{2}-\d{1,2}|(?:19|20)\d{2})\s*(?:-|–|—|\bto\b)\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s*(?:19|20)\d{2}|\d{1,2}/(?:19|20)\d{2}|(?:19|20)\d{2}-\d{1,2}|(?:19|20)\d{2}|Present|Current|Now)",
    re.IGNORECASE,
)

_METRIC_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\b(?:AED|USD|SAR|QAR|OMR|KWD|BHD|INR|\$|€|£)\s*\d+(?:[.,]\d+)?[kKmM]?\b|\b\d+(?:,\d{3})+\+?|\b\d+\+?(?:\s+[A-Za-z]+){0,2}\s+(?:customers|guests|clients|orders|transactions|items|skus|stores|outlets|staff|team|members|reports|invoices|tickets|projects|hours|days|months|years|tables|covers)\b)",
    re.IGNORECASE,
)

_TRACK_SIGNALS: dict[str, tuple[str, ...]] = {
    "retail_operations": (
        "retail", "store", "billing", "cashier", "pos", "inventory", "stock",
        "merchandising", "checkout", "hypermarket", "supermarket", "sales associate",
        "customer service", "floor", "warehouse", "storekeeper",
    ),
    "tech_software": (
        "software", "developer", "python", "javascript", "typescript", "react",
        "next.js", "fastapi", "django", "backend", "frontend", "full stack",
        "github", "git", "devops", "docker", "kubernetes", "sql", "api",
        "programmer", "coding", "web developer", "engineer",
    ),
    "finance_accounting": (
        "accountant", "accounting", "audit", "ifrs", "vat", "reconciliation",
        "ledger", "payroll", "tax", "financial", "tally", "quickbooks", "payable",
        "receivable", "bookkeeping",
    ),
    "hospitality": (
        "chef", "kitchen", "hospitality", "hotel", "f&b", "banquet", "culinary",
        "haccp", "commis", "sous", "guest relations", "housekeeping", "steward",
    ),
    "sales_marketing": (
        "b2b", "sales", "business development", "account executive", "lead generation",
        "crm", "pipeline", "quota", "marketing", "seo", "campaign", "growth",
    ),
}

_TRACK_LABELS: dict[str, str] = {
    "retail_operations": "Retail, Billing & Store Operations",
    "tech_software": "Software & IT Development",
    "finance_accounting": "Finance & Accounting",
    "hospitality": "Hospitality & F&B",
    "sales_marketing": "Sales & Business Development",
}

_TRACK_SUGGESTED_SKILLS: dict[str, list[str]] = {
    "retail_operations": [
        "POS Billing", "Cash Reconciliation", "Inventory & Stock Control",
        "Customer Service (CSAT)", "Merchandising", "Loss Prevention",
        "Barcode & SKU Management", "Daily Sales Reporting",
    ],
    "tech_software": [
        "Python", "SQL", "REST APIs", "Git & Version Control",
        "FastAPI", "TypeScript", "Automated Testing", "Docker",
    ],
    "finance_accounting": [
        "VAT Compliance", "Bank Reconciliation", "Accounts Payable/Receivable",
        "Financial Reporting", "Tally / ERP", "Payroll Processing",
        "Audit Preparation", "Excel Modeling",
    ],
    "hospitality": [
        "HACCP & Food Safety", "Guest Satisfaction (CSAT)", "Inventory & FIFO",
        "Shift Supervision", "Cost Control", "Banquet Operations",
    ],
    "sales_marketing": [
        "B2B Lead Generation", "CRM Management", "Client Retention",
        "Pipeline Forecasting", "Account Negotiation", "KPI Reporting",
    ],
}

_TECH_LINK_RE = re.compile(
    r"(?i)\b(?:github\.com|gitlab\.com|bitbucket\.org|codepen\.io|vercel\.app|netlify\.app|replit\.com|leetcode\.com|hackerrank\.com)\b"
)
_TECH_LINKEDIN_SLUG_RE = re.compile(
    r"(?i)(?:developer|dev|coder|programmer|swe|software|frontend|backend|fullstack|tech|python|js)"
)

RELOCATION_TAG_TEXT = "Open to Immediate Relocation to UAE / GCC"


# ==============================================================================
# A. UPLOAD & RENDER OOM GUARDRAILS + MULTI-COLUMN FLATTEN + RULE 3 OCR RESCUE
# ==============================================================================

def _group_words_to_lines(words: list[dict[str, Any]], y_tol: float = 3.5) -> list[str]:
    if not words:
        return []
    ordered = sorted(words, key=lambda w: (float(w.get("top", 0.0)), float(w.get("x0", 0.0))))
    lines: list[list[dict[str, Any]]] = []
    current_top: Optional[float] = None
    for w in ordered:
        top = float(w.get("top", 0.0))
        if current_top is None or abs(top - current_top) > y_tol:
            lines.append([w])
            current_top = top
        else:
            lines[-1].append(w)

    out: list[str] = []
    for line_words in lines:
        line_words.sort(key=lambda w: float(w.get("x0", 0.0)))
        joined = " ".join(str(w.get("text", "")).strip() for w in line_words if str(w.get("text", "")).strip())
        if joined:
            out.append(joined)
    return out


def _detect_column_splits(words: list[dict[str, Any]], page_width: float) -> list[float]:
    """Detects 1 or more vertical column gutters in a PDF page using bounding-box coverage."""
    if len(words) < 12 or page_width <= 0:
        return []

    splits: list[float] = []
    # Check left/middle/right bands to support 2-column and 3-column layouts
    band_start = 0.22 * page_width
    band_end = 0.78 * page_width
    step = max(3.0, page_width / 150.0)
    candidates: list[tuple[int, int, float]] = []

    x = band_start
    while x <= band_end:
        crossing = 0
        left_count = 0
        right_count = 0
        left_ys: set[int] = set()
        right_ys: set[int] = set()
        for w in words:
            x0 = float(w.get("x0", 0.0))
            x1 = float(w.get("x1", 0.0))
            y_bucket = round(float(w.get("top", 0.0)) / 8.0)
            if x0 < x - 1.5 and x1 > x + 1.5:
                crossing += 1
            elif x1 <= x + 1.5:
                left_count += 1
                left_ys.add(y_bucket)
            else:
                right_count += 1
                right_ys.add(y_bucket)

        min_needed = max(6, int(0.12 * len(words)))
        max_crossing = max(2, int(0.03 * len(words)))
        if (
            crossing <= max_crossing
            and left_count >= min_needed
            and right_count >= min_needed
            and len(left_ys & right_ys) >= 4
        ):
            candidates.append((crossing, -min(left_count, right_count), x))
        x += step

    if not candidates:
        return []

    candidates.sort()
    primary = candidates[0][2]
    splits.append(primary)
    # Check if a well-separated second gutter exists (3-column CV)
    for _, _, cand_x in candidates:
        if abs(cand_x - primary) >= 0.20 * page_width:
            splits.append(cand_x)
            break
    return sorted(splits)


def _extract_pdf_flattened(file_bytes: bytes) -> tuple[str, int]:
    """Extracts PDF text flattening multi-column layouts via top-to-bottom, left-to-right bounding boxes."""
    page_count = 0
    if pdfplumber is not None:
        try:
            page_chunks: list[str] = []
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                page_count = len(pdf.pages)
                if page_count > MAX_PAGE_COUNT:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"CV exceeds maximum allowed page limit ({page_count} pages > {MAX_PAGE_COUNT} pages).",
                    )
                for page in pdf.pages:
                    words = page.extract_words(x_tolerance=2, y_tolerance=3, keep_blank_chars=False) or []
                    if not words:
                        txt = (page.extract_text() or "").strip()
                        if txt:
                            page_chunks.append(txt)
                        continue

                    pw = float(page.width or 0.0)
                    ph = float(page.height or 0.0)
                    splits = _detect_column_splits(words, pw)
                    if not splits:
                        page_chunks.append("\n".join(_group_words_to_lines(words)))
                        continue

                    # Separate top full-width header crossing the gutter
                    first_split = splits[0]
                    crossing_tops = [
                        float(w.get("bottom", w.get("top", 0.0)))
                        for w in words
                        if float(w.get("x0", 0.0)) < first_split - 1.5
                        and float(w.get("x1", 0.0)) > first_split + 1.5
                        and float(w.get("top", 0.0)) < ph * 0.25
                    ]
                    body_top = max(crossing_tops) + 1.0 if crossing_tops else 0.0

                    parts: list[str] = []
                    if body_top > 0.0:
                        hdr_words = [w for w in words if float(w.get("top", 0.0)) < body_top]
                        hdr_lines = _group_words_to_lines(hdr_words)
                        if hdr_lines:
                            parts.append("\n".join(hdr_lines))

                    bounds = [0.0, *splits, pw]
                    for idx in range(len(bounds) - 1):
                        x_left, x_right = bounds[idx], bounds[idx + 1]
                        col_words = [
                            w for w in words
                            if float(w.get("top", 0.0)) >= body_top
                            and float(w.get("x0", 0.0)) >= x_left - 1.5
                            and float(w.get("x1", 0.0)) <= x_right + 1.5
                        ]
                        col_lines = _group_words_to_lines(col_words)
                        if col_lines:
                            parts.append("\n".join(col_lines))
                    if parts:
                        page_chunks.append("\n".join(parts))

            return "\n\n".join(c for c in page_chunks if c.strip()).strip(), max(1, page_count)
        except HTTPException:
            raise
        except Exception as exc:
            logger.debug(f"pdfplumber extraction fallback triggered: {exc}")

    # pypdf fallback
    try:
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        page_count = len(reader.pages)
        if page_count > MAX_PAGE_COUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"CV exceeds maximum allowed page limit ({page_count} pages > {MAX_PAGE_COUNT} pages).",
            )
        pages_text: list[str] = []
        for p in reader.pages:
            try:
                txt = p.extract_text(extraction_mode="layout")
            except TypeError:
                txt = p.extract_text()
            if txt and txt.strip():
                pages_text.append(txt)
        return "\n".join(pages_text).strip(), max(1, page_count)
    except HTTPException:
        raise
    except Exception as exc:
        logger.debug(f"pypdf extraction failed: {exc}")
        return "", max(1, page_count)


def _run_ocr_rescue(file_bytes: bytes, filename: str) -> str:
    """
    Rule 3 OCR / Multimodal Vision rescue for Canva or image-only PDFs (< 50 words/page).
    Uses Gemini multimodal when a real GEMINI_API_KEY is configured, with pytesseract fallback if installed.
    """
    api_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
    if api_key and not api_key.startswith(("AIzaSy_mock", "AIzaSyFake", "test_")):
        try:
            client = genai.Client(api_key=api_key)
            mime = "application/pdf" if filename.lower().endswith(".pdf") or file_bytes.startswith(b"%PDF") else "image/png"
            part = genai_types.Part.from_bytes(data=file_bytes, mime_type=mime)
            prompt = (
                "Extract ALL text from this resume document verbatim in single-column top-to-bottom, "
                "left-to-right reading order. Preserve exact names, phone numbers, emails, companies, "
                "schools, dates, skills, and bullet points. Output plain text only."
            )
            for model_name in ("gemini-2.5-flash", "gemini-3.5-flash", "gemini-flash-lite-latest"):
                try:
                    resp = client.models.generate_content(model=model_name, contents=[part, prompt])
                    if resp.text and len(resp.text.strip()) >= 20:
                        return resp.text.strip()
                except Exception:
                    continue
        except Exception as exc:
            logger.debug(f"Gemini multimodal OCR rescue unavailable: {exc}")

    # Optional local pytesseract + pdfplumber image fallback
    try:
        import pytesseract  # type: ignore
        if pdfplumber is not None and (filename.lower().endswith(".pdf") or file_bytes.startswith(b"%PDF")):
            chunks: list[str] = []
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages[:MAX_PAGE_COUNT]:
                    img = page.to_image(resolution=150).original
                    txt = pytesseract.image_to_string(img)
                    if txt and txt.strip():
                        chunks.append(txt.strip())
            if chunks:
                return "\n\n".join(chunks)
    except Exception:
        pass

    return ""


def extract_and_guard_document(file_bytes: bytes, filename: str = "cv.pdf") -> dict[str, Any]:
    """
    Enforces hard file-size (<= 10MB -> HTTP 413) and page cap (<= 10 pages),
    extracts flattened text, and triggers Rule 3 OCR rescue when < 50 words/page.
    """
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty. Please upload a valid PDF, DOCX, or TXT CV.",
        )
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file exceeds the 10 MB limit ({len(file_bytes) / (1024 * 1024):.1f} MB).",
        )

    fname_low = (filename or "cv.pdf").lower().strip()
    is_pdf = fname_low.endswith(".pdf") or file_bytes.startswith(b"%PDF")
    is_docx = fname_low.endswith(".docx") or file_bytes.startswith(b"PK\x03\x04")

    raw_text = ""
    page_count = 1
    ocr_rescued = False
    ats_invisible_initial = False

    if is_pdf:
        raw_text, page_count = _extract_pdf_flattened(file_bytes)
    elif is_docx:
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
            paras = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_txt:
                        paras.append(row_txt)
            raw_text = "\n".join(paras).strip()
            # Estimate DOCX page count (~450 words/page or explicit page breaks)
            explicit_breaks = sum(
                1 for p in doc.paragraphs
                for run in p.runs
                if getattr(run._element, "xml", "") and 'w:type="page"' in run._element.xml
            )
            word_est_pages = max(1, (len(raw_text.split()) + 449) // 450) if raw_text else 1
            page_count = max(1 + explicit_breaks, word_est_pages)
            if page_count > MAX_PAGE_COUNT:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"CV exceeds maximum allowed page limit ({page_count} pages > {MAX_PAGE_COUNT} pages).",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not read DOCX file: {exc}",
            )
    else:
        try:
            raw_text = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raw_text = file_bytes.decode("latin-1", errors="ignore")
        page_count = max(1, (len(raw_text.split()) + 449) // 450)
        if page_count > MAX_PAGE_COUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"CV exceeds maximum allowed page limit ({page_count} pages > {MAX_PAGE_COUNT} pages).",
            )

    word_count = len(re.findall(r"\S+", raw_text or ""))
    words_per_page = int(word_count // max(1, page_count))

    # Rule 3: Canva / Image-Only PDF OCR Rescue
    if is_pdf and words_per_page < MIN_WORDS_PER_PAGE_FOR_PARSEABLE:
        ats_invisible_initial = True
        rescued = _run_ocr_rescue(file_bytes, filename)
        if rescued and len(rescued.split()) > word_count:
            raw_text = rescued
            ocr_rescued = True

    return {
        "raw_text": raw_text.strip(),
        "page_count": page_count,
        "words_per_page": words_per_page,
        "ats_invisible_initial": ats_invisible_initial,
        "ocr_rescued": ocr_rescued,
    }


# ==============================================================================
# B. RULE 2: ALLOWLIST-AWARE SPACING & SYNTAX AUTO-FIXER
# ==============================================================================

def fix_allowlist_spacing(text: str) -> str:
    """
    Fixes missing spaces around '&', '(', ')', and '/' in prose and skills
    while protecting URLs, emails, numeric dates, and the protected allowlist
    (P&L, R&D, H&M, AT&T, UI/UX, CI/CD, B2B/B2C, 24/7, UAE/GCC).
    """
    if not text:
        return ""

    s = str(text)
    protected: list[str] = []

    def _protect(val: str) -> str:
        idx = len(protected)
        protected.append(val)
        return f"@@ALLOWTOK{idx}@@"

    # 1. Protect URLs, emails, and slash-dates first
    s = _PROTECTED_URL_EMAIL_DATE_RE.sub(lambda m: _protect(m.group(0)), s)

    # 2. Protect allowlisted compound tokens (case-insensitive)
    allow_pattern = re.compile(
        r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(tok) for tok in SPACING_ALLOWLIST) + r")(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    s = allow_pattern.sub(lambda m: _protect(m.group(0)), s)

    # 3. Fix missing spaces around '&' (e.g. 'Billing& Store' or 'Billing&Store')
    s = re.sub(r"(\S)&(\S)", r"\1 & \2", s)
    s = re.sub(r"(\S)&(\s)", r"\1 &\2", s)
    s = re.sub(r"(\s)&(\S)", r"\1& \2", s)

    # 4. Fix missing space before '(' and after ')' (e.g. 'Applications(BCA)' -> 'Applications (BCA)')
    s = re.sub(r"([A-Za-z0-9.,;:])\(", r"\1 (", s)
    s = re.sub(r"\)([A-Za-z0-9])", r") \1", s)

    # 5. Fix missing spaces around '/' for word/word pairs (e.g. 'Sales/Marketing' -> 'Sales / Marketing')
    s = re.sub(r"([A-Za-z]{2,})/([A-Za-z]{2,})", r"\1 / \2", s)

    # Collapse duplicate horizontal spaces without touching newlines
    s = re.sub(r"[ \t]{2,}", " ", s)

    for idx, tok in enumerate(protected):
        s = s.replace(f"@@ALLOWTOK{idx}@@", tok)

    return s.strip()


def normalize_display_url(url: Optional[str]) -> str:
    """Strips protocol and 'www.' from display URLs while keeping path clean."""
    val = str(url or "").strip()
    if not val:
        return ""
    val = re.sub(r"^https?://(?:www\.)?", "", val, flags=re.IGNORECASE)
    val = re.sub(r"^www\.", "", val, flags=re.IGNORECASE)
    return val.rstrip("/")


def format_phone_clean(phone: Optional[str]) -> str:
    """Formats a phone number cleanly preserving leading '+' and readable grouping."""
    raw = str(phone or "").strip()
    if not raw:
        return ""
    if raw.startswith("00") and raw[2:].replace(" ", "").replace("-", "").isdigit():
        raw = "+" + raw[2:]
    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 7:
        return raw
    if has_plus or len(digits) > 10:
        if digits.startswith(("971", "966", "974", "968", "965", "973")) and len(digits) >= 11:
            cc, rest = digits[:3], digits[3:]
            if len(rest) == 9:
                return f"+{cc} {rest[:2]} {rest[2:5]} {rest[5:]}"
            return f"+{cc} {rest}"
        if digits.startswith("91") and len(digits) == 12:
            return f"+91 {digits[2:7]} {digits[7:]}"
        return f"+{digits[:2]} {digits[2:]}" if len(digits) > 10 else f"+{digits}"
    return digits


def normalize_cv_dates(duration_or_start: str, end: str = "") -> str:
    """Normalizes date tokens/ranges to 'MMM YYYY – MMM YYYY' or 'MMM YYYY – Present'."""
    if end:
        s_tok = normalize_date_token(duration_or_start)
        e_tok = normalize_date_token(end)
        if s_tok and e_tok:
            return f"{s_tok} – {e_tok}"
        return s_tok or e_tok
    return normalize_duration_range(duration_or_start)


def find_spacing_violations(text: str) -> list[str]:
    """Detects any remaining allowlist-violating '&', '(', or '/' spacing issues."""
    if not text:
        return []
    s = _PROTECTED_URL_EMAIL_DATE_RE.sub(" ", text)
    allow_pattern = re.compile(
        r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(tok) for tok in SPACING_ALLOWLIST) + r")(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    s = allow_pattern.sub(" ", s)

    violations: list[str] = []
    for pat, label in (
        (r"\S&\S|\S&\s|\s&\S", "missing_space_around_ampersand"),
        (r"[A-Za-z0-9]\(|\)[A-Za-z0-9]", "missing_space_around_paren"),
        (r"[A-Za-z]{2,}/[A-Za-z]{2,}", "missing_space_around_slash"),
    ):
        for m in re.finditer(pat, s):
            violations.append(f"{label}: {m.group(0)!r}")
    return violations


# ==============================================================================
# C. RULE 7: IMMUTABLE ENTITY LOCK + SEEDED SPELLCHECK GATE
# ==============================================================================

def extract_locked_facts(parsed_cv: dict[str, Any], raw_text: str = "") -> dict[str, Any]:
    """
    Deterministically extracts immutable candidate facts from parsed CV / raw text.
    Never allows LLM rewrites to mutate these fields without explicit HITL user action.
    """
    first = str(parsed_cv.get("first_name") or "").strip()
    last = str(parsed_cv.get("last_name") or "").strip()
    full_name = f"{first} {last}".strip()
    if not full_name or full_name.lower() == "candidate":
        # Try first non-empty header line in raw_text
        for line in (raw_text or "").splitlines():
            cand = line.strip()
            if (
                cand
                and not cand.startswith(("#", "-", "*", "•"))
                and "@" not in cand
                and "http" not in cand.lower()
                and not re.search(r"\d{5,}", cand)
                and 2 <= len(cand.split()) <= 5
            ):
                full_name = cand.lstrip("# ").strip()
                break
    full_name = strip_white_label_artifacts(full_name or "Candidate").strip()

    email = str(parsed_cv.get("email") or "").strip()
    if not email and raw_text:
        m_email = re.search(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9-.]+", raw_text)
        if m_email:
            email = m_email.group(0)
    if is_internal_platform_email(email):
        email = ""

    phone = str(parsed_cv.get("phone") or "").strip()
    if not phone and raw_text:
        m_phone = re.search(r"(?:\+|00)?\d[\d\s\-]{7,16}\d", raw_text)
        if m_phone:
            phone = m_phone.group(0).strip()
    phone = format_phone_clean(phone)

    location = str(parsed_cv.get("current_location") or "").strip()
    if not location:
        city = str(parsed_cv.get("city") or "").strip()
        country = str(parsed_cv.get("country") or "").strip()
        location = ", ".join(p for p in (city, country) if p)

    work_items = parsed_cv.get("work_history") or parsed_cv.get("experience_json") or []
    company_names: list[str] = []
    seen_comp: set[str] = set()
    for w in work_items:
        if isinstance(w, dict):
            comp = str(w.get("company") or w.get("employer") or "").strip()
            if comp and not is_placeholder_text(comp) and comp.lower() not in seen_comp:
                seen_comp.add(comp.lower())
                company_names.append(comp)

    edu_items = parsed_cv.get("education_items") or parsed_cv.get("education_json") or []
    school_names: list[str] = []
    seen_sch: set[str] = set()
    for e in edu_items:
        if isinstance(e, dict):
            sch = str(e.get("institution") or e.get("school") or "").strip()
            if sch and not is_placeholder_text(sch) and sch.lower() not in seen_sch:
                seen_sch.add(sch.lower())
                school_names.append(sch)

    linkedin_url = str(parsed_cv.get("linkedin_url") or "").strip() or None
    portfolio_url = str(parsed_cv.get("portfolio_url") or "").strip() or None
    if not portfolio_url and raw_text:
        m_gh = re.search(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.-]+", raw_text, re.IGNORECASE)
        if m_gh:
            portfolio_url = m_gh.group(0)

    return {
        "full_name": full_name,
        "phone": phone,
        "email": email,
        "location": location,
        "company_names": company_names,
        "school_names": school_names,
        "linkedin_url": linkedin_url,
        "portfolio_url": portfolio_url,
        "visa_status": str(parsed_cv.get("visa_status") or "").strip() or None,
        "relocation_tag": None,
    }


def inject_locked_facts(cv_dict: dict[str, Any], locked_facts: dict[str, Any]) -> dict[str, Any]:
    """
    Re-injects immutable locked_facts directly in Python before rendering so
    names, phone, email, location, companies, and schools can NEVER be altered by LLMs.
    """
    out = dict(cv_dict or {})
    full_name = str(locked_facts.get("full_name") or "").strip()
    if full_name:
        parts = full_name.split(" ", 1)
        out["first_name"] = parts[0]
        out["last_name"] = parts[1] if len(parts) > 1 else ""
        out["full_name"] = full_name

    if locked_facts.get("phone") is not None:
        out["phone"] = str(locked_facts.get("phone") or "").strip()
    if locked_facts.get("email") is not None:
        out["email"] = str(locked_facts.get("email") or "").strip()
    if locked_facts.get("location") is not None:
        loc = str(locked_facts.get("location") or "").strip()
        reloc = str(locked_facts.get("relocation_tag") or "").strip()
        out["current_location"] = f"{loc} ({reloc})" if (loc and reloc and reloc not in loc) else (loc or reloc)

    # Enforce company_names verbatim onto corresponding work_history entries
    locked_companies = list(locked_facts.get("company_names") or [])
    work_items = list(out.get("work_history") or [])
    for idx, w in enumerate(work_items):
        if isinstance(w, dict) and idx < len(locked_companies) and locked_companies[idx]:
            w["company"] = locked_companies[idx]
    out["work_history"] = work_items

    # Enforce school_names verbatim onto corresponding education_items entries
    locked_schools = list(locked_facts.get("school_names") or [])
    edu_items = list(out.get("education_items") or [])
    for idx, e in enumerate(edu_items):
        if isinstance(e, dict) and idx < len(locked_schools) and locked_schools[idx]:
            e["institution"] = locked_schools[idx]
    out["education_items"] = edu_items

    return out


def build_seeded_spellchecker(locked_facts: dict[str, Any], extra_tokens: Optional[Iterable[str]] = None) -> SpellChecker:
    """
    Seeds SpellChecker with tokenized locked_facts (every word in names,
    companies, schools, cities) + domain acronyms BEFORE checking prose.
    """
    sc = SpellChecker()
    seed_words: list[str] = list(DOMAIN_ACRONYM_SEED)

    for field in ("full_name", "location", "email", "phone", "visa_status", "relocation_tag"):
        val = str(locked_facts.get(field) or "")
        seed_words.extend(re.findall(r"[A-Za-z]+", val))

    for list_field in ("company_names", "school_names"):
        for entry in locked_facts.get(list_field) or []:
            seed_words.extend(re.findall(r"[A-Za-z]+", str(entry or "")))

    for tok in SPACING_ALLOWLIST:
        seed_words.extend(re.findall(r"[A-Za-z]+", tok))

    if extra_tokens:
        for tok in extra_tokens:
            seed_words.extend(re.findall(r"[A-Za-z]+", str(tok or "")))

    # Add both original case and lowercase to SpellChecker frequency dictionary
    cleaned_seed = [w.lower() for w in seed_words if w and len(w) >= 2]
    if cleaned_seed:
        sc.word_frequency.load_words(cleaned_seed)
    return sc


def audit_and_fix_spelling(
    text: str,
    spellchecker: SpellChecker,
    auto_fix: bool = True,
) -> tuple[str, list[str]]:
    """
    Checks English prose against the seeded spellchecker while ignoring URLs,
    emails, all-caps acronyms, and hyphenated/alphanumeric codes.
    """
    if not text:
        return "", []

    protected: list[str] = []

    def _protect(m: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(m.group(0))
        return f"@@SPTOK{idx}@@"

    masked = _PROTECTED_URL_EMAIL_DATE_RE.sub(_protect, text)
    misspelled_found: list[str] = []

    def _check_word(m: re.Match[str]) -> str:
        word = m.group(0)
        # Skip short tokens, all-caps acronyms, camelCase tech names, or tokens containing digits
        if len(word) <= 2 or word.isupper() or any(ch.isdigit() for ch in word):
            return word
        if any(c.isupper() for c in word[1:]):  # e.g. FastAPI, PowerBI, GitHub
            return word
        low = word.lower()
        if low in spellchecker:
            return word
        if low.endswith("s") and len(low) > 3 and low[:-1] in spellchecker:
            return word
        if low.endswith("es") and len(low) > 4 and low[:-2] in spellchecker:
            return word
        if low.endswith("ies") and len(low) > 4 and (low[:-3] + "y") in spellchecker:
            return word
        if low.endswith(("ed", "ing")) and (low[:-2] in spellchecker or low[:-3] in spellchecker):
            return word
        if auto_fix:
            cand = spellchecker.correction(low)
            if cand and cand != low and " " not in cand:
                if word[0].isupper():
                    return cand.capitalize()
                return cand
        misspelled_found.append(word)
        return word

    fixed = re.sub(r"\b[A-Za-z]{3,}\b", _check_word, masked)
    for idx, tok in enumerate(protected):
        fixed = fixed.replace(f"@@SPTOK{idx}@@", tok)

    return fixed, list(dict.fromkeys(misspelled_found))


# ==============================================================================
# D. CHRONOLOGY & OVERLAPPING PRESENT CHECK (dateutil)
# ==============================================================================

def _parse_single_date_with_dateutil(raw: Any, is_end: bool = False) -> tuple[Optional[date], bool]:
    """Parses a CV date token via python-dateutil; returns (date_obj, is_present)."""
    val = str(raw or "").strip()
    if not val:
        return None, False
    if re.search(r"\b(present|current|now|till\s*date|ongoing)\b", val, re.IGNORECASE):
        return date.today().replace(day=1), True
    try:
        default_dt = datetime(2000, 12 if is_end else 1, 1)
        parsed = dateutil_parser.parse(val, default=default_dt, fuzzy=True)
        return parsed.date().replace(day=1), False
    except Exception:
        return None, False


def _extract_role_date_bounds(role: dict[str, Any]) -> tuple[Optional[date], Optional[date], bool]:
    start_raw = str(role.get("start_date") or "").strip()
    end_raw = str(role.get("end_date") or "").strip()
    duration = str(role.get("duration") or "").strip()
    is_current = bool(role.get("is_current"))

    if (not start_raw or not end_raw) and duration:
        m = _DATE_RANGE_LINE_RE.search(duration)
        if m:
            start_raw = start_raw or m.group(1)
            end_raw = end_raw or m.group(2)

    s_dt, _ = _parse_single_date_with_dateutil(start_raw, is_end=False)
    if is_current or re.search(r"\b(present|current|now)\b", end_raw or duration, re.IGNORECASE):
        e_dt, e_pres = date.today().replace(day=1), True
    else:
        e_dt, e_pres = _parse_single_date_with_dateutil(end_raw, is_end=True)

    return s_dt, e_dt, e_pres


def audit_chronology(work_history: list[dict[str, Any]], summary_text: str = "") -> dict[str, Any]:
    """
    Validates reverse-chronological order, future/inverted dates, >6m gaps,
    years-of-experience summary claim vs actual (>3 months mismatch),
    and overlapping Present roles (len(present_roles) > 1).
    """
    issues: list[dict[str, Any]] = []
    present_roles: list[dict[str, Any]] = []
    intervals: list[tuple[date, date, int]] = []
    today_month = date.today().replace(day=1)

    for idx, role in enumerate(work_history or []):
        if not isinstance(role, dict):
            continue
        title = str(role.get("job_title") or role.get("title") or f"Role {idx + 1}").strip()
        company = str(role.get("company") or role.get("employer") or "").strip()
        s_dt, e_dt, is_pres = _extract_role_date_bounds(role)

        if is_pres:
            present_roles.append({
                "index": idx,
                "job_title": title,
                "company": company,
                "start_date": role.get("start_date") or "",
                "duration": role.get("duration") or "",
            })

        if s_dt and s_dt > today_month:
            issues.append({
                "id": f"chronology_future_start_{idx}",
                "rule": "Chronology",
                "severity": "critical",
                "title": "Future start date detected",
                "detail": f"{title} at {company or 'employer'} has a future start date ({s_dt.strftime('%b %Y')}).",
                "auto_fixed": False,
                "fix_action_id": "resolve_present_overlap",
            })

        if not is_pres and e_dt and e_dt > today_month:
            issues.append({
                "id": f"chronology_future_end_{idx}",
                "rule": "Chronology",
                "severity": "critical",
                "title": "Future end date detected",
                "detail": f"{title} at {company or 'employer'} has a future end date ({e_dt.strftime('%b %Y')}).",
                "auto_fixed": False,
                "fix_action_id": "resolve_present_overlap",
            })

        if s_dt and e_dt and e_dt < s_dt:
            issues.append({
                "id": f"chronology_inverted_{idx}",
                "rule": "Chronology",
                "severity": "critical",
                "title": "Inverted employment date range",
                "detail": f"{title} at {company or 'employer'} ends before it starts.",
                "auto_fixed": False,
                "fix_action_id": "resolve_present_overlap",
            })

        if s_dt and e_dt and e_dt >= s_dt:
            intervals.append((s_dt, e_dt, idx))

    # Reverse-chronological order check
    if len(intervals) >= 2:
        for pos in range(len(intervals) - 1):
            curr_start = intervals[pos][0]
            next_start = intervals[pos + 1][0]
            if curr_start < next_start:
                issues.append({
                    "id": "chronology_out_of_order",
                    "rule": "Chronology",
                    "severity": "warning",
                    "title": "Roles not in reverse-chronological order",
                    "detail": "Experience entries were reordered newest-first for ATS compatibility.",
                    "auto_fixed": True,
                    "fix_action_id": None,
                })
                break

    # Gap > 6 months check (on intervals sorted newest -> oldest)
    sorted_desc = sorted(intervals, key=lambda item: (item[1], item[0]), reverse=True)
    for pos in range(len(sorted_desc) - 1):
        newer_start = sorted_desc[pos][0]
        older_end = sorted_desc[pos + 1][1]
        if newer_start > older_end:
            delta = relativedelta(newer_start, older_end)
            gap_months = delta.years * 12 + delta.months
            if gap_months > 6:
                issues.append({
                    "id": f"chronology_gap_{pos}",
                    "rule": "Chronology",
                    "severity": "warning",
                    "title": f"{gap_months}-month employment gap detected",
                    "detail": (
                        f"Gap between {older_end.strftime('%b %Y')} and "
                        f"{newer_start.strftime('%b %Y')} ({gap_months} months > 6 months)."
                    ),
                    "auto_fixed": False,
                    "fix_action_id": "resolve_present_overlap",
                })

    # Overlapping Present roles check (len(present_roles) > 1)
    if len(present_roles) > 1:
        role_desc = ", ".join(f"{r['job_title']} ({r['company'] or 'Employer'})" for r in present_roles)
        issues.append({
            "id": "chronology_overlapping_present",
            "rule": "Chronology",
            "severity": "critical",
            "title": "Multiple concurrent 'Present' roles detected",
            "detail": f"Found {len(present_roles)} active 'Present' roles: {role_desc}. Confirm end dates.",
            "auto_fixed": False,
            "fix_action_id": "resolve_present_overlap",
        })

    # Compute merged union of months of experience vs summary claim
    merged_months = 0
    if intervals:
        sorted_asc = sorted((s, e) for s, e, _ in intervals)
        cur_s, cur_e = sorted_asc[0]
        merged: list[tuple[date, date]] = []
        for s, e in sorted_asc[1:]:
            if s <= cur_e:
                cur_e = max(cur_e, e)
            else:
                merged.append((cur_s, cur_e))
                cur_s, cur_e = s, e
        merged.append((cur_s, cur_e))
        for s, e in merged:
            rd = relativedelta(e, s)
            merged_months += rd.years * 12 + rd.months + 1

    m_claim = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?\s+(?:of\s+)?experience", summary_text or "", re.IGNORECASE)
    claim_mismatch_months = 0
    if m_claim and merged_months > 0:
        claimed_months = int(round(float(m_claim.group(1)) * 12))
        diff = abs(claimed_months - merged_months)
        if diff > 3:
            claim_mismatch_months = diff
            issues.append({
                "id": "chronology_years_claim_mismatch",
                "rule": "Chronology",
                "severity": "warning",
                "title": "Summary experience claim vs. chronology mismatch",
                "detail": (
                    f"Summary claims {m_claim.group(1)} years (~{claimed_months} mos) vs. "
                    f"verified timeline ({merged_months} mos; {diff} mos difference)."
                ),
                "auto_fixed": False,
                "fix_action_id": "resolve_present_overlap",
            })

    return {
        "issues": issues,
        "present_roles": present_roles,
        "total_experience_months": merged_months,
        "claim_mismatch_months": claim_mismatch_months,
    }


# ==============================================================================
# E. RULE 6: GCC ADDRESS & MOBILE NUMBER CHECK
# ==============================================================================

def is_gcc_phone(phone: str) -> bool:
    cleaned = re.sub(r"[\s\-().]", "", str(phone or ""))
    return any(cleaned.startswith(prefix) for prefix in _GCC_PHONE_PREFIXES)


def is_gcc_location(location: str) -> bool:
    low = str(location or "").strip().lower()
    if not low:
        return False
    return any(re.search(rf"\b{re.escape(tok)}\b", low) for tok in _GCC_LOCATION_TOKENS)


def audit_gcc_contact(locked_facts: dict[str, Any], target_market: str = "UAE/GCC") -> dict[str, Any]:
    """Rule 6: Verifies GCC mobile prefix & location when target market is UAE/GCC."""
    market_low = (target_market or "UAE/GCC").lower()
    is_gcc_target = any(k in market_low for k in ("uae", "gcc", "ae", "sa", "qa", "om", "kw", "bh", "dubai", "riyadh"))
    if not is_gcc_target:
        return {"needs_gcc_clarification": False, "issues": []}

    phone = str(locked_facts.get("phone") or "").strip()
    location = str(locked_facts.get("location") or "").strip()
    phone_ok = is_gcc_phone(phone)
    loc_ok = is_gcc_location(location)

    if phone_ok and loc_ok:
        return {"needs_gcc_clarification": False, "issues": []}

    detail_parts: list[str] = []
    if not phone_ok:
        detail_parts.append(f"Phone ({phone or 'missing'}) lacks a GCC country code (+971/+966/+974/+968/+965/+973)")
    if not loc_ok:
        detail_parts.append(f"Location ({location or 'missing'}) is outside UAE/GCC")

    return {
        "needs_gcc_clarification": True,
        "phone_ok": phone_ok,
        "loc_ok": loc_ok,
        "issues": [
            {
                "id": "gcc_contact_non_gcc",
                "rule": "Rule 6: GCC Contact Verification",
                "severity": "warning",
                "title": "Non-GCC phone or location for UAE/GCC market",
                "detail": "; ".join(detail_parts) + ".",
                "auto_fixed": False,
                "fix_action_id": "gcc_contact_update",
            }
        ],
    }


# ==============================================================================
# F. RULE 1: CAREER-TRACK ALIGNMENT, LINK FILTERING & EDUCATION REFRAMING
# ==============================================================================

def detect_career_tracks(parsed_cv: dict[str, Any], raw_text: str = "") -> list[str]:
    """Detects all distinct career tracks evidenced in the CV."""
    corpus_parts = [
        str(parsed_cv.get("target_job_title") or ""),
        str(parsed_cv.get("summary") or ""),
        " ".join(str(s) for s in (parsed_cv.get("skills") or [])),
    ]
    for w in parsed_cv.get("work_history") or []:
        if isinstance(w, dict):
            corpus_parts.append(str(w.get("job_title") or w.get("title") or ""))
            corpus_parts.extend(str(h) for h in (w.get("highlights") or []))
    corpus = (" ".join(corpus_parts) + " " + (raw_text or "")).lower()

    scored: list[tuple[int, str]] = []
    for track, signals in _TRACK_SIGNALS.items():
        hits = sum(1 for sig in signals if re.search(rf"\b{re.escape(sig)}\b", corpus))
        if hits >= 2:
            scored.append((hits, track))
    scored.sort(reverse=True)
    return [t for _, t in scored]


def infer_target_track(target_role: Optional[str], detected_tracks: list[str]) -> str:
    role_low = (target_role or "").lower()
    if role_low:
        for track, signals in _TRACK_SIGNALS.items():
            if any(re.search(rf"\b{re.escape(sig)}\b", role_low) for sig in signals):
                return track
    return detected_tracks[0] if detected_tracks else "retail_operations"


def build_reframed_education_line(edu_item: dict[str, Any], chosen_track: str) -> str:
    """
    Rule 1 Education Reframing: NEVER deletes formal Education; preserves exact
    degree & school from locked_facts and appends a track-relevant supporting line.
    """
    degree = str(edu_item.get("degree") or "").strip()
    track_support = {
        "retail_operations": "Coursework & Analytical Foundation: Quantitative Reporting, Inventory Systems & Digital Operations",
        "finance_accounting": "Coursework & Analytical Foundation: Quantitative Analysis, Spreadsheets & Audit Systems",
        "sales_marketing": "Coursework & Analytical Foundation: Data Analytics, CRM Systems & Digital Communication",
        "hospitality": "Coursework & Operational Foundation: Process Systems, Hygiene Standards & Team Coordination",
        "tech_software": "Core Technical Foundation: Algorithms, Databases & Software Engineering",
    }
    if not degree:
        return ""
    # Only add reframing supporting line when degree is technical/general vs non-tech track (e.g. BCA -> Retail)
    if chosen_track != "tech_software" and any(k in degree.lower() for k in ("computer", "bca", "b.sc", "it", "software", "engineering")):
        return track_support.get(chosen_track, "")
    return ""


def audit_career_track_and_links(
    parsed_cv: dict[str, Any],
    locked_facts: dict[str, Any],
    target_role: Optional[str] = None,
    raw_text: str = "",
) -> dict[str, Any]:
    """
    Rule 1: Detects conflicting career tracks, filters off-track GitHub/dev portfolios,
    flags mismatched LinkedIn slugs for 3-option HITL (never silent strip),
    and prepares clickable Suggested Skill Chips.
    """
    detected_tracks = detect_career_tracks(parsed_cv, raw_text=raw_text)
    chosen_track = infer_target_track(target_role, detected_tracks)
    is_tech_track = chosen_track == "tech_software"

    issues: list[dict[str, Any]] = []
    conflicting_tracks = len(detected_tracks) >= 2 and (
        "tech_software" in detected_tracks and any(t != "tech_software" for t in detected_tracks)
    )
    if conflicting_tracks:
        issues.append({
            "id": "track_conflict_detected",
            "rule": "Rule 1: Career-Track Alignment",
            "severity": "warning",
            "title": "Conflicting career tracks detected",
            "detail": (
                f"CV blends multiple tracks ({', '.join(_TRACK_LABELS.get(t, t) for t in detected_tracks)}). "
                "Select the primary track for this CV while keeping all roles in your Lifelong Profile."
            ),
            "auto_fixed": False,
            "fix_action_id": "career_track_select",
        })

    # Off-track portfolio/GitHub filtering
    portfolio = str(locked_facts.get("portfolio_url") or "").strip()
    omitted_links: list[str] = []
    if portfolio and not is_tech_track and _TECH_LINK_RE.search(portfolio):
        omitted_links.append(portfolio)
        issues.append({
            "id": "offtrack_link_omitted",
            "rule": "Rule 1: Role-Aware Link Filtering",
            "severity": "info",
            "title": "Off-track developer portfolio omitted from non-tech CV",
            "detail": f"Automatically omitted '{normalize_display_url(portfolio)}' because target track is {_TRACK_LABELS.get(chosen_track, chosen_track)}.",
            "auto_fixed": True,
            "fix_action_id": None,
        })

    # LinkedIn mismatched slug check -> ALWAYS 3-option HITL, NEVER silent strip!
    linkedin = str(locked_facts.get("linkedin_url") or "").strip()
    linkedin_mismatch = bool(linkedin and not is_tech_track and _TECH_LINKEDIN_SLUG_RE.search(linkedin))
    if linkedin_mismatch:
        issues.append({
            "id": "linkedin_slug_mismatch",
            "rule": "Rule 1: LinkedIn Slug Guardrail",
            "severity": "warning",
            "title": "LinkedIn URL slug signals a different career track",
            "detail": (
                f"'{normalize_display_url(linkedin)}' contains a developer/tech slug on a "
                f"{_TRACK_LABELS.get(chosen_track, chosen_track)} CV. Choose how to handle it (never silently stripped)."
            ),
            "auto_fixed": False,
            "fix_action_id": "linkedin_action",
        })

    existing_skills_low = {str(s).strip().lower() for s in (parsed_cv.get("skills") or [])}
    suggested_chips = [
        sk for sk in _TRACK_SUGGESTED_SKILLS.get(chosen_track, _TRACK_SUGGESTED_SKILLS["retail_operations"])
        if sk.lower() not in existing_skills_low
    ]

    return {
        "detected_tracks": detected_tracks,
        "chosen_track": chosen_track,
        "conflicting_tracks": conflicting_tracks,
        "omitted_links": omitted_links,
        "linkedin_mismatch": linkedin_mismatch,
        "suggested_skills": suggested_chips,
        "issues": issues,
    }


# ==============================================================================
# G. COMPLETE PRE-FLIGHT RUNNER & HITL QUESTION BUILDER
# ==============================================================================

def run_preflight_audit(
    parsed_cv: dict[str, Any],
    raw_text: str,
    extraction_meta: dict[str, Any],
    target_role: Optional[str] = None,
    target_market: str = "UAE/GCC",
    job_description: Optional[str] = None,
) -> dict[str, Any]:
    """
    Runs all deterministic pre-flight audits and constructs bounded HITL questions.
    """
    locked_facts = extract_locked_facts(parsed_cv, raw_text=raw_text)
    audit_issues: list[dict[str, Any]] = []
    hitl_questions: list[dict[str, Any]] = []

    if extraction_meta.get("ats_invisible_initial"):
        audit_issues.append({
            "id": "ocr_ats_invisible",
            "rule": "Rule 3: Image-Only / Canva OCR Rescue",
            "severity": "critical",
            "title": '0% Parseable ("ATS Invisible") in raw upload',
            "detail": (
                f"Detected only {extraction_meta.get('words_per_page', 0)} words/page in raw PDF layer. "
                + ("Rescued text via OCR/multimodal fallback." if extraction_meta.get("ocr_rescued") else "Applied structured extraction fallback.")
            ),
            "auto_fixed": bool(extraction_meta.get("ocr_rescued")),
            "fix_action_id": None,
        })

    # Rule 2 spacing check on raw text
    raw_spacing_issues = find_spacing_violations(raw_text)
    if raw_spacing_issues:
        audit_issues.append({
            "id": "rule2_spacing_syntax",
            "rule": "Rule 2: Spacing & Syntax Auto-Fixer",
            "severity": "warning",
            "title": f"{len(raw_spacing_issues)} spacing/syntax defects auto-fixed",
            "detail": "Normalized missing spaces around &, (, and / while protecting allowlist terms (P&L, R&D, UI/UX, 24/7) and URLs.",
            "auto_fixed": True,
            "fix_action_id": None,
        })

    # Chronology & Overlapping Present check
    work_items = parsed_cv.get("work_history") or parsed_cv.get("experience_json") or []
    summary_text = str(parsed_cv.get("summary") or "")
    chronology = audit_chronology(work_items, summary_text=summary_text)
    audit_issues.extend(chronology["issues"])

    if len(chronology["present_roles"]) > 1:
        hitl_questions.append({
            "id": "resolve_present_overlap",
            "rule": "Chronology & Overlapping Present Check",
            "control_type": "date_picker",
            "title": "Resolve Overlapping 'Present' Roles",
            "prompt": (
                f"You currently have {len(chronology['present_roles'])} roles marked 'Present'. "
                "Please confirm the end date (MMM YYYY) for any completed role, or keep both if genuinely concurrent."
            ),
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 5,
            "options": [],
            "suggestions": [],
            "current_value": {
                "present_roles": chronology["present_roles"],
                "end_dates": {},
            },
            "metadata": {"present_roles": chronology["present_roles"]},
        })

    # Rule 6 GCC check
    gcc_audit = audit_gcc_contact(locked_facts, target_market=target_market)
    audit_issues.extend(gcc_audit["issues"])
    if gcc_audit.get("needs_gcc_clarification"):
        hitl_questions.append({
            "id": "gcc_contact_update",
            "rule": "Rule 6: GCC Address & Mobile Check",
            "control_type": "gcc_contact_update",
            "title": "Confirm UAE / GCC Contact or Relocation Status",
            "prompt": (
                "Target market is UAE / GCC, but your phone or location is currently non-GCC. "
                "Update your local GCC number/city/visa OR keep overseas contact with a clean relocation header tag."
            ),
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 4,
            "options": [
                {
                    "value": "update_gcc",
                    "label": "Update my local UAE/GCC phone, city & visa status",
                    "recommended": True,
                },
                {
                    "value": "relocation_tag",
                    "label": f"Keep overseas contact + add '{RELOCATION_TAG_TEXT}'",
                    "recommended": False,
                },
            ],
            "suggestions": [],
            "current_value": {
                "mode": "relocation_tag",
                "phone": locked_facts.get("phone") or "",
                "location": locked_facts.get("location") or "",
                "visa_status": locked_facts.get("visa_status") or "",
            },
            "metadata": {"relocation_tag": RELOCATION_TAG_TEXT},
        })

    # Rule 1 Career Track, LinkedIn 3-Option, Skill Chips
    track_audit = audit_career_track_and_links(
        parsed_cv,
        locked_facts,
        target_role=target_role,
        raw_text=raw_text,
    )
    audit_issues.extend(track_audit["issues"])

    if track_audit["conflicting_tracks"] or len(track_audit["detected_tracks"]) >= 2:
        track_options = [
            {
                "value": tr,
                "label": _TRACK_LABELS.get(tr, tr.replace("_", " ").title()),
                "description": "Tailors headline, skills ordering, and education framing to this track (all roles remain in your Lifelong Profile).",
                "recommended": tr == track_audit["chosen_track"],
            }
            for tr in track_audit["detected_tracks"]
        ]
        hitl_questions.append({
            "id": "career_track_select",
            "rule": "Rule 1: Career-Track Alignment",
            "control_type": "radio_track",
            "title": "Select Target Career Track for This CV",
            "prompt": "Your CV includes multiple distinct career tracks. Pick the primary track to align this CV without deleting your Lifelong Profile.",
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 8,
            "options": track_options,
            "suggestions": [],
            "current_value": track_audit["chosen_track"],
            "metadata": {"detected_tracks": track_audit["detected_tracks"]},
        })

    if track_audit["linkedin_mismatch"]:
        current_li = normalize_display_url(locked_facts.get("linkedin_url") or "")
        hitl_questions.append({
            "id": "linkedin_action",
            "rule": "Rule 1: LinkedIn Slug Guardrail",
            "control_type": "linkedin_3_option",
            "title": "LinkedIn URL Review (Never Silently Stripped)",
            "prompt": f"Your LinkedIn link ({current_li}) contains a tech/developer slug on a non-tech CV. Choose how you want it rendered:",
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 3,
            "options": [
                {"value": "keep", "label": f"Keep current URL ({current_li})", "recommended": False},
                {"value": "update", "label": "I updated my LinkedIn URL to:", "recommended": True},
                {"value": "hide", "label": "Hide LinkedIn on this CV", "recommended": False},
            ],
            "suggestions": [],
            "current_value": {"choice": "keep", "updated_url": locked_facts.get("linkedin_url") or ""},
            "metadata": {"current_url": locked_facts.get("linkedin_url") or ""},
        })

    if track_audit["suggested_skills"]:
        hitl_questions.append({
            "id": "approved_skills",
            "rule": "Rule 1: Verified Skill Chips",
            "control_type": "skill_chips",
            "title": "Confirm Suggested Skills to Include",
            "prompt": "Click only the skills you genuinely have hands-on experience with. Unselected skills will never be added.",
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 8,
            "options": [],
            "suggestions": track_audit["suggested_skills"],
            "current_value": [],
            "metadata": {"chosen_track": track_audit["chosen_track"]},
        })

    # Rule 5 Non-Blocking Metrics check
    all_bullets = [
        str(b)
        for w in work_items
        if isinstance(w, dict)
        for b in (w.get("highlights") or [])
    ]
    quantified_count = sum(1 for b in all_bullets if _METRIC_RE.search(b))
    if not all_bullets or quantified_count == 0:
        audit_issues.append({
            "id": "metrics_missing",
            "rule": "Rule 5: Quantified Impact",
            "severity": "warning",
            "title": "No quantified achievements or operational metrics found",
            "detail": "Adding approximate numbers (customers/day, accuracy %, SKU volume) boosts ATS impact score, or you can skip safely.",
            "auto_fixed": False,
            "fix_action_id": "impact_metrics",
        })
        hitl_questions.append({
            "id": "impact_metrics",
            "rule": "Rule 5: Non-Blocking Metrics",
            "control_type": "number_input",
            "title": "Add Optional Scale & Impact Numbers",
            "prompt": (
                "Share any approximate volume metrics you handled (optional — click Skip to use a truthful operational scope statement)."
            ),
            "required": False,
            "allow_skip": True,
            "score_preview_delta": 6,
            "options": [],
            "suggestions": [],
            "current_value": {
                "daily_customers": "",
                "accuracy_pct": "",
                "skus_managed": "",
                "skipped": False,
            },
            "metadata": {
                "fields": [
                    {"key": "daily_customers", "label": "Daily customers / transactions served", "placeholder": "e.g. 120"},
                    {"key": "accuracy_pct", "label": "Billing / cash reconciliation accuracy (%)", "placeholder": "e.g. 99"},
                    {"key": "skus_managed", "label": "Inventory SKUs / items managed", "placeholder": "e.g. 1500"},
                ]
            },
        })

    return {
        "locked_facts": locked_facts,
        "audit_issues": audit_issues,
        "hitl_questions": hitl_questions,
        "chronology": chronology,
        "gcc_audit": gcc_audit,
        "track_audit": track_audit,
        "quantified_bullets": quantified_count,
        "total_bullets": len(all_bullets),
    }
