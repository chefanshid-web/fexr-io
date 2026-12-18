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
    - strips white-label artifacts, placeholders, and kerning typos
    - drops placeholders, empty/too-short items, summary duplicates, and dangling incomplete stubs
      ending in &, and, of, with, -, /, etc.
    - deduplicates case-insensitively while preserving order.
    """
    if not bullets:
        return []

    clean_summary = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(summary_text or "")))
    cleaned: list[str] = []
    seen: set[str] = set()

    for raw in bullets:
        if raw is None:
            continue
        item = str(raw).strip()
        item = re.sub(r"^[\s\-*•▪◦\u2013\u2014]+", "", item).strip()
        item = strip_white_label_artifacts(item)
        item = strip_placeholders(item)
        item = normalize_resume_text(item)
        item = re.sub(r"^[\s\-*•▪◦\u2013\u2014]+", "", item).strip()
        item = re.sub(r"[,;]+$", "", item).strip()

        if not item or len(item) < 3:
            continue
        if is_placeholder_text(item):
            continue
        if _DANGLING_BULLET_END_RE.search(item):
            continue
        if _is_summary_duplicate(item, clean_summary):
            continue

        dedup_key = " ".join(_content_words(item))
        if not dedup_key or dedup_key in seen:
            continue
        seen.add(dedup_key)
        cleaned.append(item)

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
        return [str(x) for x in raw_details if str(x or "").strip()]
    text = str(raw_details or "").strip()
    if not text:
        return []
    parts: list[str] = []
    for line in text.splitlines():
        sub_parts = re.split(r"\s*[•▪◦]\s*", line)
        for sp in sub_parts:
            sp = sp.strip()
            if sp:
                parts.append(sp)
    return parts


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

    out["skills"] = _normalize_string_list(out.get("skills") or out.get("core_skills") or [])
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

            if is_placeholder_text(job_title):
                job_title = ""
            if is_placeholder_text(company):
                company = ""

            entry_city = normalize_resume_text(strip_white_label_artifacts(str(entry.get("city") or entry.get("location") or ""))).strip()
            if entry_city.lower().endswith(", gcc"):
                _, _, entry_city = resolve_candidate_location(raw_location=entry_city, target_country=target_country)

            start_date = normalize_resume_text(str(entry.get("start_date") or "")).strip() or None
            end_date = normalize_resume_text(str(entry.get("end_date") or "")).strip() or None
            duration = normalize_resume_text(str(entry.get("duration") or "")).strip() or None
            is_current = bool(entry.get("is_current"))
            if not is_current and ((end_date and "present" in end_date.lower()) or (duration and "present" in duration.lower())):
                is_current = True

            raw_bullets = entry.get("highlights")
            if not isinstance(raw_bullets, list) or not raw_bullets:
                raw_bullets = _split_details_to_bullets(entry.get("details") or entry.get("description") or "")
            highlights = clean_bullets([str(b) for b in raw_bullets], summary_text=clean_summary)

            if not job_title and not company and not highlights:
                continue

            clean_work.append(
                {
                    "job_title": job_title,
                    "company": company,
                    "city": entry_city or None,
                    "start_date": start_date,
                    "end_date": end_date,
                    "duration": duration or (" – ".join(p for p in (start_date, "Present" if is_current else end_date) if p) or None),
                    "is_current": is_current,
                    "highlights": highlights,
                }
            )

    out["work_history"] = clean_work
    out["experience_json"] = [
        {
            "title": w["job_title"],
            "company": w["company"],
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
