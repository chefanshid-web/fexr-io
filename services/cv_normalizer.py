"""
services/cv_normalizer.py
-------------------------
Shared normalization, white-label scrubbing, placeholder stripping,
kerning/OCR typo repair, bullet cleaning, and location resolution
for CV parsing and generation across FLEXIR.AI.
"""

from __future__ import annotations

import re
from typing import Any

# ==============================================================================
# PLACEHOLDER & WHITE-LABEL PATTERNS
# ==============================================================================

_EXACT_PLACEHOLDERS: set[str] = {
    "candidate education",
    "verified background",
    "role / project",
    "role project",
    "degree / education",
    "degree education",
    "higher education",
    "accredited higher education",
    "accredited university",
    "candidate experience",
    "gcc industry",
    "previous employer",
    "role 1",
    "role 2",
    "role 3",
    "role 4",
    "role 5",
    "degree 1",
    "degree 2",
    "degree 3",
    "institution",
    "role",
    "company",
    "qualification",
    "verified work history",
    "verified professional experience in candidate cv",
    "higher education / degree in candidate cv",
    "higher education degree in candidate cv",
    "experienced professional ready to contribute immediately",
    "multi-year",
    "multi year",
    "verified",
    "n/a",
    "na",
    "none",
    "null",
    "tbd",
    "unknown",
}

_PLACEHOLDER_SUBSTRINGS: tuple[str, ...] = (
    "transferable strengths in fast-paced operations",
    "transferable strengths in fast paced operations",
    "your cv summary is built from your profile headline",
    "add a headline to make this section complete",
    "verified professional experience in candidate cv",
    "higher education / degree in candidate cv",
)

_NON_WORK_SECTION_TITLES: set[str] = {
    "summary",
    "professional summary",
    "career summary",
    "profile",
    "about",
    "about me",
    "core skills",
    "key skills",
    "skills",
    "technical skills",
    "personal details",
    "contact details",
    "languages",
    "language",
    "references",
    "reference",
    "education",
    "academic background",
    "certifications",
    "additional details",
}

# Known mixed-case brand, tech, and proper nouns that must NOT be split on CamelCase
_CAMELCASE_ALLOWLIST: set[str] = {
    "LinkedIn",
    "JavaScript",
    "TypeScript",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "GraphQL",
    "FastAPI",
    "DevOps",
    "GitHub",
    "GitLab",
    "WordPress",
    "PowerPoint",
    "SharePoint",
    "OneDrive",
    "HubSpot",
    "QuickBooks",
    "AutoCAD",
    "YouTube",
    "PayPal",
    "WhatsApp",
    "TikTok",
    "ChatGPT",
    "OpenAI",
    "NextJS",
    "NodeJS",
    "VueJS",
    "NestJS",
    "PyTorch",
    "TensorFlow",
    "SciPy",
    "NumPy",
    "iPhone",
    "iPad",
    "macOS",
    "iOS",
    "eBay",
    "DocuSign",
    "ServiceNow",
    "WorkDay",
    "Workday",
    "MicrosOpera",
    "Micros",
    "AlMansoor",
    "AlHashimi",
    "AlFalasi",
    "AlFuttaim",
    "AlMaktoum",
    "AlNahyan",
    "AlQasimi",
    "PowerBI",
    "DataBricks",
    "Databricks",
    "CloudFlare",
    "Cloudflare",
    "NoSQL",
    "SQLite",
    "BitBucket",
    "Atlassian",
}

_CAMELCASE_ALLOWLIST_LOWER: dict[str, str] = {k.lower(): k for k in _CAMELCASE_ALLOWLIST}

_KNOWN_MERGED_TYPOS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bDemi\s*Chef\s*de\s*Partie\b", re.IGNORECASE), "Demi Chef de Partie"),
    (re.compile(r"\bDemiChefdePartie\b", re.IGNORECASE), "Demi Chef de Partie"),
    (re.compile(r"\bDemiChefde\b", re.IGNORECASE), "Demi Chef de"),
    (re.compile(r"\bChefdePartie\b", re.IGNORECASE), "Chef de Partie"),
    (re.compile(r"\bChefde\b", re.IGNORECASE), "Chef de"),
    (re.compile(r"\bChefdeCuisine\b", re.IGNORECASE), "Chef de Cuisine"),
    (re.compile(r"\bExecutiveSousChef\b", re.IGNORECASE), "Executive Sous Chef"),
    (re.compile(r"\bExecutiveChef\b", re.IGNORECASE), "Executive Chef"),
    (re.compile(r"\bSousChef\b", re.IGNORECASE), "Sous Chef"),
    (re.compile(r"\bPastryChef\b", re.IGNORECASE), "Pastry Chef"),
    (re.compile(r"\bHeadChef\b", re.IGNORECASE), "Head Chef"),
    (re.compile(r"\bLineCook\b", re.IGNORECASE), "Line Cook"),
    (re.compile(r"\bPrepCook\b", re.IGNORECASE), "Prep Cook"),
    (re.compile(r"\bFoodandBeverage\b", re.IGNORECASE), "Food and Beverage"),
    (re.compile(r"\bFrontofHouse\b", re.IGNORECASE), "Front of House"),
    (re.compile(r"\bBackofHouse\b", re.IGNORECASE), "Back of House"),
    (re.compile(r"\bPersonalDetails\b", re.IGNORECASE), "Personal Details"),
    (re.compile(r"\bCoreSkills\b", re.IGNORECASE), "Core Skills"),
    (re.compile(r"\bWorkExperience\b", re.IGNORECASE), "Work Experience"),
    (re.compile(r"\bProfessionalExperience\b", re.IGNORECASE), "Professional Experience"),
    (re.compile(r"\bProfessionalSummary\b", re.IGNORECASE), "Professional Summary"),
    (re.compile(r"\bCareerSummary\b", re.IGNORECASE), "Career Summary"),
    (re.compile(r"\bKeySkills\b", re.IGNORECASE), "Key Skills"),
    (re.compile(r"\bTechnicalSkills\b", re.IGNORECASE), "Technical Skills"),
    (re.compile(r"\bSoftSkills\b", re.IGNORECASE), "Soft Skills"),
    (re.compile(r"\bAdditionalDetails\b", re.IGNORECASE), "Additional Details"),
)

_ROMAN_NUMERAL_TITLE_RE = re.compile(
    r"\b(Commis|Chef|Sous\s+Chef|Steward|Waiter|Server|Cook|Engineer|Analyst|Officer|Technician|Specialist|Coordinator|Level|Grade|Tier)(I{1,3}|IV)\b"
)

_GLUED_PARTICLE_RE = re.compile(
    r"\b(Chef|Demi|Sous|Head|Director|Manager|Coordinator|Supervisor|Specialist|Officer|Bachelor|Master|Diploma|Doctor|Professor|Department|Ministry|University|College|Institute|School|Certificate|Academy|Front|Back|Food|Kitchen|Team)(de|of|in|at|for|and)(?=[A-Z\s]|$)"
)

_MONTH_YEAR_RE = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)((?:19|20)\d{2})\b",
    re.IGNORECASE,
)

_YEAR_PRESENT_RE = re.compile(r"\b((?:19|20)\d{2})(Present|Current|Now)\b", re.IGNORECASE)

_DANGLING_BULLET_END_RE = re.compile(
    r"(?i)(?:\s+(?:and|or|of|with|to|for|in|at|by|from|the|a|an)|[&/\-\u2013\u2014,(])$"
)

_URL_OR_EMAIL_PROTECT_RE = re.compile(
    r"(?i)(?:https?://(?!(?:www\.)?(?:flexir\.ai|fexr\.io))\S+|(?:www\.)?(?!flexir\.ai|fexr\.io)[a-z0-9-]+(?:\.[a-z0-9-]+)+/\S+|[a-z0-9_.+-]+@(?!(?:[a-z0-9-]+\.)*(?:flexir\.ai|fexr\.io)\b)[a-z0-9-]+\.[a-z0-9-.]+)"
)

_INTERNAL_PLATFORM_EMAIL_RE = re.compile(
    r"(?i)(?:mailto:)?[A-Za-z0-9_.+-]+@(?:[A-Za-z0-9-]+\.)*(?:flexir\.ai|fexr\.io)\b"
)


def is_internal_platform_email(email: str | None) -> bool:
    """Returns True if email belongs to an internal platform domain (@flexir.ai / @fexr.io)."""
    val = str(email or "").strip()
    if not val or "@" not in val:
        return False
    domain = val.rsplit("@", 1)[-1].lower().strip().rstrip(".")
    return domain in ("flexir.ai", "fexr.io") or domain.endswith(".flexir.ai") or domain.endswith(".fexr.io")

# ==============================================================================
# LOCATION TABLES
# ==============================================================================

_GCC_CITY_TO_COUNTRY: dict[str, tuple[str, str]] = {
    "dubai": ("Dubai", "United Arab Emirates"),
    "abu dhabi": ("Abu Dhabi", "United Arab Emirates"),
    "abudhabi": ("Abu Dhabi", "United Arab Emirates"),
    "sharjah": ("Sharjah", "United Arab Emirates"),
    "ajman": ("Ajman", "United Arab Emirates"),
    "ras al khaimah": ("Ras Al Khaimah", "United Arab Emirates"),
    "fujairah": ("Fujairah", "United Arab Emirates"),
    "umm al quwain": ("Umm Al Quwain", "United Arab Emirates"),
    "al ain": ("Al Ain", "United Arab Emirates"),
    "riyadh": ("Riyadh", "Saudi Arabia"),
    "jeddah": ("Jeddah", "Saudi Arabia"),
    "dammam": ("Dammam", "Saudi Arabia"),
    "al khobar": ("Al Khobar", "Saudi Arabia"),
    "khobar": ("Al Khobar", "Saudi Arabia"),
    "makkah": ("Makkah", "Saudi Arabia"),
    "mecca": ("Makkah", "Saudi Arabia"),
    "madinah": ("Madinah", "Saudi Arabia"),
    "medina": ("Madinah", "Saudi Arabia"),
    "neom": ("NEOM", "Saudi Arabia"),
    "jubail": ("Jubail", "Saudi Arabia"),
    "yanbu": ("Yanbu", "Saudi Arabia"),
    "doha": ("Doha", "Qatar"),
    "lusail": ("Lusail", "Qatar"),
    "al wakrah": ("Al Wakrah", "Qatar"),
    "kuwait city": ("Kuwait City", "Kuwait"),
    "kuwait": ("Kuwait City", "Kuwait"),
    "hawalli": ("Hawalli", "Kuwait"),
    "salmiya": ("Salmiya", "Kuwait"),
    "manama": ("Manama", "Bahrain"),
    "muharraq": ("Muharraq", "Bahrain"),
    "riffa": ("Riffa", "Bahrain"),
    "muscat": ("Muscat", "Oman"),
    "salalah": ("Salalah", "Oman"),
    "sohar": ("Sohar", "Oman"),
}

_COUNTRY_ALIASES: dict[str, str] = {
    "ae": "United Arab Emirates",
    "uae": "UAE",
    "u.a.e": "UAE",
    "u.a.e.": "UAE",
    "united arab emirates": "United Arab Emirates",
    "sa": "Saudi Arabia",
    "ksa": "Saudi Arabia",
    "saudi arabia": "Saudi Arabia",
    "saudi_arabia": "Saudi Arabia",
    "qa": "Qatar",
    "qatar": "Qatar",
    "kw": "Kuwait",
    "kuwait": "Kuwait",
    "bh": "Bahrain",
    "bahrain": "Bahrain",
    "om": "Oman",
    "oman": "Oman",
}

_TARGET_COUNTRY_DEFAULT_NAME: dict[str, str] = {
    "AE": "United Arab Emirates",
    "SA": "Saudi Arabia",
    "QA": "Qatar",
    "KW": "Kuwait",
    "BH": "Bahrain",
    "OM": "Oman",
}


def _protect_tokens(text: str) -> tuple[str, list[str]]:
    tokens: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(match.group(0))
        return f"__CVNORM_TOK_{idx}__"

    return _URL_OR_EMAIL_PROTECT_RE.sub(_repl, text), tokens


def _restore_tokens(text: str, tokens: list[str]) -> str:
    for idx, tok in enumerate(tokens):
        text = text.replace(f"__CVNORM_TOK_{idx}__", tok)
    return text


def _normalize_compare_key(text: str) -> str:
    cleaned = re.sub(r"[\s*_`\-•:|/]+", " ", str(text or "")).strip().lower()
    return cleaned


def is_placeholder_text(text: str) -> bool:
    """Returns True if text is empty or a synthetic/placeholder CV string."""
    raw = str(text or "").strip()
    if not raw:
        return True
    key = _normalize_compare_key(raw)
    if not key:
        return True
    if key in _EXACT_PLACEHOLDERS:
        return True
    if re.match(r"^(?:role|degree)\s+\d+$", key):
        return True
    for sub in _PLACEHOLDER_SUBSTRINGS:
        if sub in key:
            return True
    return False


def strip_placeholders(text: str) -> str:
    """Removes synthetic placeholder phrases and prefixes while preserving valid CV text."""
    if not text:
        return ""

    out_lines: list[str] = []
    for raw_line in str(text).splitlines():
        line = raw_line

        # If the entire line (stripped of bullet/heading/bold markers) is a placeholder, drop it
        bare = re.sub(r"^[\s#*\-•]+", "", line).strip()
        bare = re.sub(r"^\*\*|\*\*$", "", bare).strip()
        if bare and is_placeholder_text(bare):
            continue

        # Strip prefix markers like "Role / Project:" or "Degree / Education -"
        m_prefix = re.match(
            r"^(\s*(?:[-*•]\s+)?)(?:\*\*)?\s*(?:Role\s*/\s*Project|Degree\s*/\s*Education)\s*(?:\*\*)?\s*[-:|]*\s*(.*)$",
            line,
            flags=re.IGNORECASE,
        )
        if m_prefix:
            lead, rest = m_prefix.group(1), m_prefix.group(2).strip()
            if not rest or is_placeholder_text(rest):
                continue
            line = f"{lead}{rest}"

        # Remove full generic fallback summary sentence
        line = re.sub(
            r"(?i)Dedicated\s+[^.\n]*?\bwith\s+transferable\s+strengths\s+in\s+fast-?paced\s+operations[^.\n]*\.?",
            "",
            line,
        )

        # Strip known placeholder phrases inline
        for pat in (
            r"\bCandidate\s+Education\b",
            r"\bVerified\s+Background\b",
            r"\bRole\s*/\s*Project\b",
            r"\bDegree\s*/\s*Education\b",
            r"\bAccredited\s+Higher\s+Education\b",
            r"(?<!of\s)(?<!for\s)\bHigher\s+Education\b",
            r"(?<!of\s)(?<!for\s)\bAccredited\s+University\b",
            r"\bCandidate\s+Experience\b",
            r"\bGCC\s+Industry\b",
            r"\bPrevious\s+Employer\b",
            r"\bRole\s+1\b",
            r"\btransferable\s+strengths\s+in\s+fast-?paced\s+operations\b",
        ):
            line = re.sub(pat, "", line, flags=re.IGNORECASE)

        # Clean up empty punctuation/markdown left behind on this line
        line = re.sub(r"\*\*\s*\*\*", "", line)
        line = re.sub(r"[ \t]{2,}", " ", line).rstrip()
        stripped_check = re.sub(r"^[\s\-*•:|,/]+", "", line).strip()
        if raw_line.strip() and not stripped_check:
            continue
        out_lines.append(line)

    result = "\n".join(out_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def strip_white_label_artifacts(text: str) -> str:
    """
    Scrubs FLEXIR.AI, Fexr.io, watermark/confidential tags, and admin/super-admin leaks
    without corrupting real titles (e.g. 'System Administrator', 'Team Member') or underscore URLs.
    """
    if not text:
        return ""

    protected, tokens = _protect_tokens(str(text))

    # Scrub full internal platform email addresses BEFORE stripping bare domain tokens
    cleaned = _INTERNAL_PLATFORM_EMAIL_RE.sub("", protected)

    # Drop whole metadata/generator/watermark lines
    cleaned = re.sub(
        r"(?im)^.*(?:generated\s+(?:by|with)|powered\s+by|created\s+(?:by|with)|prepared\s+(?:by|with))\s+.*(?:fexr\.io|flexir\.ai|fexr|flexir).*$\n?",
        "",
        cleaned,
    )
    cleaned = re.sub(r"(?im)^.*ats fit rating.*$\n?", "", cleaned)
    cleaned = re.sub(r"(?im)^.*career intelligence.*$\n?", "", cleaned)
    cleaned = re.sub(r"(?im)^.*\bwatermark(?:ed|s)?\b.*$\n?", "", cleaned)
    cleaned = re.sub(r"(?im)^.*confidential\s*[-\u2013|].*$\n?", "", cleaned)
    cleaned = re.sub(r"(?i)\bconfidential\s+submission\b", "", cleaned)
    cleaned = re.sub(r"(?i)\bconfidential\b", "", cleaned)

    # Inline brand tokens (with optional dangling preposition like "via FLEXIR.AI" / "at Fexr.io")
    cleaned = re.sub(
        r"(?i)\b(?:via|by|from|through|on|at|with)\s+(?:fexr\.io|flexir\.ai|flexir\s+ai|fexr\s+ai|flexir|fexr)\b",
        "",
        cleaned,
    )
    cleaned = re.sub(r"(?i)\b(?:fexr\.io|flexir\.ai|flexir\s+ai|fexr\s+ai|flexir|fexr)\b", "", cleaned)

    # Admin / super-admin leaks (exact word 'admin' or 'super-admin', NEVER 'System Administrator' or 'Team Member')
    cleaned = re.sub(r"(?i)\bsuper[\s\-_]?admin(?:istrator)?\b", "", cleaned)
    cleaned = re.sub(r"(?i)\badmin\b", "", cleaned)

    # Placeholder section prefixes while keeping bullet marker if content follows
    cleaned = re.sub(r"(?im)^(\s*[-*•]\s+)?Role\s*/\s*Project\s*[-:]?\s*", r"\1", cleaned)
    cleaned = re.sub(r"(?im)^(\s*[-*•]\s+)?Degree\s*/\s*Education\s*[-:]?\s*", r"\1", cleaned)

    # Deduplicate consecutive identical section headings (e.g. EDUCATION \n ## EDUCATION)
    cleaned = re.sub(r"(?im)^(EDUCATION|EXPERIENCE)\s*\n+\s*(#{2,3}\s*\1)", r"\2", cleaned)

    # Clean dangling whitespace/punctuation per line
    final_lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = re.sub(r"\s+([.,;:])", r"\1", raw_line)
        line = re.sub(r"(?:\s*\|\s*){2,}", " | ", line)
        line = re.sub(r"[ \t]{2,}", " ", line).strip()
        line = re.sub(r"^\s*\|\s*|\s*\|\s*$", "", line).strip()
        # Strip empty standalone pipe/dash separators left over
        line = re.sub(r"^[\s|,\-]+$", "", line)
        if raw_line.strip() and not line:
            continue
        final_lines.append(line)

    result = "\n".join(final_lines)
    result = re.sub(r"\n{3,}", "\n\n", result).strip()
    return _restore_tokens(result, tokens)


def _split_camelcase_token(token: str) -> str:
    if len(token) < 4:
        return token
    if token.lower() in _CAMELCASE_ALLOWLIST_LOWER:
        return _CAMELCASE_ALLOWLIST_LOWER[token.lower()]
    if re.match(r"^(?:Mc|Mac|O'|Al|El|Bin|Bint|La|Le|Van|Von)[A-Z]", token):
        return token
    # Only split lowercase followed by Uppercase+2+lowercase (avoids iOS, FastAPI, PhD, BSc)
    return re.sub(r"([a-z])(?=[A-Z][a-z]{2,})", r"\1 ", token)


def _fix_unbalanced_parens(line: str) -> str:
    if not line or ("(" not in line and ")" not in line):
        return line
    # Preserve numbered lists like "1) Managed..."
    if re.match(r"^\s*\d+\)", line):
        return line

    opens = line.count("(")
    closes = line.count(")")
    if opens == closes:
        return line

    if opens > closes:
        # Remove empty trailing "(" if nothing meaningful follows
        if re.search(r"\(\s*$", line):
            line = re.sub(r"\(\s*$", "", line).rstrip()
            opens = line.count("(")
            closes = line.count(")")
        if opens > closes and (opens - closes) == 1:
            last_open = line.rfind("(")
            if last_open != -1 and last_open < len(line) - 1:
                line = line + ")"
            else:
                line = line[:last_open] + line[last_open + 1 :]
    else:
        # More ')' than '(' -> remove stray ')'
        diff = closes - opens
        out: list[str] = []
        balance = 0
        for ch in line:
            if ch == "(":
                balance += 1
                out.append(ch)
            elif ch == ")":
                if balance > 0:
                    balance -= 1
                    out.append(ch)
                elif diff > 0:
                    diff -= 1
                else:
                    out.append(ch)
            else:
                out.append(ch)
        line = "".join(out)
    return line


def normalize_resume_text(text: str) -> str:
    """
    Repairs PDF kerning/concatenation typos (e.g. 'DemiChefde Partie' -> 'Demi Chef de Partie',
    'CommisI' -> 'Commis I', 'Sep2025' -> 'Sep 2025', 'March2026' -> 'March 2026'),
    double spaces, unbalanced parentheses, and dangling punctuation.
    """
    if not text:
        return ""

    s = str(text).replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    s, tokens = _protect_tokens(s)

    # 1. Known merged phrases & culinary/CV kerning errors
    for pat, repl in _KNOWN_MERGED_TYPOS:
        s = pat.sub(repl, s)

    # 2. Glued prepositions/particles after title/academic nouns (e.g. Bachelorof -> Bachelor of)
    s = _GLUED_PARTICLE_RE.sub(r"\1 \2", s)

    # 3. Roman numerals glued to role/level names (e.g. CommisI -> Commis I)
    s = _ROMAN_NUMERAL_TITLE_RE.sub(r"\1 \2", s)

    # 4. General CamelCase word merges (protecting brand/tech/name allowlist)
    s = re.sub(r"\b[A-Za-z]{4,}\b", lambda m: _split_camelcase_token(m.group(0)), s)

    # 5. Month-Year & Year-Present merges (e.g. Sep2025 -> Sep 2025, March2026 -> March 2026)
    s = _MONTH_YEAR_RE.sub(r"\1 \2", s)
    s = _YEAR_PRESENT_RE.sub(r"\1 \2", s)

    # 6. Per-line whitespace, parentheses, and dangling punctuation cleanup
    cleaned_lines: list[str] = []
    for raw_line in s.split("\n"):
        line = re.sub(r"[ \t]{2,}", " ", raw_line).strip()
        line = _fix_unbalanced_parens(line)
        # Remove space before punctuation (not after http/https which is already protected)
        line = re.sub(r"\s+([,.;])", r"\1", line)
        line = re.sub(r",{2,}", ",", line)
        line = re.sub(r"(?<!\.)\.\.(?!\.)", ".", line)
        line = re.sub(r"[;,]\.", ".", line)
        line = re.sub(r"[ \t]{2,}", " ", line).strip()
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result).strip()
    return _restore_tokens(result, tokens)


_MONTH_ABBR_MAP: dict[str, str] = {
    "jan": "Jan", "january": "Jan",
    "feb": "Feb", "february": "Feb",
    "mar": "Mar", "march": "Mar",
    "apr": "Apr", "april": "Apr",
    "may": "May",
    "jun": "Jun", "june": "Jun",
    "jul": "Jul", "july": "Jul",
    "aug": "Aug", "august": "Aug",
    "sep": "Sep", "sept": "Sep", "september": "Sep",
    "oct": "Oct", "october": "Oct",
    "nov": "Nov", "november": "Nov",
    "dec": "Dec", "december": "Dec",
}

_DATE_SINGLE_RE = re.compile(
    r"^(?:(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+)?((?:19|20)\d{2})$",
    re.IGNORECASE,
)

_DATE_RANGE_SCAN_RE = re.compile(
    r"((?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s*)?(?:19|20)\d{2})"
    r"\s*(?:[-–—]+|\bto\b)\s*"
    r"((?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s*)?(?:19|20)\d{2}|Present|Current|Now|Ongoing|Till\s*Date)",
    re.IGNORECASE,
)

_GENERIC_LOW_VALUE_SKILL_TAGS: set[str] = {
    "gcc regional experience",
    "regional experience",
    "fast-paced operations",
    "fast paced operations",
    "multi-tasking",
}


def normalize_date_token(raw: Any) -> str:
    """Standardizes dates into 'Mon YYYY', 'YYYY', or 'Present'."""
    s = normalize_resume_text(str(raw or "")).strip(" ()[].,;")
    if not s:
        return ""
    low = s.lower()
    if low in ("present", "current", "now", "ongoing", "till date", "to date"):
        return "Present"
    m = _DATE_SINGLE_RE.match(s)
    if m:
        mon_raw, year = m.group(1), m.group(2)
        if mon_raw:
            abbr = _MONTH_ABBR_MAP.get(mon_raw.rstrip(".").lower(), mon_raw[:3].title())
            return f"{abbr} {year}"
        return year
    # Handle MM/YYYY or MM-YYYY
    m_num = re.match(r"^(0?[1-9]|1[0-2])[/\-]((?:19|20)\d{2})$", s)
    if m_num:
        mon_idx = int(m_num.group(1))
        mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{mons[mon_idx - 1]} {m_num.group(2)}"
    # Handle ISO YYYY-MM, YYYY/MM, or YYYY-MM-DD
    m_iso = re.match(r"^((?:19|20)\d{2})[/\-](0?[1-9]|1[0-2])(?:[/\-]\d{1,2})?$", s)
    if m_iso:
        mon_idx = int(m_iso.group(2))
        mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return f"{mons[mon_idx - 1]} {m_iso.group(1)}"
    return s


def normalize_duration_range(raw: Any) -> str:
    """Standardizes date ranges into 'Mon YYYY – Mon YYYY' or 'Mon YYYY – Present'."""
    s = normalize_resume_text(str(raw or "")).strip(" ()[].,;")
    if not s:
        return ""
    m = _DATE_RANGE_SCAN_RE.search(s)
    if not m:
        return normalize_date_token(s)
    sd = normalize_date_token(m.group(1))
    ed = normalize_date_token(m.group(2))
    if sd and ed:
        return f"{sd} – {ed}"
    return sd or ed


def _looks_like_wrapped_continuation(prev_text: str, next_text: str) -> bool:
    """Detects whether next_text continues an unfinished previous bullet line."""
    p = (prev_text or "").strip()
    n = (next_text or "").strip()
    if not p or not n:
        return False
    # Explicit bullet marker at start of next_text is a distinct bullet unless preceded by a dangling stub
    if re.match(r"^(?:[-*•▪◦–—]|\d+[.)])\s+", n):
        return False
    p_ends_terminal = bool(re.search(r"[.!?)]$", p))
    if p_ends_terminal:
        return False
    # Continuation if next starts lowercase (e.g. '...proper' + 'technique')
    if n[:1].islower():
        return True
    # Also continuation if previous ends with an incomplete preposition/conjunction word
    if re.search(r"\b(?:and|or|of|for|with|in|to|the|a|an|&)$", p, re.IGNORECASE):
        return True
    return False


def rejoin_wrapped_bullets(items: list[str]) -> list[str]:
    """
    Stitches wrapped PDF bullet fragments back onto the previous bullet and splits
    any inline '•' markers into clean separate bullets.
    """
    if not items:
        return []

    stitched: list[str] = []
    for raw in items:
        line = str(raw or "").strip()
        if not line:
            continue
        # If line contains an inline bullet (e.g. "technique • Assisted sous chef"),
        # the part BEFORE the first bullet marker may continue the previous incomplete line.
        if re.search(r"\s*[•▪◦]\s*", line) and not re.match(r"^[•▪◦]\s*", line):
            parts = [pt.strip() for pt in re.split(r"\s*[•▪◦]\s*", line) if pt.strip()]
            if parts and stitched and _looks_like_wrapped_continuation(stitched[-1], parts[0]):
                stitched[-1] = f"{stitched[-1].rstrip()} {parts[0]}".strip()
                parts = parts[1:]
            for pt in parts:
                stitched.append(pt)
            continue

        stripped_marker = re.sub(r"^[\s\-*•▪◦–—]+", "", line).strip()
        has_explicit_marker = bool(re.match(r"^[\s\-*•▪◦–—]+", line))
        if stitched and not has_explicit_marker and _looks_like_wrapped_continuation(stitched[-1], line):
            stitched[-1] = f"{stitched[-1].rstrip()} {stripped_marker}".strip()
        elif stitched and has_explicit_marker and stripped_marker[:1].islower() and not re.search(r"[.!?)]$", stitched[-1]):
            stitched[-1] = f"{stitched[-1].rstrip()} {stripped_marker}".strip()
        else:
            stitched.append(stripped_marker if has_explicit_marker else line)

    split_out: list[str] = []
    for item in stitched:
        for sub in re.split(r"\s*[•▪◦]\s*", item):
            sub_clean = sub.strip()
            if sub_clean:
                split_out.append(sub_clean)
    return split_out


def format_white_label_filename(
    candidate_name: str,
    context_label: str,
    doc_kind: str = "cv",
    ext: str = "pdf",
) -> str:
    """
    Formats strictly white-label ATS download/attachment filenames (no FLEXIR_ prefix,
    no double underscores, ASCII alphanumeric + single underscores, <= 80 chars total):
      - '{Candidate_Name}_{Clean_Role_Title}_CV.{ext}'
      - '{Candidate_Name}_{Clean_Company}_Cover_Letter.{ext}'
    """
    def _tok(val: str, fallback: str) -> str:
        raw = str(val or "").strip()
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1].strip()
        if raw.strip().lower() in {"your name", "full name", "candidate name", "role title", "company name", "job title"}:
            raw = ""
        clean = strip_placeholders(strip_white_label_artifacts(raw))
        ascii_only = re.sub(r"[^A-Za-z0-9-]+", "_", clean).strip("_")
        ascii_only = re.sub(r"(?i)(^|_)(?:flexir|fexr)_*", r"\1", ascii_only)
        ascii_only = re.sub(r"_+", "_", ascii_only)
        ascii_only = re.sub(r"-+", "-", ascii_only).strip("-_")
        return ascii_only or fallback

    cand = _tok(candidate_name, "Candidate")
    kind_low = (doc_kind or "cv").strip().lower()
    ext_clean = re.sub(r"[^A-Za-z0-9]", "", ext or "pdf").lower() or "pdf"

    if kind_low in ("cover_letter", "coverletter"):
        suffix = f"_Cover_Letter.{ext_clean}"
        mid_raw = _tok(context_label, "Company")
    elif kind_low in ("prep_pack", "preppack"):
        suffix = f"_Prep_Pack.{ext_clean}"
        mid_raw = _tok(context_label, "Position")
    elif kind_low == "brief":
        suffix = f"_Executive_Brief.{ext_clean}"
        mid_raw = _tok(context_label, "Company")
    else:
        suffix = f"_CV.{ext_clean}"
        mid_raw = _tok(context_label, "")

    max_stem = max(20, 80 - len(suffix))
    if mid_raw:
        # Leave room for candidate name and role/company
        cand_budget = min(len(cand), max(12, max_stem // 2))
        cand_part = cand[:cand_budget].strip("_") or "Candidate"
        mid_budget = max(0, max_stem - len(cand_part) - 1)
        mid_part = mid_raw[:mid_budget].strip("_")
        stem = f"{cand_part}_{mid_part}" if mid_part else cand_part
    else:
        stem = cand[:max_stem].strip("_") or "Candidate"

    stem = re.sub(r"_+", "_", stem).strip("_")
    # Guard against accidental FLEXIR/FEXR prefix
    stem = re.sub(r"(?i)^(?:flexir|fexr)_*", "", stem) or "Candidate"
    return f"{stem}{suffix}"

def _content_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def _is_summary_duplicate(bullet: str, summary_text: str) -> bool:
    if not summary_text or not bullet:
        return False
    b_words = _content_words(bullet)
    s_words = _content_words(summary_text)
    if not b_words or not s_words:
        return False

    b_norm = " ".join(b_words)
    s_norm = " ".join(s_words)
    if b_norm == s_norm:
        return True
    if len(b_norm) >= 16 and (b_norm in s_norm or s_norm in b_norm):
        return True

    # Sentence-level check against summary sentences
    for sent in re.split(r"(?<=[.!?])\s+|\n+", summary_text):
        sent_words = _content_words(sent)
        if not sent_words:
            continue
        sent_norm = " ".join(sent_words)
        if b_norm == sent_norm or (len(b_norm) >= 16 and (b_norm in sent_norm or sent_norm in b_norm)):
            return True

    if len(b_words) >= 6:
        b_set = set(b_words)
        s_set = set(s_words)
        overlap = len(b_set & s_set) / len(b_set)
        if overlap >= 0.85:
            return True
    return False


def clean_bullets(bullets: list[str], summary_text: str = "") -> list[str]:
    """
    Cleans CV experience bullets:
    - rejoins wrapped bullet lines and splits inline '•' markers into clean separate bullets
    - strips white-label artifacts, placeholders, and kerning typos
    - drops placeholders, summary duplicates, orphaned single-word lowercase stubs (e.g. '- frying'),
      and dangling incomplete stubs ending in &, and, of, with, -, /, etc.
    - deduplicates case-insensitively while preserving order.
    """
    if not bullets:
        return []

    clean_summary = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(summary_text or "")))
    rejoined = rejoin_wrapped_bullets([str(b) for b in bullets if b is not None])
    cleaned: list[str] = []
    seen: set[str] = set()

    for raw in rejoined:
        item = str(raw).strip()
        item = re.sub(r"^[\s\-*•▪◦–—]+", "", item).strip()
        item = strip_white_label_artifacts(item)
        item = strip_placeholders(item)
        item = normalize_resume_text(item)
        item = re.sub(r"^[\s\-*•▪◦–—]+", "", item).strip()
        item = re.sub(r"[,;]+$", "", item).strip()

        if not item or len(item) < 3:
            continue
        if is_placeholder_text(item):
            continue
        if _DANGLING_BULLET_END_RE.search(item):
            continue
        # Drop orphaned incomplete 1-2 word lowercase fragments like 'frying'
        words = item.split()
        if len(words) <= 2 and item[:1].islower() and len(item) < 20:
            continue
        if _is_summary_duplicate(item, clean_summary):
            continue

        dedup_key = " ".join(_content_words(item))
        if not dedup_key or dedup_key in seen:
            continue
        seen.add(dedup_key)
        cleaned.append(item.rstrip())

    return cleaned


def resolve_candidate_location(
    raw_location: str = "",
    city: str = "",
    country: str = "",
    target_country: str = "AE",
) -> tuple[str, str, str]:
    """
    Resolves candidate location to (city, country, formatted_location).
    Preserves exact real location (e.g. 'Abu Dhabi, United Arab Emirates')
    and NEVER produces synthetic 'Dubai, GCC' or '<City>, GCC'.
    """
    raw = str(raw_location or "").strip()
    c_in = str(city or "").strip()
    co_in = str(country or "").strip()

    # Clean common label prefixes or pipe-joined contact noise
    raw = re.sub(r"^(?:Location|Address|Current\s+Location|Based\s+in|City)\s*[:\-]\s*", "", raw, flags=re.IGNORECASE).strip()
    if "|" in raw:
        raw = raw.split("|", 1)[0].strip()

    # Reject synthetic GCC country label
    if co_in.lower() == "gcc":
        co_in = ""

    if c_in or co_in:
        if c_in and not co_in:
            mapped = _GCC_CITY_TO_COUNTRY.get(c_in.lower())
            if mapped:
                c_in, co_in = mapped
        if co_in.lower() in _COUNTRY_ALIASES and co_in.lower() not in ("uae", "u.a.e", "u.a.e."):
            co_in = _COUNTRY_ALIASES[co_in.lower()]
        elif co_in.lower() in ("uae", "u.a.e", "u.a.e."):
            co_in = "UAE"
        formatted = ", ".join(part for part in (c_in, co_in) if part)
        return c_in, co_in, formatted

    if not raw:
        return "", "", ""

    # Handle comma-separated raw_location (e.g. "Abu Dhabi, United Arab Emirates" or "Dubai, GCC")
    if "," in raw:
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if len(parts) >= 2:
            parsed_city = parts[0]
            parsed_country = parts[-1]
            if parsed_country.lower() in ("gcc", "middle east"):
                mapped = _GCC_CITY_TO_COUNTRY.get(parsed_city.lower())
                if mapped:
                    parsed_city, parsed_country = mapped
                else:
                    parsed_country = _TARGET_COUNTRY_DEFAULT_NAME.get(str(target_country or "").upper(), "")
            formatted = ", ".join(part for part in (parsed_city, parsed_country) if part)
            return parsed_city, parsed_country, formatted

    # Handle dash-separated like "Dubai - UAE"
    dash_match = re.match(r"^([A-Za-z\s.'-]+?)\s*[-\u2013]\s*([A-Za-z\s.'-]+)$", raw)
    if dash_match:
        p_city = dash_match.group(1).strip()
        p_country = dash_match.group(2).strip()
        if p_city.lower() in _GCC_CITY_TO_COUNTRY or p_country.lower() in _COUNTRY_ALIASES:
            if p_country.lower() == "gcc":
                mapped = _GCC_CITY_TO_COUNTRY.get(p_city.lower())
                if mapped:
                    p_city, p_country = mapped
                else:
                    p_country = _TARGET_COUNTRY_DEFAULT_NAME.get(str(target_country or "").upper(), "")
            elif p_country.lower() in _COUNTRY_ALIASES:
                p_country = _COUNTRY_ALIASES[p_country.lower()]
            formatted = ", ".join(part for part in (p_city, p_country) if part)
            return p_city, p_country, formatted

    # Single token: check if it's a known GCC city or country
    raw_lower = raw.lower()
    if raw_lower in _GCC_CITY_TO_COUNTRY:
        mapped_city, mapped_country = _GCC_CITY_TO_COUNTRY[raw_lower]
        return mapped_city, mapped_country, f"{mapped_city}, {mapped_country}"
    if raw_lower in _COUNTRY_ALIASES:
        canonical_country = _COUNTRY_ALIASES[raw_lower]
        return "", canonical_country, canonical_country

    return raw, "", raw


def _split_details_to_bullets(raw_details: Any) -> list[str]:
    if isinstance(raw_details, list):
        return rejoin_wrapped_bullets([str(x) for x in raw_details if str(x or "").strip()])
    text = str(raw_details or "").strip()
    if not text:
        return []
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return rejoin_wrapped_bullets(raw_lines)


def _normalize_string_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in items:
        val = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(raw or ""))))
        val = re.sub(r"^[\s\-*•]+", "", val).strip()
        if not val or is_placeholder_text(val):
            continue
        k = val.lower()
        if k not in seen:
            seen.add(k)
            out.append(val)
    return out


def _normalize_personal_details(raw: Any) -> list[str]:
    items: list[str] = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            val = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(v or "")))).strip()
            key_lbl = normalize_resume_text(str(k or "").replace("_", " ")).strip().title()
            if val and not is_placeholder_text(val):
                items.append(f"{key_lbl}: {val}" if key_lbl else val)
        return items
    if isinstance(raw, list):
        return _normalize_string_list(raw)
    return []


def clean_role_metadata(entry: dict[str, Any], target_country: str = "AE") -> dict[str, Any]:
    """
    Normalizes a role dict, strips stacked parentheses (e.g. '(Caprice Holdings)(Nov 2024 - April 2025)(Japanese Restaurant)'),
    separates outlet/location from company name, and standardizes dates to 'Mon YYYY – Mon YYYY'.
    """
    raw_title = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(entry.get("job_title") or entry.get("title") or entry.get("role") or "")))
    ).strip()
    raw_company = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(entry.get("company") or entry.get("employer") or "")))
    ).strip()
    raw_outlet = normalize_resume_text(
        strip_placeholders(strip_white_label_artifacts(str(entry.get("outlet") or "")))
    ).strip()
    raw_city = normalize_resume_text(
        strip_white_label_artifacts(str(entry.get("city") or entry.get("location") or ""))
    ).strip()

    extracted_dates: list[str] = []
    extracted_outlets: list[str] = []

    def _consume_paren_groups(text_val: str, primary_company: str = "") -> str:
        groups = re.findall(r"\(([^()]{2,80})\)", text_val)
        cleaned_base = re.sub(r"\([^()]{2,80}\)", " ", text_val)
        cleaned_base = re.sub(r"\s{2,}", " ", cleaned_base).strip(" ,|-–—()")
        for grp in groups:
            g = grp.strip()
            if not g or is_placeholder_text(g):
                continue
            if _DATE_RANGE_SCAN_RE.search(g) or re.match(r"^(?:19|20)\d{2}\b", g):
                extracted_dates.append(normalize_duration_range(g))
            elif primary_company and g.lower() == primary_company.lower():
                continue
            elif re.search(r"(?:holdings|group|llc|ltd|inc|hotel|palace|resort|company)\b", g, re.IGNORECASE) and not cleaned_base:
                cleaned_base = g
            elif not cleaned_base and len(groups) == 1:
                cleaned_base = g
            else:
                extracted_outlets.append(g)
        return cleaned_base

    # First check stacked parens on company/title
    title = _consume_paren_groups(raw_title) if ")(" in raw_title or re.search(r"\([^()]+(?:19|20)\d{2}", raw_title) else raw_title.strip("()")
    company = _consume_paren_groups(raw_company, primary_company="") if ("(" in raw_company and ")" in raw_company) else raw_company.strip("()")

    if not company and extracted_outlets:
        # Promote first group if company ended up empty after stripping stacked parens
        first_cand = extracted_outlets.pop(0)
        company = first_cand

    outlet = raw_outlet.strip("()")
    for cand in extracted_outlets:
        if cand.lower() == company.lower():
            continue
        if cand.lower() in _GCC_CITY_TO_COUNTRY or cand.lower() in ("uae", "united arab emirates", "saudi arabia", "qatar"):
            if not raw_city:
                raw_city = cand
        elif not outlet:
            outlet = cand

    if raw_city.lower().endswith(", gcc"):
        _, _, raw_city = resolve_candidate_location(raw_location=raw_city, target_country=target_country)

    sd = normalize_date_token(entry.get("start_date") or "")
    ed = normalize_date_token(entry.get("end_date") or "")
    dur_raw = str(entry.get("duration") or "").strip()
    is_current = bool(entry.get("is_current"))

    if not dur_raw and extracted_dates:
        dur_raw = extracted_dates[0]

    norm_dur = normalize_duration_range(dur_raw) if dur_raw else ""
    if not norm_dur and (sd or ed or is_current):
        end_lbl = "Present" if is_current else ed
        norm_dur = " – ".join(p for p in (sd, end_lbl) if p)
    elif norm_dur and not (sd or ed):
        parts_d = [p.strip() for p in norm_dur.split("–", 1)]
        if len(parts_d) == 2:
            sd = parts_d[0]
            if parts_d[1].lower() == "present":
                ed = "Present"
                is_current = True
            else:
                ed = parts_d[1]

    if not is_current and ((ed and ed.lower() == "present") or (norm_dur and "present" in norm_dur.lower())):
        is_current = True

    if is_placeholder_text(title):
        title = ""
    if is_placeholder_text(company):
        company = ""
    if is_placeholder_text(outlet):
        outlet = ""

    return {
        "job_title": title,
        "company": company,
        "outlet": outlet or None,
        "city": raw_city or None,
        "start_date": sd or None,
        "end_date": ("Present" if is_current else ed) or None,
        "duration": norm_dur or None,
        "is_current": is_current,
    }


def split_dual_date_role_entry(entry: dict[str, Any], clean_summary: str = "", target_country: str = "AE") -> list[dict[str, Any]]:
    """
    Splits a single role block containing two distinct date ranges into two cleanly
    dated role entries (e.g. 'Sep 2025 - Mar 2026' and '2026 - Current').
    """
    meta = clean_role_metadata(entry, target_country=target_country)
    raw_bullets = entry.get("highlights")
    if not isinstance(raw_bullets, list) or not raw_bullets:
        raw_bullets = _split_details_to_bullets(entry.get("details") or entry.get("description") or "")
    raw_lines = [str(b) for b in raw_bullets if str(b or "").strip()]

    # Check if raw duration or header contains 2 distinct date ranges (e.g. "Sep 2025 - Mar 2026 / 2026 - Current")
    header_probe = " | ".join(
        p for p in (str(entry.get("duration") or ""), str(entry.get("job_title") or entry.get("title") or ""), str(entry.get("company") or ""))
        if p
    )
    range_matches = list(_DATE_RANGE_SCAN_RE.finditer(header_probe))

    # Also scan highlights for an embedded role+date transition line
    split_idx: int | None = None
    embedded_title = ""
    embedded_company = ""
    embedded_duration = ""
    for idx, ln in enumerate(raw_lines):
        if idx == 0:
            continue
        m_sub = _DATE_RANGE_SCAN_RE.search(ln)
        if m_sub and len(ln) <= 120 and not ln.strip().startswith(("http", "www")):
            split_idx = idx
            embedded_duration = normalize_duration_range(m_sub.group(0))
            leftover = ln[:m_sub.start()].strip(" |-–—,()")
            if "|" in leftover:
                l_parts = [x.strip() for x in leftover.split("|", 1) if x.strip()]
                embedded_title = l_parts[0]
                embedded_company = l_parts[1] if len(l_parts) > 1 else meta["company"]
            elif " at " in leftover.lower():
                t_c = re.split(r"\s+at\s+", leftover, maxsplit=1, flags=re.IGNORECASE)
                embedded_title = t_c[0].strip()
                embedded_company = t_c[1].strip() if len(t_c) > 1 else meta["company"]
            else:
                embedded_title = leftover or meta["job_title"]
                embedded_company = meta["company"]
            break

    if split_idx is not None and embedded_duration:
        first_highlights = clean_bullets(raw_lines[:split_idx], summary_text=clean_summary)
        second_highlights = clean_bullets(raw_lines[split_idx + 1:], summary_text=clean_summary)
        r1 = dict(meta)
        r1["highlights"] = first_highlights
        r2 = clean_role_metadata(
            {
                "job_title": embedded_title or meta["job_title"],
                "company": embedded_company or meta["company"],
                "outlet": meta.get("outlet"),
                "city": meta.get("city"),
                "duration": embedded_duration,
            },
            target_country=target_country,
        )
        r2["highlights"] = second_highlights
        return [r for r in (r1, r2) if r["job_title"] or r["company"] or r["highlights"]]

    highlights = clean_bullets(raw_lines, summary_text=clean_summary)
    if len(range_matches) >= 2:
        d1 = normalize_duration_range(range_matches[0].group(0))
        d2 = normalize_duration_range(range_matches[1].group(0))
        if d1 and d2 and d1 != d2:
            mid = max(1, len(highlights) // 2) if len(highlights) >= 2 else len(highlights)
            r1 = clean_role_metadata({**meta, "duration": d1, "start_date": "", "end_date": "", "is_current": "present" in d1.lower()}, target_country=target_country)
            r1["highlights"] = highlights[:mid]
            r2 = clean_role_metadata({**meta, "duration": d2, "start_date": "", "end_date": "", "is_current": "present" in d2.lower()}, target_country=target_country)
            r2["highlights"] = highlights[mid:]
            return [r for r in (r1, r2) if r["job_title"] or r["company"] or r["highlights"]]

    if not meta["job_title"] and not meta["company"] and not highlights:
        return []
    meta["highlights"] = highlights
    return [meta]


def format_work_role_two_lines(work_item: dict[str, Any]) -> tuple[str, str]:
    """
    Formats a single work role onto strictly 2 clean ATS lines:
      Line 1: 'Job Title — Company Name'
      Line 2: 'Outlet / Location | Mon YYYY – Mon YYYY'
    """
    meta = clean_role_metadata(work_item)
    title = meta["job_title"]
    company = meta["company"]
    outlet = (meta.get("outlet") or "").strip()
    city = (meta.get("city") or "").strip()
    dates = (meta.get("duration") or "").strip()

    if title and company:
        line1 = f"{title} — {company}"
    else:
        line1 = title or company

    loc_parts: list[str] = []
    if outlet and outlet.lower() != company.lower():
        loc_parts.append(outlet)
    if city and city.lower() not in (outlet.lower() if outlet else ""):
        loc_parts.append(city)
    loc_str = ", ".join(loc_parts)

    line2_parts = [p for p in (loc_str, dates) if p and not is_placeholder_text(p)]
    line2 = " | ".join(line2_parts)
    return line1, line2


def normalize_structured_cv(data: dict[str, Any]) -> dict[str, Any]:
    """
    Normalizes a StructuredCVDocument-compatible dictionary atomically:
    - removes white-label artifacts, placeholders, and kerning typos
    - resolves exact city/country/current_location without 'Dubai, GCC'
    - separates summary, core skills, languages, certifications, references,
      atomic work_history, and education_items.
    """
    if not isinstance(data, dict):
        return {}

    out: dict[str, Any] = dict(data)

    first_name = normalize_resume_text(strip_white_label_artifacts(str(out.get("first_name") or ""))).strip()
    last_name = normalize_resume_text(strip_white_label_artifacts(str(out.get("last_name") or ""))).strip()
    out["first_name"] = first_name
    out["last_name"] = last_name

    email = str(out.get("email") or "").strip() or None
    if email and is_internal_platform_email(email):
        email = ""
    out["email"] = email

    phone = str(out.get("phone") or "").strip()
    if phone == "+971 50 123 4567" and not out.get("_allow_mock_phone"):
        phone = ""
    out["phone"] = phone or None

    for url_field in ("linkedin_url", "portfolio_url"):
        raw_url = str(out.get(url_field) or "").strip()
        if raw_url and not re.match(r"^https?://", raw_url, re.IGNORECASE):
            raw_url = f"https://{raw_url.lstrip('/')}"
        out[url_field] = raw_url or None

    target_country = str(out.get("target_country") or "AE").strip().upper() or "AE"
    city, country, formatted_loc = resolve_candidate_location(
        raw_location=str(out.get("current_location") or ""),
        city=str(out.get("city") or ""),
        country=str(out.get("country") or ""),
        target_country=target_country,
    )
    out["city"] = city or None
    out["country"] = country or None
    out["current_location"] = formatted_loc or None
    out["target_country"] = target_country

    if out.get("target_job_title"):
        tjt = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(out["target_job_title"]))))
        out["target_job_title"] = None if is_placeholder_text(tjt) else tjt

    raw_summary = str(out.get("summary") or "").strip()
    clean_summary = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_summary)))
    if is_placeholder_text(clean_summary):
        clean_summary = ""
    out["summary"] = clean_summary or None

    raw_skills = _normalize_string_list(out.get("skills") or out.get("core_skills") or [])
    filtered_skills = [s for s in raw_skills if s.lower() not in _GENERIC_LOW_VALUE_SKILL_TAGS]
    out["skills"] = filtered_skills or raw_skills
    out["personal_details"] = _normalize_personal_details(out.get("personal_details") or [])
    out["languages"] = _normalize_string_list(out.get("languages") or [])
    out["certifications"] = _normalize_string_list(out.get("certifications") or [])
    out["references"] = _normalize_string_list(out.get("references") or [])

    raw_work = out.get("work_history") or out.get("experience_json")
    if not raw_work and isinstance(out.get("experience"), list):
        raw_work = out.get("experience")

    clean_work: list[dict[str, Any]] = []
    if isinstance(raw_work, list):
        for entry in raw_work:
            if not isinstance(entry, dict):
                continue
            job_title = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(str(entry.get("job_title") or entry.get("title") or entry.get("role") or "")))
            ).strip()
            company = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(str(entry.get("company") or entry.get("employer") or "")))
            ).strip()

            # Drop leaked non-work section blocks (e.g. Summary / Core Skills / Personal Details)
            if job_title.lower() in _NON_WORK_SECTION_TITLES:
                if job_title.lower() in {"summary", "professional summary", "career summary", "profile", "about", "about me"} and not out.get("summary"):
                    rescued = clean_bullets(_split_details_to_bullets(entry.get("highlights") or entry.get("details") or entry.get("description")))
                    if rescued:
                        clean_summary = " ".join(rescued)
                        out["summary"] = clean_summary
                continue

            split_roles = split_dual_date_role_entry(entry, clean_summary=clean_summary, target_country=target_country)
            clean_work.extend(split_roles)

    out["work_history"] = clean_work
    out["experience_json"] = [
        {
            "title": w["job_title"],
            "company": w["company"],
            "outlet": w.get("outlet"),
            "city": w["city"],
            "start_date": w["start_date"],
            "end_date": w["end_date"],
            "duration": w["duration"] or "",
            "is_current": w["is_current"],
            "highlights": w["highlights"],
            "details": "\n".join(w["highlights"]),
        }
        for w in clean_work
    ]

    raw_edu = out.get("education_items") or out.get("education_json")
    if not raw_edu and isinstance(out.get("education"), list):
        raw_edu = out.get("education")

    clean_edu: list[dict[str, Any]] = []
    if isinstance(raw_edu, list):
        for entry in raw_edu:
            if not isinstance(entry, dict):
                continue
            degree = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(str(entry.get("degree") or entry.get("qualification") or "")))
            ).strip()
            institution = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(str(entry.get("institution") or entry.get("school") or "")))
            ).strip()
            field_of_study = normalize_resume_text(
                strip_placeholders(strip_white_label_artifacts(str(entry.get("field_of_study") or "")))
            ).strip()
            year = normalize_resume_text(str(entry.get("year") or entry.get("graduation_year") or "")).strip()

            if is_placeholder_text(degree):
                degree = ""
            if is_placeholder_text(institution):
                institution = ""
            if is_placeholder_text(field_of_study):
                field_of_study = ""
            if is_placeholder_text(year):
                year = ""

            if not degree and not institution and not field_of_study:
                continue

            clean_edu.append(
                {
                    "degree": degree,
                    "institution": institution,
                    "year": year or None,
                    "field_of_study": field_of_study or None,
                }
            )

    out["education_items"] = clean_edu
    out["education_json"] = [
        {
            "degree": e["degree"],
            "institution": e["institution"],
            "year": e["year"] or "",
            "field_of_study": e["field_of_study"],
        }
        for e in clean_edu
    ]

    return out
