"""
services/pdf_service.py
-----------------------
Professional PDF compilation engine for FLEXIR.AI application packages.
Generates ATS-optimized, high-contrast, clean typography PDFs for:
- Tailored ATS Resumes / CVs (strictly single-column, zero tables/photos)
- Tailored 1-Page STAR Cover Letters (with proportional headshot in letterhead)
- Assessment & Interview Prep Packs (Q&A)
- Executive Company & Role Intelligence Briefs
"""

from __future__ import annotations

import base64
import html
import io
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from services.candidate_verification import resolve_effective_photo_data
from services.cv_normalizer import (
    clean_bullets,
    clean_role_metadata,
    format_work_role_two_lines,
    is_internal_platform_email,
    is_placeholder_text,
    normalize_resume_text,
    normalize_structured_cv,
    resolve_candidate_location,
    strip_placeholders,
    strip_white_label_artifacts,
)

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except ImportError:
    arabic_reshaper = None
    bidi_get_display = None

logger = logging.getLogger(__name__)

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_ARABIC_FONTS_REGISTERED: Optional[Tuple[str, str]] = None
_DEJAVU_FAMILY_REGISTERED: Optional[Tuple[str, str, str, str]] = None

_URL_EMAIL_PROTECT_RE = re.compile(
    r"(?i)(?:https?://\S+|(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/\S+|[a-z0-9_.+-]+@[a-z0-9-]+\.[a-z0-9-.]+)"
)

_CANONICAL_SECTION_MAP: Dict[str, str] = {
    "professional summary": "summary",
    "executive summary": "summary",
    "career summary": "summary",
    "summary": "summary",
    "profile": "summary",
    "about": "summary",
    "about me": "summary",
    "core skills": "skills",
    "core competencies": "skills",
    "key competencies": "skills",
    "key skills": "skills",
    "technical skills": "skills",
    "skills": "skills",
    "competencies": "skills",
    "areas of expertise": "skills",
    "professional experience": "experience",
    "work experience": "experience",
    "employment history": "experience",
    "career history": "experience",
    "experience": "experience",
    "education": "education",
    "academic background": "education",
    "qualifications": "education",
    "education & training": "education",
    "languages": "languages",
    "language": "languages",
    "education & certification": "education",
    "education & certifications": "education",
    "personal details": "personal_details",
    "personal information": "personal_details",
    "certifications": "certifications",
    "certificates": "certifications",
    "licenses & certifications": "certifications",
    "certifications & licenses": "certifications",
    "references": "references",
    "reference": "references",
    "referees": "references",
}

_CANONICAL_SECTION_ORDER: Tuple[str, ...] = (
    "summary",
    "skills",
    "experience",
    "education",
    "personal_details",
    "languages",
    "references",
)

_CANONICAL_SECTION_TITLES_EN: Dict[str, str] = {
    "summary": "PROFESSIONAL SUMMARY",
    "skills": "CORE SKILLS",
    "experience": "PROFESSIONAL EXPERIENCE",
    "education": "EDUCATION & CERTIFICATION",
    "personal_details": "PERSONAL DETAILS",
    "languages": "LANGUAGES",
    "certifications": "CERTIFICATIONS",
    "references": "REFERENCE",
}

_CANONICAL_SECTION_TITLES_AR: Dict[str, str] = {
    "summary": "الملخص التنفيذي",
    "skills": "الكفاءات الأساسية",
    "experience": "الخبرات المهنية",
    "education": "التعليم والشهادات",
    "personal_details": "البيانات الشخصية",
    "languages": "اللغات",
    "certifications": "الشهادات المهنية",
    "references": "المراجع",
}


def _contains_arabic(text: str) -> bool:
    """Returns True if text contains any Arabic script characters."""
    return bool(text and _ARABIC_RE.search(text))


def _ensure_dejavu_font_family() -> Tuple[str, str, str, str]:
    """
    Registers the full Unicode DejaVuSans TTF font family (Regular, Bold, Oblique, BoldOblique)
    with ReportLab so <b>, <i>, bullets, en-dashes, accents, and currency symbols render cleanly.
    """
    global _DEJAVU_FAMILY_REGISTERED
    if _DEJAVU_FAMILY_REGISTERED is not None:
        return _DEJAVU_FAMILY_REGISTERED

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    search_dirs = [
        os.path.join(repo_root, "assets", "fonts"),
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/dejavu",
    ]
    try:
        import matplotlib  # type: ignore
        search_dirs.append(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf"))
    except Exception:
        pass

    for folder in search_dirs:
        reg = os.path.join(folder, "DejaVuSans.ttf")
        bold = os.path.join(folder, "DejaVuSans-Bold.ttf")
        ital = os.path.join(folder, "DejaVuSans-Oblique.ttf")
        bold_ital = os.path.join(folder, "DejaVuSans-BoldOblique.ttf")
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("DejaVuSans", reg))
                pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", bold))
                ital_name = "DejaVuSans-Oblique" if os.path.exists(ital) else "DejaVuSans"
                bold_ital_name = "DejaVuSans-BoldOblique" if os.path.exists(bold_ital) else "DejaVuSans-Bold"
                if os.path.exists(ital):
                    pdfmetrics.registerFont(TTFont("DejaVuSans-Oblique", ital))
                if os.path.exists(bold_ital):
                    pdfmetrics.registerFont(TTFont("DejaVuSans-BoldOblique", bold_ital))
                pdfmetrics.registerFontFamily(
                    "DejaVuSans",
                    normal="DejaVuSans",
                    bold="DejaVuSans-Bold",
                    italic=ital_name,
                    boldItalic=bold_ital_name,
                )
                _DEJAVU_FAMILY_REGISTERED = ("DejaVuSans", "DejaVuSans-Bold", ital_name, bold_ital_name)
                return _DEJAVU_FAMILY_REGISTERED
            except Exception as exc:
                logger.warning(f"Failed to register DejaVuSans font family from {folder}: {exc}")

    _DEJAVU_FAMILY_REGISTERED = ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique")
    return _DEJAVU_FAMILY_REGISTERED


def _ensure_arabic_fonts() -> Tuple[str, str]:
    """Registers an Arabic-capable TrueType font pair (regular, bold) for ReportLab."""
    global _ARABIC_FONTS_REGISTERED
    if _ARABIC_FONTS_REGISTERED is not None:
        return _ARABIC_FONTS_REGISTERED

    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/tahomabd.ttf"),
        ("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"),
        ("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg_path, bold_path in candidates:
        if os.path.exists(reg_path):
            try:
                pdfmetrics.registerFont(TTFont("ArabicSans", reg_path))
                if os.path.exists(bold_path):
                    pdfmetrics.registerFont(TTFont("ArabicSans-Bold", bold_path))
                    _ARABIC_FONTS_REGISTERED = ("ArabicSans", "ArabicSans-Bold")
                else:
                    _ARABIC_FONTS_REGISTERED = ("ArabicSans", "ArabicSans")
                return _ARABIC_FONTS_REGISTERED
            except Exception as exc:
                logger.warning(f"Failed to register Arabic TTF {reg_path}: {exc}")

    _ARABIC_FONTS_REGISTERED = ("Helvetica", "Helvetica-Bold")
    return _ARABIC_FONTS_REGISTERED


def _reshape_arabic_logical(text: str) -> str:
    """Reshapes Arabic glyphs while preserving logical reading order for line-wrapping."""
    if not text or not _contains_arabic(text):
        return text
    if arabic_reshaper is not None:
        try:
            return arabic_reshaper.reshape(text)
        except Exception as exc:
            logger.debug(f"Arabic reshape fallback: {exc}")
    return text


def _apply_bidi_line(line_text: str) -> str:
    """Applies Unicode BiDi ordering to a single already-wrapped visual line."""
    if not line_text or bidi_get_display is None:
        return line_text
    try:
        return bidi_get_display(line_text, base_dir="R")
    except TypeError:
        try:
            return bidi_get_display(line_text)
        except Exception:
            return line_text
    except Exception:
        return line_text


class RTLParagraph(Paragraph):
    """
    ReportLab Paragraph that wraps Arabic text in logical order first and applies
    Unicode BiDi visual reordering per wrapped line during draw, preventing
    reversed multi-line paragraph wrapping.
    """

    def draw(self) -> None:
        bl = getattr(self, "blPara", None)
        if bl is not None and not getattr(bl, "_rtl_bidi_applied", False):
            lines = getattr(bl, "lines", None)
            kind = getattr(bl, "kind", 0)
            if lines:
                if kind == 0:
                    new_lines = []
                    for item in lines:
                        if isinstance(item, tuple) and len(item) == 2:
                            extra_space, words = item
                            joined = " ".join(words)
                            reordered = _apply_bidi_line(joined)
                            new_lines.append((extra_space, reordered.split(" ") if reordered else []))
                        else:
                            new_lines.append(item)
                    bl.lines = new_lines
                else:
                    for frag_line in lines:
                        frags = getattr(frag_line, "words", None)
                        if not frags:
                            continue
                        for frag in frags:
                            if getattr(frag, "text", ""):
                                frag.text = _apply_bidi_line(frag.text)
                        if len(frags) > 1:
                            frag_line.words = list(reversed(frags))
            bl._rtl_bidi_applied = True
        super().draw()


class CleanWhiteLabelCanvas(canvas.Canvas):
    """Clean white-label canvas with zero watermarks, zero branding, and zero internal footers."""
    pass


def _strip_white_label_artifacts(text: str) -> str:
    """Delegates white-label and placeholder cleanup to services.cv_normalizer."""
    if not text:
        return ""
    cleaned = strip_white_label_artifacts(text)
    cleaned = strip_placeholders(cleaned)
    return cleaned


def _clean_candidate_name(name: str) -> str:
    """Strips internal admin/super-admin role tags from candidate display names without corrupting real titles."""
    if not name:
        return "Candidate"
    cleaned = strip_white_label_artifacts(str(name))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
    return cleaned or "Candidate"


def _clean_label_text(text: str) -> str:
    """Cleans non-name metadata labels (target_role, target_company) without stripping valid words like Member."""
    if not text:
        return ""
    cleaned = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(text))))
    return "" if is_placeholder_text(cleaned) else cleaned


def _sanitize_markdown_text(text: str, shape_arabic: bool = False) -> str:
    """Escapes HTML entities and converts inline markdown into ReportLab XML safely."""
    if not text:
        return ""

    s = str(text).strip()
    # Strip accidental LaTeX delimiters
    s = re.sub(r"\\\((.+?)\\\)", r"\1", s)
    s = re.sub(r"\\\[(.+?)\\\]", r"\1", s)
    s = s.replace(r"\%", "%").replace(r"\$", "$").replace(r"\&", "&").replace(r"\_", "_").replace(r"\#", "#")

    if shape_arabic and _contains_arabic(s):
        plain = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", s)
        plain = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", plain)
        plain = re.sub(r"\*\*(.+?)\*\*", r"\1", plain)
        plain = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", plain)
        plain = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", plain)
        plain = plain.replace("`", "")
        return html.escape(_reshape_arabic_logical(plain))

    # Protect URLs and email addresses before markdown emphasis substitution
    tokens: List[str] = []

    def _protect(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(m.group(0))
        return f"@@RLTOK{idx}@@"

    # Convert [label](url) links before protecting bare URLs
    link_tokens: List[Tuple[str, str]] = []

    def _protect_link(m: re.Match[str]) -> str:
        idx = len(link_tokens)
        link_tokens.append((m.group(1), m.group(2)))
        return f"@@RLLINK{idx}@@"

    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _protect_link, s)
    s = _URL_EMAIL_PROTECT_RE.sub(_protect, s)

    s = html.escape(s)
    # Bold+Italic ***text***
    s = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", s)
    # Bold **text**
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    # Italic *text* or word-bounded _text_ (never corrupts _slug_ inside identifiers/URLs)
    s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", s)
    s = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", s)
    # Code `text`
    s = re.sub(r"`(.+?)`", r'<font name="Courier" color="#0f766e">\1</font>', s)

    for idx, tok in enumerate(tokens):
        s = s.replace(f"@@RLTOK{idx}@@", html.escape(tok))
    for idx, (label, url) in enumerate(link_tokens):
        safe_url = html.escape(url, quote=True)
        safe_label = html.escape(label)
        s = s.replace(f"@@RLLINK{idx}@@", f'<link href="{safe_url}" color="#1d4ed8">{safe_label}</link>')

    return s


def _make_paragraph(text: str, style: ParagraphStyle, is_rtl: bool = False) -> Paragraph:
    """Instantiates RTLParagraph for Arabic text and standard Paragraph for LTR."""
    if is_rtl:
        return RTLParagraph(text, style)
    return Paragraph(text, style)


def _make_hr(color_hex: str = "#cbd5e1", thickness: float = 0.75, space_before: float = 1, space_after: float = 4) -> HRFlowable:
    hr = HRFlowable(
        width="100%",
        thickness=thickness,
        color=colors.HexColor(color_hex),
        spaceBefore=space_before,
        spaceAfter=space_after,
    )
    hr.keepWithNext = True
    return hr


def _get_styles(body_size: float = 9.0, compact_scale: float = 1.0) -> Any:
    """Builds a cohesive, ATS-friendly typography stylesheet (DejaVuSans Unicode + RTL Arabic)."""
    styles = getSampleStyleSheet()
    ar_reg, ar_bold = _ensure_arabic_fonts()
    dj_reg, dj_bold, dj_ital, _dj_bi = _ensure_dejavu_font_family()
    scale = max(0.75, min(1.15, float(compact_scale or 1.0)))
    b_sz = float(body_size or 9.0)
    b_lead = round(max(b_sz + 2.2, b_sz * (1.35 if scale >= 0.95 else 1.24)), 2)

    styles.add(ParagraphStyle(
        name="CVName",
        parent=styles["Heading1"],
        fontName=dj_bold,
        fontSize=round(16.5 * scale, 1),
        leading=round(20 * scale, 1),
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=round(2 * scale, 1),
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="CVNameRTL",
        parent=styles["Heading1"],
        fontName=ar_bold,
        fontSize=17,
        leading=23,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="CVSubTitle",
        parent=styles["Normal"],
        fontName=dj_bold,
        fontSize=round(10 * scale, 1),
        leading=round(13 * scale, 1),
        textColor=colors.HexColor("#1d4ed8"),
        spaceAfter=round(2 * scale, 1),
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="CVSubTitleRTL",
        parent=styles["Normal"],
        fontName=ar_bold,
        fontSize=10.5,
        leading=14.5,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1d4ed8"),
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="CVContact",
        parent=styles["Normal"],
        fontName=dj_reg,
        fontSize=round(max(8.0, b_sz - 0.8), 1),
        leading=round(max(10.5, b_sz + 2.0), 1),
        textColor=colors.HexColor("#475569"),
        spaceAfter=round(4 * scale, 1),
    ))

    styles.add(ParagraphStyle(
        name="CVContactRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9,
        leading=13,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#475569"),
        spaceAfter=5,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeader",
        parent=styles["Heading2"],
        fontName=dj_bold,
        fontSize=round(max(9.5, b_sz + 1.0), 1),
        leading=round(max(12.0, b_sz + 3.5), 1),
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=round(7 * scale, 1),
        spaceAfter=round(1.5 * scale, 1),
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeaderRTL",
        parent=styles["Heading2"],
        fontName=ar_bold,
        fontSize=11,
        leading=15.5,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=8,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubSectionHeader",
        parent=styles["Heading3"],
        fontName=dj_bold,
        fontSize=round(max(9.0, b_sz + 0.3), 1),
        leading=round(max(11.5, b_sz + 2.5), 1),
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=round(4.5 * scale, 1),
        spaceAfter=0.5,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubSectionHeaderRTL",
        parent=styles["Heading3"],
        fontName=ar_bold,
        fontSize=10,
        leading=14,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=5,
        spaceAfter=0.5,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubRoleMeta",
        parent=styles["Normal"],
        fontName=dj_ital,
        fontSize=round(max(8.0, b_sz - 0.8), 1),
        leading=round(max(10.5, b_sz + 1.8), 1),
        textColor=colors.HexColor("#475569"),
        spaceBefore=0,
        spaceAfter=round(1.5 * scale, 1),
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubRoleMetaRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9,
        leading=13,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#475569"),
        spaceBefore=0,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="BodyATS",
        parent=styles["Normal"],
        fontName=dj_reg,
        fontSize=b_sz,
        leading=b_lead,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=round(2.5 * scale, 1),
    ))

    styles.add(ParagraphStyle(
        name="BodyATSRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9.5,
        leading=14.5,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="CoverBodyATS",
        parent=styles["Normal"],
        fontName=dj_reg,
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        name="CoverBodyATSRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=10,
        leading=15,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        name="BulletATS",
        parent=styles["Normal"],
        fontName=dj_reg,
        fontSize=b_sz,
        leading=round(max(b_sz + 2.0, b_lead - 0.5), 2),
        textColor=colors.HexColor("#1e293b"),
        leftIndent=14,
        firstLineIndent=-10,
        spaceAfter=round(1.8 * scale, 1),
    ))

    styles.add(ParagraphStyle(
        name="BulletATSRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9.5,
        leading=14.5,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        rightIndent=12,
        spaceAfter=2.5,
    ))

    styles.add(ParagraphStyle(
        name="CardQuestion",
        parent=styles["Normal"],
        fontName=dj_bold,
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1e3a8a"),
        spaceAfter=3,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="BadgeText",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#047857"),
    ))

    return styles


def _is_role_header_line(line: str) -> bool:
    """Detects markdown role/subsection header lines (e.g. '### ...' or '**Role** | Company | Dates')."""
    s = line.strip()
    if not s:
        return False
    if s.startswith("### "):
        return True
    if s.startswith("- ") or s.startswith("* ") or s.startswith("• "):
        return False
    if s.startswith("**") and s.endswith("**") and len(s) > 4:
        return True
    if s.startswith("**") and ("|" in s or "—" in s or "–" in s or " - " in s):
        return True
    return False


def _strip_role_heading_markers(line: str) -> str:
    s = line.strip()
    if s.startswith("### "):
        s = s[4:].strip()
    return s


def _looks_like_contact_line(line: str) -> bool:
    s = line.strip()
    return ("@" in s or "http" in s.lower() or "linkedin" in s.lower() or ("|" in s and not s.startswith("**")))


def _clean_bullets_preserving_bold(raw_bullets: List[str], summary_text: str = "") -> List[str]:
    """Runs cv_normalizer.clean_bullets without letting leading '*' stripping corrupt '**bold**' markers."""
    if not raw_bullets:
        return []
    protected: List[str] = []
    for item in raw_bullets:
        s = str(item or "").strip()
        if s:
            protected.append(s.replace("**", "BOLDMARKTOK"))
    cleaned = clean_bullets(protected, summary_text=summary_text)
    out: List[str] = []
    for item in cleaned:
        restored = item.replace("BOLDMARKTOK", "**").strip()
        if restored.count("**") % 2 == 1:
            restored = restored.replace("**", "")
        bare = restored.replace("**", "").strip()
        if bare and not is_placeholder_text(bare):
            out.append(restored)
    return out


def _build_cv_markdown_sections(raw_text: str, candidate_name: str = "") -> Dict[str, Any]:
    """
    Parses raw CV markdown into structured ATS sections while preserving bilingual/custom
    sections cleanly and removing placeholders, white-label leaks, and summary duplicates.
    Shared by both PDF and DOCX renderers.
    """
    cleaned = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_text or "")))
    lines = cleaned.splitlines()

    header_name = ""
    header_name_from_h1 = False
    header_subtitles: List[str] = []
    header_contacts: List[str] = []
    pre_section_body: List[str] = []

    sections: List[Dict[str, Any]] = []
    current_sec: Optional[Dict[str, Any]] = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if current_sec is not None:
                current_sec["lines"].append("")
            continue

        # Divider lines inside CV are unnecessary when sections have underlines
        if line in ("---", "___", "***") or re.match(r"^[-_=]{3,}$", line):
            continue

        if line.startswith("# "):
            cand = line[2:].strip()
            if not header_name_from_h1 and not is_placeholder_text(cand):
                if header_name:
                    pre_section_body.insert(0, header_name)
                header_name = _clean_candidate_name(cand)
                header_name_from_h1 = True
            continue

        is_h2 = line.startswith("## ")
        bare_heading = line[3:].strip() if is_h2 else ""
        bare_key = re.sub(r"[\s:*_]+$", "", bare_heading).strip().lower() if is_h2 else ""

        # Also recognize plain ALL-CAPS canonical headings on their own line
        plain_upper_key = re.sub(r"[:]+$", "", line).strip().lower()
        if not is_h2 and line.isupper() and plain_upper_key in _CANONICAL_SECTION_MAP:
            is_h2 = True
            bare_heading = line.rstrip(":").strip()
            bare_key = plain_upper_key

        if is_h2:
            canon = _CANONICAL_SECTION_MAP.get(bare_key)
            current_sec = {
                "canonical": canon,
                "title": _CANONICAL_SECTION_TITLES_EN[canon] if canon else bare_heading,
                "lines": [],
            }
            sections.append(current_sec)
            continue

        if current_sec is None:
            if not header_name and not line.startswith(("- ", "* ", "• ", "### ", "**")) and not _looks_like_contact_line(line):
                header_name = _clean_candidate_name(line)
            elif _looks_like_contact_line(line):
                # Normalize location segment inside pipe-delimited contact line if needed
                parts = [p.strip() for p in line.split("|") if p.strip()]
                norm_parts: List[str] = []
                for idx, p in enumerate(parts):
                    if idx == 0 and p.lower().endswith(", gcc"):
                        _, _, p = resolve_candidate_location(raw_location=p)
                    if p and not is_placeholder_text(p):
                        norm_parts.append(p)
                if norm_parts:
                    header_contacts.append(" | ".join(norm_parts))
            elif line.startswith("- ") or line.startswith("* ") or line.startswith("• "):
                pre_section_body.append(line)
            elif not header_subtitles and not header_contacts and _is_role_header_line(line):
                header_subtitles.append(line)
            else:
                pre_section_body.append(line)
        else:
            current_sec["lines"].append(line)

    if not header_name and candidate_name and candidate_name.strip().lower() != "candidate":
        header_name = _clean_candidate_name(candidate_name)

    # Group canonical sections and keep custom/Arabic sections
    canon_buckets: Dict[str, List[str]] = {k: [] for k in (*_CANONICAL_SECTION_ORDER, "certifications")}
    extra_sections: List[Dict[str, Any]] = []

    for sec in sections:
        canon = sec["canonical"]
        sec_lines = [ln for ln in sec["lines"] if ln.strip()]
        if not sec_lines:
            continue
        if canon in canon_buckets:
            canon_buckets[canon].extend(sec_lines)
        elif canon is None:
            extra_sections.append({"title": sec["title"], "lines": sec_lines})

    # Extract clean summary text first so experience bullets never duplicate summary
    summary_lines = [
        re.sub(r"^[-*•]\s+", "", ln).strip()
        for ln in canon_buckets["summary"]
        if ln.strip() and not is_placeholder_text(ln)
    ]
    summary_text = " ".join(summary_lines).strip()

    # Clean education lines (drop all placeholders)
    clean_edu_lines: List[str] = []
    for ln in canon_buckets["education"]:
        bare = re.sub(r"^[#*\-•\s]+", "", ln).strip()
        bare = re.sub(r"^\*\*|\*\*$", "", bare).strip()
        if not bare or is_placeholder_text(bare):
            continue
        clean_edu_lines.append(ln)

    # Clean skills / languages / certifications
    def _clean_simple_section(raw_lines: List[str]) -> List[str]:
        out_ln: List[str] = []
        for ln in raw_lines:
            bare = re.sub(r"^[#*\-•\s]+", "", ln).strip()
            if not bare or is_placeholder_text(bare):
                continue
            out_ln.append(ln)
        return out_ln

    # Group experience into atomic roles: list of {"header": Optional[str], "bullets": List[str], "paragraphs": List[str]}
    def _group_role_blocks(raw_lines: List[str], dedup_summary: str = "") -> List[Dict[str, Any]]:
        blocks: List[Dict[str, Any]] = []
        current_block: Optional[Dict[str, Any]] = None

        for ln in raw_lines:
            s = ln.strip()
            if not s:
                continue
            if _is_role_header_line(s):
                title_clean = _strip_role_heading_markers(s)
                if is_placeholder_text(title_clean.strip("* ")):
                    continue
                current_block = {"header": title_clean, "bullets": [], "paragraphs": []}
                blocks.append(current_block)
            elif s.startswith("- ") or s.startswith("* ") or s.startswith("• "):
                cleaned_b = _clean_bullets_preserving_bold([s[2:].strip()], summary_text=dedup_summary)
                if not cleaned_b:
                    continue
                if current_block is None:
                    current_block = {"header": None, "bullets": [], "paragraphs": []}
                    blocks.append(current_block)
                current_block["bullets"].extend(cleaned_b)
            else:
                if is_placeholder_text(s):
                    continue
                if dedup_summary and not _clean_bullets_preserving_bold([s], summary_text=dedup_summary):
                    continue
                if current_block is None:
                    current_block = {"header": None, "bullets": [], "paragraphs": []}
                    blocks.append(current_block)
                current_block["paragraphs"].append(s)

        return [
            blk for blk in blocks
            if blk["header"] or blk["bullets"] or blk["paragraphs"]
        ]

    skills_cleaned = _clean_simple_section(canon_buckets["skills"])
    if skills_cleaned:
        header_subtitles = [
            s for s in header_subtitles
            if s.count("•") < 2 and "gcc regional experience" not in s.lower()
        ]

    return {
        "header_name": header_name,
        "header_subtitles": header_subtitles,
        "header_contacts": header_contacts,
        "pre_section_body": pre_section_body,
        "summary": summary_text,
        "skills_lines": skills_cleaned,
        "experience_blocks": _group_role_blocks(canon_buckets["experience"], dedup_summary=summary_text),
        "education_blocks": _group_role_blocks(clean_edu_lines, dedup_summary=""),
        "personal_details_lines": _clean_simple_section(canon_buckets["personal_details"]),
        "languages_lines": _clean_simple_section(canon_buckets["languages"]),
        "certifications_lines": _clean_simple_section(canon_buckets["certifications"]),
        "references_lines": _clean_simple_section(canon_buckets["references"]),
        "extra_sections": extra_sections,
        "group_role_blocks_fn": _group_role_blocks,
    }


def _structured_cv_has_content(norm: Dict[str, Any]) -> bool:
    return bool(
        norm.get("summary")
        or norm.get("skills")
        or norm.get("work_history")
        or norm.get("education_items")
        or norm.get("personal_details")
        or norm.get("languages")
        or norm.get("certifications")
        or norm.get("references")
    )


def _format_work_role_header(work_item: Dict[str, Any]) -> str:
    """Formats 'Job Title | Company — Location | Start Date – End Date' omitting empty parts."""
    title = (work_item.get("job_title") or work_item.get("title") or "").strip()
    company = (work_item.get("company") or "").strip()
    loc = (work_item.get("city") or work_item.get("location") or "").strip()
    start = (work_item.get("start_date") or "").strip()
    end = "Present" if work_item.get("is_current") else (work_item.get("end_date") or "").strip()

    if start and end:
        dates = f"{start} – {end}"
    elif work_item.get("duration"):
        dates = str(work_item.get("duration") or "").strip()
    else:
        dates = start or end

    if company and loc:
        comp_loc = f"{company} — {loc}"
    else:
        comp_loc = company or loc

    parts = [p for p in (title, comp_loc, dates) if p and not is_placeholder_text(p)]
    return " | ".join(parts)


def _format_education_line(edu_item: Dict[str, Any]) -> str:
    degree = (edu_item.get("degree") or "").strip()
    field = (edu_item.get("field_of_study") or "").strip()
    inst = (edu_item.get("institution") or "").strip()
    year = (edu_item.get("year") or "").strip()

    if field and field.lower() not in degree.lower():
        deg_full = f"{degree} in {field}" if degree else field
    else:
        deg_full = degree

    parts = [p for p in (deg_full, inst, year) if p and not is_placeholder_text(p)]
    return " | ".join(parts)


def _build_pdf_section_flowables(
    title: str,
    body_flowables: List[Any],
    styles: Any,
    is_rtl: bool = False,
) -> List[Any]:
    """Emits SectionHeader + HRFlowable + body flowables flatly; keepWithNext chains prevent heading orphans."""
    if not body_flowables:
        return []
    title_text = _sanitize_markdown_text(title if is_rtl else title.upper(), shape_arabic=is_rtl)
    heading = _make_paragraph(title_text, styles["SectionHeaderRTL" if is_rtl else "SectionHeader"], is_rtl=is_rtl)
    hr = _make_hr()
    return [heading, hr, *body_flowables]


def _header_text_to_two_lines(header_text: str) -> Tuple[str, str]:
    """Normalizes markdown role header string into 2 crisp ATS lines: (Title — Company, Outlet/Loc | Dates)."""
    s = strip_placeholders(strip_white_label_artifacts(str(header_text or "").replace("**", "").strip()))
    if not s:
        return "", ""
    parts = [p.strip() for p in s.split("|") if p.strip()]
    if len(parts) >= 2:
        t_part = parts[0]
        c_part = parts[1] if len(parts) >= 2 else ""
        d_part = parts[2] if len(parts) >= 3 else ""
        if len(parts) == 2 and re.search(r"\b(?:19|20)\d{2}|present\b", parts[1], re.IGNORECASE):
            d_part = parts[1]
            c_part = ""
            if "—" in t_part or " at " in t_part.lower():
                spl = re.split(r"\s*(?:—|\bat\b)\s*", t_part, maxsplit=1, flags=re.IGNORECASE)
                t_part = spl[0].strip()
                c_part = spl[1].strip() if len(spl) > 1 else ""
        city_part = ""
        if "—" in c_part:
            cl = [x.strip() for x in c_part.split("—", 1) if x.strip()]
            c_part = cl[0]
            city_part = cl[1] if len(cl) > 1 else ""
        return format_work_role_two_lines(
            {"job_title": t_part, "company": c_part, "city": city_part, "duration": d_part}
        )
    if _is_role_header_line(header_text) and (" at " in s.lower() or "—" in s or "(" in s):
        m_at = re.match(r"^(.+?)\s+at\s+([^()\n]+?)(?:\s*\(([^()]+)\))?$", s, flags=re.IGNORECASE)
        if m_at:
            return format_work_role_two_lines(
                {"job_title": m_at.group(1), "company": m_at.group(2), "duration": m_at.group(3) or ""}
            )
    meta = clean_role_metadata({"job_title": s})
    if meta["company"] or meta["duration"] or meta["outlet"]:
        return format_work_role_two_lines(meta)
    return s, ""


def _build_pdf_role_flowable(
    header_text: Optional[str],
    bullets: List[str],
    paragraphs: List[str],
    styles: Any,
    meta_text: Optional[str] = None,
) -> List[Any]:
    """Builds natural-flowing flowables for 2-line role headers (keepWithNext) + clean '• ' bullet list."""
    role_items: List[Any] = []
    line1 = (header_text or "").strip()
    line2 = (meta_text or "").strip()
    if line1 and meta_text is None:
        line1, line2 = _header_text_to_two_lines(line1)

    if line1:
        is_rtl = _contains_arabic(line1)
        role_txt = _sanitize_markdown_text(line1, shape_arabic=is_rtl)
        role_items.append(
            _make_paragraph(role_txt, styles["SubSectionHeaderRTL" if is_rtl else "SubSectionHeader"], is_rtl=is_rtl)
        )
    if line2:
        is_rtl = _contains_arabic(line2)
        meta_txt = _sanitize_markdown_text(line2, shape_arabic=is_rtl)
        role_items.append(
            _make_paragraph(meta_txt, styles["SubRoleMetaRTL" if is_rtl else "SubRoleMeta"], is_rtl=is_rtl)
        )

    for p_str in paragraphs:
        is_rtl = _contains_arabic(p_str)
        p_txt = _sanitize_markdown_text(p_str.rstrip(), shape_arabic=is_rtl)
        role_items.append(_make_paragraph(p_txt, styles["BodyATSRTL" if is_rtl else "BodyATS"], is_rtl=is_rtl))

    for b_str in bullets:
        clean_b = str(b_str or "").strip()
        if not clean_b:
            continue
        is_rtl = _contains_arabic(clean_b)
        b_txt = _sanitize_markdown_text(clean_b, shape_arabic=is_rtl)
        if is_rtl:
            logical_b = f"\u2022 {b_txt}"
            role_items.append(_make_paragraph(logical_b, styles["BulletATSRTL"], is_rtl=True))
        else:
            role_items.append(_make_paragraph(f"&bull; {b_txt}", styles["BulletATS"], is_rtl=False))

    return role_items


def _structured_cv_to_pdf_flowables(
    norm: Dict[str, Any],
    styles: Any,
    candidate_name: str = "",
    language: str = "",
) -> List[Any]:
    """Renders a normalized StructuredCVDocument dict to deterministic single-column PDF flowables."""
    flowables: List[Any] = []

    full_name = f"{norm.get('first_name') or ''} {norm.get('last_name') or ''}".strip()
    if not full_name and candidate_name and candidate_name.strip().lower() != "candidate":
        full_name = _clean_candidate_name(candidate_name)

    if full_name:
        is_rtl = _contains_arabic(full_name)
        flowables.append(
            _make_paragraph(
                _sanitize_markdown_text(full_name, shape_arabic=is_rtl),
                styles["CVNameRTL" if is_rtl else "CVName"],
                is_rtl=is_rtl,
            )
        )

    if norm.get("_show_headline") and norm.get("target_job_title"):
        hl_txt = str(norm["target_job_title"]).strip()
        if hl_txt and not is_placeholder_text(hl_txt):
            is_rtl = _contains_arabic(hl_txt)
            flowables.append(
                _make_paragraph(
                    _sanitize_markdown_text(hl_txt, shape_arabic=is_rtl),
                    styles["CVSubTitleRTL" if is_rtl else "CVSubTitle"],
                    is_rtl=is_rtl,
                )
            )

    contact_parts = [
        str(p).strip()
        for p in (
            norm.get("current_location") or "",
            norm.get("phone") or "",
            norm.get("email") or "",
            norm.get("linkedin_url") or "",
        )
        if p and str(p).strip()
    ]
    if contact_parts:
        contact_line = " | ".join(contact_parts)
        is_rtl = _contains_arabic(contact_line)
        flowables.append(
            _make_paragraph(
                _sanitize_markdown_text(contact_line, shape_arabic=is_rtl),
                styles["CVContactRTL" if is_rtl else "CVContact"],
                is_rtl=is_rtl,
            )
        )

    is_ar_doc = (language or "").strip().lower() == "ar" or (
        _contains_arabic(norm.get("summary") or "")
        and not re.search(r"[A-Za-z]{4,}", norm.get("summary") or "")
    )
    titles = _CANONICAL_SECTION_TITLES_AR if is_ar_doc else _CANONICAL_SECTION_TITLES_EN

    # 2. PROFESSIONAL SUMMARY
    summary = (norm.get("summary") or "").strip()
    if summary and not is_placeholder_text(summary):
        is_rtl = _contains_arabic(summary)
        sum_p = _make_paragraph(
            _sanitize_markdown_text(summary, shape_arabic=is_rtl),
            styles["BodyATSRTL" if is_rtl else "BodyATS"],
            is_rtl=is_rtl,
        )
        flowables.extend(_build_pdf_section_flowables(titles["summary"], [sum_p], styles, is_rtl=is_ar_doc or is_rtl))

    # 3. CORE SKILLS
    skills = [s for s in (norm.get("skills") or []) if s and not is_placeholder_text(s)]
    if skills:
        skills_str = " \u2022 ".join(skills)
        is_rtl = _contains_arabic(skills_str)
        sk_p = _make_paragraph(
            _sanitize_markdown_text(skills_str, shape_arabic=is_rtl),
            styles["BodyATSRTL" if is_rtl else "BodyATS"],
            is_rtl=is_rtl,
        )
        flowables.extend(_build_pdf_section_flowables(titles["skills"], [sk_p], styles, is_rtl=is_ar_doc or is_rtl))

    # 4. PROFESSIONAL EXPERIENCE (2-line role headers + crisp '• ' bullets)
    work_items = norm.get("work_history") or []
    exp_flowables: List[Any] = []
    for w in work_items:
        line1, line2 = format_work_role_two_lines(w)
        bullets = _clean_bullets_preserving_bold([str(b) for b in (w.get("highlights") or [])], summary_text=summary)
        if not line1 and not line2 and not bullets:
            continue
        exp_flowables.extend(_build_pdf_role_flowable(line1 or None, bullets, [], styles, meta_text=line2 or ""))
    if exp_flowables:
        flowables.extend(_build_pdf_section_flowables(titles["experience"], exp_flowables, styles, is_rtl=is_ar_doc))

    # 5. EDUCATION & CERTIFICATION
    edu_items = norm.get("education_items") or []
    certs = [c for c in (norm.get("certifications") or []) if c and not is_placeholder_text(c)]
    edu_cert_flowables: List[Any] = []
    for e in edu_items:
        edu_line = _format_education_line(e)
        if not edu_line:
            continue
        is_rtl = _contains_arabic(edu_line)
        edu_cert_flowables.append(
            _make_paragraph(
                _sanitize_markdown_text(f"**{edu_line}**", shape_arabic=is_rtl),
                styles["BodyATSRTL" if is_rtl else "BodyATS"],
                is_rtl=is_rtl,
            )
        )
        sup_line = str(e.get("supporting_line") or "").strip() if isinstance(e, dict) else ""
        if sup_line:
            s_rtl = _contains_arabic(sup_line)
            edu_cert_flowables.append(
                _make_paragraph(
                    _sanitize_markdown_text(sup_line, shape_arabic=s_rtl),
                    styles["SubRoleMetaRTL" if s_rtl else "SubRoleMeta"],
                    is_rtl=s_rtl,
                )
            )
    for c in certs:
        c_clean = str(c or "").strip()
        if not c_clean:
            continue
        is_rtl = _contains_arabic(c_clean)
        c_txt = _sanitize_markdown_text(c_clean, shape_arabic=is_rtl)
        if is_rtl:
            edu_cert_flowables.append(_make_paragraph(f"\u2022 {c_txt}", styles["BulletATSRTL"], is_rtl=True))
        else:
            edu_cert_flowables.append(_make_paragraph(f"&bull; {c_txt}", styles["BulletATS"], is_rtl=False))
    if edu_cert_flowables:
        flowables.extend(_build_pdf_section_flowables(titles["education"], edu_cert_flowables, styles, is_rtl=is_ar_doc))

    # 6. PERSONAL DETAILS (optional, only if present)
    p_details = [pd for pd in (norm.get("personal_details") or []) if pd and not is_placeholder_text(pd)]
    if p_details:
        pd_flowables: List[Any] = []
        for pd in p_details:
            is_rtl = _contains_arabic(pd)
            pd_txt = _sanitize_markdown_text(str(pd).strip(), shape_arabic=is_rtl)
            if is_rtl:
                pd_flowables.append(_make_paragraph(f"\u2022 {pd_txt}", styles["BulletATSRTL"], is_rtl=True))
            else:
                pd_flowables.append(_make_paragraph(f"&bull; {pd_txt}", styles["BulletATS"], is_rtl=False))
        flowables.extend(_build_pdf_section_flowables(titles["personal_details"], pd_flowables, styles, is_rtl=is_ar_doc))

    # 7. LANGUAGES (optional, only if present)
    langs = [l for l in (norm.get("languages") or []) if l and not is_placeholder_text(l)]
    if langs:
        lang_str = " \u2022 ".join(langs)
        is_rtl = _contains_arabic(lang_str)
        lang_p = _make_paragraph(
            _sanitize_markdown_text(lang_str, shape_arabic=is_rtl),
            styles["BodyATSRTL" if is_rtl else "BodyATS"],
            is_rtl=is_rtl,
        )
        flowables.extend(_build_pdf_section_flowables(titles["languages"], [lang_p], styles, is_rtl=is_ar_doc or is_rtl))

    # 8. REFERENCE (optional, only if present)
    refs = [r for r in (norm.get("references") or []) if r and not is_placeholder_text(r)]
    if refs:
        ref_str = " | ".join(refs) if len(refs) <= 2 and all(len(r) <= 45 for r in refs) else ""
        if ref_str:
            is_rtl = _contains_arabic(ref_str)
            ref_p = _make_paragraph(
                _sanitize_markdown_text(ref_str, shape_arabic=is_rtl),
                styles["BodyATSRTL" if is_rtl else "BodyATS"],
                is_rtl=is_rtl,
            )
            flowables.extend(_build_pdf_section_flowables(titles["references"], [ref_p], styles, is_rtl=is_ar_doc or is_rtl))
        else:
            ref_flowables: List[Any] = []
            for r in refs:
                is_rtl = _contains_arabic(r)
                r_txt = _sanitize_markdown_text(str(r).strip(), shape_arabic=is_rtl)
                ref_flowables.append(
                    _make_paragraph(
                        f"\u2022 {r_txt}" if is_rtl else f"&bull; {r_txt}",
                        styles["BulletATSRTL" if is_rtl else "BulletATS"],
                        is_rtl=is_rtl,
                    )
                )
            flowables.extend(_build_pdf_section_flowables(titles["references"], ref_flowables, styles, is_rtl=is_ar_doc))

    return flowables


def _parsed_sections_to_pdf_flowables(
    parsed: Dict[str, Any],
    styles: Any,
    include_header: bool = True,
    extra_only: bool = False,
) -> List[Any]:
    """Converts _build_cv_markdown_sections output into single-column ATS PDF flowables."""
    flowables: List[Any] = []

    if include_header and not extra_only:
        if parsed["header_name"]:
            is_rtl = _contains_arabic(parsed["header_name"])
            flowables.append(
                _make_paragraph(
                    _sanitize_markdown_text(parsed["header_name"], shape_arabic=is_rtl),
                    styles["CVNameRTL" if is_rtl else "CVName"],
                    is_rtl=is_rtl,
                )
            )
        for sub in parsed["header_subtitles"]:
            is_rtl = _contains_arabic(sub)
            flowables.append(
                _make_paragraph(
                    _sanitize_markdown_text(sub, shape_arabic=is_rtl),
                    styles["CVSubTitleRTL" if is_rtl else "CVSubTitle"],
                    is_rtl=is_rtl,
                )
            )
        for contact in parsed["header_contacts"]:
            is_rtl = _contains_arabic(contact)
            flowables.append(
                _make_paragraph(
                    _sanitize_markdown_text(contact, shape_arabic=is_rtl),
                    styles["CVContactRTL" if is_rtl else "CVContact"],
                    is_rtl=is_rtl,
                )
            )
        for ln in parsed["pre_section_body"]:
            s = ln.strip()
            if s.startswith("- ") or s.startswith("* ") or s.startswith("• "):
                b_raw = s[2:].strip()
                is_rtl = _contains_arabic(b_raw)
                b_txt = _sanitize_markdown_text(b_raw, shape_arabic=is_rtl)
                flowables.append(
                    _make_paragraph(
                        f"\u2022  {b_txt}" if is_rtl else f"&bull;&nbsp;&nbsp;{b_txt}",
                        styles["BulletATSRTL" if is_rtl else "BulletATS"],
                        is_rtl=is_rtl,
                    )
                )
            else:
                is_rtl = _contains_arabic(s)
                flowables.append(
                    _make_paragraph(
                        _sanitize_markdown_text(s, shape_arabic=is_rtl),
                        styles["BodyATSRTL" if is_rtl else "BodyATS"],
                        is_rtl=is_rtl,
                    )
                )

    if not extra_only:
        # 2. PROFESSIONAL SUMMARY
        if parsed["summary"]:
            is_rtl = _contains_arabic(parsed["summary"])
            sum_p = _make_paragraph(
                _sanitize_markdown_text(parsed["summary"], shape_arabic=is_rtl),
                styles["BodyATSRTL" if is_rtl else "BodyATS"],
                is_rtl=is_rtl,
            )
            flowables.extend(_build_pdf_section_flowables("PROFESSIONAL SUMMARY", [sum_p], styles, is_rtl=is_rtl))

        # 3. CORE SKILLS
        if parsed["skills_lines"]:
            sk_flowables: List[Any] = []
            for ln in parsed["skills_lines"]:
                s = ln.strip()
                if s.startswith("- ") or s.startswith("* ") or s.startswith("• "):
                    raw_b = s[2:].strip()
                    is_rtl = _contains_arabic(raw_b)
                    b_txt = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
                    sk_flowables.append(
                        _make_paragraph(
                            f"\u2022  {b_txt}" if is_rtl else f"&bull;&nbsp;&nbsp;{b_txt}",
                            styles["BulletATSRTL" if is_rtl else "BulletATS"],
                            is_rtl=is_rtl,
                        )
                    )
                else:
                    is_rtl = _contains_arabic(s)
                    sk_flowables.append(
                        _make_paragraph(
                            _sanitize_markdown_text(s, shape_arabic=is_rtl),
                            styles["BodyATSRTL" if is_rtl else "BodyATS"],
                            is_rtl=is_rtl,
                        )
                    )
            flowables.extend(_build_pdf_section_flowables("CORE SKILLS", sk_flowables, styles))

        # 4. PROFESSIONAL EXPERIENCE
        if parsed["experience_blocks"]:
            exp_flowables: List[Any] = []
            for blk in parsed["experience_blocks"]:
                exp_flowables.extend(
                    _build_pdf_role_flowable(blk["header"], blk["bullets"], blk["paragraphs"], styles)
                )
            flowables.extend(_build_pdf_section_flowables("PROFESSIONAL EXPERIENCE", exp_flowables, styles))

        # 5. EDUCATION & CERTIFICATION
        edu_cert_flowables: List[Any] = []
        if parsed["education_blocks"]:
            for blk in parsed["education_blocks"]:
                edu_cert_flowables.extend(
                    _build_pdf_role_flowable(blk["header"], blk["bullets"], blk["paragraphs"], styles, meta_text="")
                )
        if parsed["certifications_lines"]:
            for ln in parsed["certifications_lines"]:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if not raw_b:
                    continue
                is_rtl = _contains_arabic(raw_b)
                b_txt = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
                edu_cert_flowables.append(
                    _make_paragraph(
                        f"\u2022 {b_txt}" if is_rtl else f"&bull; {b_txt}",
                        styles["BulletATSRTL" if is_rtl else "BulletATS"],
                        is_rtl=is_rtl,
                    )
                )
        if edu_cert_flowables:
            flowables.extend(_build_pdf_section_flowables("EDUCATION & CERTIFICATION", edu_cert_flowables, styles))

        # 6. PERSONAL DETAILS (only if present)
        if parsed.get("personal_details_lines"):
            pd_flowables: List[Any] = []
            for ln in parsed["personal_details_lines"]:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if not raw_b:
                    continue
                is_rtl = _contains_arabic(raw_b)
                b_txt = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
                pd_flowables.append(
                    _make_paragraph(
                        f"\u2022 {b_txt}" if is_rtl else f"&bull; {b_txt}",
                        styles["BulletATSRTL" if is_rtl else "BulletATS"],
                        is_rtl=is_rtl,
                    )
                )
            if pd_flowables:
                flowables.extend(_build_pdf_section_flowables("PERSONAL DETAILS", pd_flowables, styles))

        # 7. LANGUAGES (only if present)
        if parsed["languages_lines"]:
            lang_flowables: List[Any] = []
            for ln in parsed["languages_lines"]:
                s = ln.strip()
                if s.startswith("- ") or s.startswith("* ") or s.startswith("• "):
                    raw_b = s[2:].strip()
                    is_rtl = _contains_arabic(raw_b)
                    b_txt = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
                    lang_flowables.append(
                        _make_paragraph(
                            f"\u2022 {b_txt}" if is_rtl else f"&bull; {b_txt}",
                            styles["BulletATSRTL" if is_rtl else "BulletATS"],
                            is_rtl=is_rtl,
                        )
                    )
                else:
                    is_rtl = _contains_arabic(s)
                    lang_flowables.append(
                        _make_paragraph(
                            _sanitize_markdown_text(s, shape_arabic=is_rtl),
                            styles["BodyATSRTL" if is_rtl else "BodyATS"],
                            is_rtl=is_rtl,
                        )
                    )
            flowables.extend(_build_pdf_section_flowables("LANGUAGES", lang_flowables, styles))

        # 8. REFERENCE (only if present)
        if parsed.get("references_lines"):
            ref_flowables: List[Any] = []
            for ln in parsed["references_lines"]:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if not raw_b:
                    continue
                is_rtl = _contains_arabic(raw_b)
                b_txt = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
                ref_flowables.append(
                    _make_paragraph(
                        f"\u2022 {b_txt}" if is_rtl else f"&bull; {b_txt}",
                        styles["BulletATSRTL" if is_rtl else "BulletATS"],
                        is_rtl=is_rtl,
                    )
                )
            if ref_flowables:
                flowables.extend(_build_pdf_section_flowables("REFERENCE", ref_flowables, styles))

    # Extra / Arabic / Bilingual sections
    group_fn = parsed["group_role_blocks_fn"]
    for extra in parsed["extra_sections"]:
        sec_title = extra["title"]
        sec_is_rtl = _contains_arabic(sec_title)
        blocks = group_fn(extra["lines"], dedup_summary="")
        sec_flowables: List[Any] = []
        for blk in blocks:
            sec_flowables.extend(
                _build_pdf_role_flowable(blk["header"], blk["bullets"], blk["paragraphs"], styles)
            )
        if sec_flowables:
            flowables.extend(_build_pdf_section_flowables(sec_title, sec_flowables, styles, is_rtl=sec_is_rtl))

    return flowables


def markdown_to_flowables(raw_text: str, doc_type: str = "cv") -> List[Any]:
    """Converts structured markdown into ReportLab Platypus flowables with keepWithNext chaining."""
    styles = _get_styles()
    cleaned_raw = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(raw_text or "")))
    if doc_type == "cv":
        parsed = _build_cv_markdown_sections(cleaned_raw)
        return _parsed_sections_to_pdf_flowables(parsed, styles, include_header=True)

    flowables: List[Any] = []
    lines = cleaned_raw.splitlines()
    i = 0
    total = len(lines)
    body_style_ltr = "CoverBodyATS" if doc_type == "cover_letter" else "BodyATS"
    body_style_rtl = "CoverBodyATSRTL" if doc_type == "cover_letter" else "BodyATSRTL"

    while i < total:
        line = lines[i].strip()
        i += 1

        if not line:
            if flowables and not isinstance(flowables[-1], (Spacer, HRFlowable)):
                flowables.append(Spacer(1, 3))
            continue

        if line.startswith("# "):
            raw_h1 = line[2:].strip()
            is_rtl = _contains_arabic(raw_h1)
            text = _sanitize_markdown_text(raw_h1, shape_arabic=is_rtl)
            flowables.append(_make_paragraph(text, styles["CVNameRTL" if is_rtl else "CVName"], is_rtl=is_rtl))
            continue

        if line.startswith("## "):
            heading_raw = line[3:].strip()
            is_rtl = _contains_arabic(heading_raw)
            heading_text = _sanitize_markdown_text(
                heading_raw if is_rtl else heading_raw.upper(),
                shape_arabic=is_rtl,
            )
            heading_p = _make_paragraph(heading_text, styles["SectionHeaderRTL" if is_rtl else "SectionHeader"], is_rtl=is_rtl)
            hr = _make_hr()
            flowables.extend([heading_p, hr])
            continue

        if _is_role_header_line(line):
            sub_raw = _strip_role_heading_markers(line)
            is_rtl = _contains_arabic(sub_raw)
            role_items: List[Any] = [
                _make_paragraph(
                    _sanitize_markdown_text(sub_raw, shape_arabic=is_rtl),
                    styles["SubSectionHeaderRTL" if is_rtl else "SubSectionHeader"],
                    is_rtl=is_rtl,
                )
            ]
            while i < total and lines[i].strip().startswith(("- ", "* ", "• ")):
                b_raw = lines[i].strip()[2:].strip()
                i += 1
                b_rtl = _contains_arabic(b_raw)
                b_txt = _sanitize_markdown_text(b_raw, shape_arabic=b_rtl)
                role_items.append(
                    _make_paragraph(
                        f"\u2022  {b_txt}" if b_rtl else f"&bull;&nbsp;&nbsp;{b_txt}",
                        styles["BulletATSRTL" if b_rtl else "BulletATS"],
                        is_rtl=b_rtl,
                    )
                )
            flowables.extend(role_items)
            continue

        if line.startswith("---") or line.startswith("___") or line == "***":
            flowables.append(_make_hr("#e2e8f0", thickness=0.5, space_before=3, space_after=3))
            continue

        if line.startswith("* ") or line.startswith("- ") or line.startswith("• "):
            raw_b = line[2:].strip()
            is_rtl = _contains_arabic(raw_b)
            bullet_body = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
            flowables.append(
                _make_paragraph(
                    f"\u2022  {bullet_body}" if is_rtl else f"&bull;&nbsp;&nbsp;{bullet_body}",
                    styles["BulletATSRTL" if is_rtl else "BulletATS"],
                    is_rtl=is_rtl,
                )
            )
            continue

        is_rtl = _contains_arabic(line)
        p_text = _sanitize_markdown_text(line, shape_arabic=is_rtl)
        flowables.append(
            _make_paragraph(p_text, styles[body_style_rtl if is_rtl else body_style_ltr], is_rtl=is_rtl)
        )

    return flowables


def _render_cv_pdf_pass(
    cv_markdown: str,
    candidate_name: str,
    cv_data: Optional[dict],
    body_size: float,
    compact_scale: float,
    margin_in: float,
) -> bytes:
    buf = io.BytesIO()
    margin = margin_in * inch
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
    )
    styles = _get_styles(body_size=body_size, compact_scale=compact_scale)
    flowables: List[Any] = []

    if isinstance(cv_data, dict) and cv_data:
        if cv_data.get("_pre_normalized"):
            norm = dict(cv_data)
        else:
            norm = normalize_structured_cv(cv_data)
            # Preserve display URL & supporting_line overrides when explicitly provided
            if cv_data.get("_show_headline"):
                norm["_show_headline"] = True
            if cv_data.get("_clean_display_urls") and "linkedin_url" in cv_data:
                norm["linkedin_url"] = cv_data["linkedin_url"]
        if _structured_cv_has_content(norm):
            flowables = _structured_cv_to_pdf_flowables(
                norm,
                styles,
                candidate_name=candidate_name,
                language=str(cv_data.get("language") or ""),
            )
            if cv_markdown and _contains_arabic(cv_markdown) and not _contains_arabic(json.dumps(norm, ensure_ascii=False)):
                parsed_extra = _build_cv_markdown_sections(cv_markdown, candidate_name=candidate_name)
                flowables.extend(_parsed_sections_to_pdf_flowables(parsed_extra, styles, include_header=False, extra_only=True))

    if not flowables:
        parsed = _build_cv_markdown_sections(cv_markdown or "", candidate_name=candidate_name)
        flowables = _parsed_sections_to_pdf_flowables(parsed, styles, include_header=True)

    if not flowables:
        clean_name = _clean_candidate_name(candidate_name)
        flowables.append(_make_paragraph(_sanitize_markdown_text(clean_name), styles["CVName"]))

    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


def generate_cv_pdf(
    cv_markdown: str = "",
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    ats_score: Optional[int] = None,
    cv_data: Optional[dict] = None,
    page_mode: str = "2-page",
) -> bytes:
    """
    Compiles the tailored CV into a 100% white-label, strictly single-column ATS PDF document.
    Zero tables, zero text boxes, zero columns, zero photos.
    Supports page_mode='1-page' with deterministic vertical auto-fit loop (10.5pt down to 9.0pt floor).
    """
    mode_clean = (page_mode or "2-page").strip().lower()
    if mode_clean == "1-page":
        import pypdf
        # Deterministic 1-page vertical auto-fit loop: body 10.5pt -> 10.0pt -> 9.5pt -> 9.0pt floor
        attempts = (
            (10.5, 1.0, 0.52),
            (10.0, 0.95, 0.48),
            (9.5, 0.90, 0.45),
            (9.0, 0.85, 0.42),
        )
        last_bytes = b""
        for b_sz, scale, margin_in in attempts:
            last_bytes = _render_cv_pdf_pass(
                cv_markdown=cv_markdown,
                candidate_name=candidate_name,
                cv_data=cv_data,
                body_size=b_sz,
                compact_scale=scale,
                margin_in=margin_in,
            )
            try:
                num_pages = len(pypdf.PdfReader(io.BytesIO(last_bytes)).pages)
            except Exception:
                num_pages = 1
            if num_pages <= 1:
                return last_bytes
        return last_bytes

    base_body = 10.0 if (isinstance(cv_data, dict) and cv_data.get("_pre_normalized")) else 9.0
    return _render_cv_pdf_pass(
        cv_markdown=cv_markdown,
        candidate_name=candidate_name,
        cv_data=cv_data,
        body_size=base_body,
        compact_scale=1.0,
        margin_in=0.58,
    )


def generate_cover_letter_pdf(
    letter_markdown: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    photo_data: Optional[str] = None,
    candidate_location: str = "",
    candidate_phone: str = "",
    candidate_email: str = "",
    photo_mode: Optional[str] = None,
) -> bytes:
    """Compiles the tailored STAR Cover Letter into a crisp 1-page white-label executive letter PDF."""
    if (photo_mode or "").strip().lower() == "none":
        photo_data = None
    elif photo_data and (
        str(photo_data).strip().lower().startswith(("http://", "https://"))
        or "data:image" in str(photo_data).lower()
        or "unsplash" in str(photo_data).lower()
        or "pexels" in str(photo_data).lower()
        or "ai-generated" in str(photo_data).lower()
    ):
        photo_data = resolve_effective_photo_data(photo_mode, photo_data)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=32,
        bottomMargin=32,
    )

    flowables: List[Any] = []
    styles = _get_styles()
    clean_name = _clean_candidate_name(candidate_name)
    clean_role = _clean_label_text(target_role)
    if clean_role.lower() == "candidate":
        clean_role = ""
    clean_company = _clean_label_text(target_company)

    resolved_loc = ""
    if candidate_location:
        _, _, resolved_loc = resolve_candidate_location(raw_location=candidate_location)
    clean_phone = (candidate_phone or "").strip()
    if clean_phone == "+971 50 123 4567":
        clean_phone = ""
    clean_email = (candidate_email or "").strip()
    if is_internal_platform_email(clean_email):
        clean_email = ""
    contact_line = " | ".join(p for p in (resolved_loc, clean_phone, clean_email) if p)

    photo_img = None
    if photo_data:
        try:
            from reportlab.platypus import Image as RLImage
            raw_b64 = photo_data.split(",")[-1] if "," in photo_data else photo_data
            img_bytes = base64.b64decode(raw_b64)
            img_io = io.BytesIO(img_bytes)
            photo_img = RLImage(img_io, width=54, height=68, kind="proportional")
        except Exception as e:
            logger.debug(f"Could not render photo in cover letter PDF: {e}")

    name_is_rtl = _contains_arabic(clean_name)
    header_blocks: List[Any] = [
        _make_paragraph(
            _sanitize_markdown_text(clean_name, shape_arabic=name_is_rtl)
            if name_is_rtl
            else f"<b>{_sanitize_markdown_text(clean_name)}</b>",
            styles["CVNameRTL" if name_is_rtl else "CVName"],
            is_rtl=name_is_rtl,
        )
    ]
    if clean_role:
        role_is_rtl = _contains_arabic(clean_role)
        header_blocks.append(
            _make_paragraph(
                _sanitize_markdown_text(clean_role, shape_arabic=role_is_rtl),
                styles["CVSubTitleRTL" if role_is_rtl else "CVSubTitle"],
                is_rtl=role_is_rtl,
            )
        )
    if contact_line:
        c_is_rtl = _contains_arabic(contact_line)
        header_blocks.append(
            _make_paragraph(
                _sanitize_markdown_text(contact_line, shape_arabic=c_is_rtl),
                styles["CVContactRTL" if c_is_rtl else "CVContact"],
                is_rtl=c_is_rtl,
            )
        )
    if clean_company and clean_company.lower() not in ("target employer", "company"):
        target_line = f"Application for {clean_role} at {clean_company}" if clean_role else f"To: Hiring Team, {clean_company}"
        t_is_rtl = _contains_arabic(target_line)
        header_blocks.append(
            _make_paragraph(
                _sanitize_markdown_text(target_line, shape_arabic=t_is_rtl),
                styles["CVContactRTL" if t_is_rtl else "CVContact"],
                is_rtl=t_is_rtl,
            )
        )

    if photo_img:
        usable_w = letter[0] - 80
        photo_col_w = 64
        if name_is_rtl:
            header_table = Table([[photo_img, header_blocks]], colWidths=[photo_col_w, usable_w - photo_col_w])
            header_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (0, 0), "LEFT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
        else:
            header_table = Table([[header_blocks, photo_img]], colWidths=[usable_w - photo_col_w, photo_col_w])
            header_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
        flowables.append(header_table)
    else:
        flowables.extend(header_blocks)

    flowables.append(_make_hr("#cbd5e1", thickness=0.75, space_before=3, space_after=10))

    cleaned_letter = normalize_resume_text(strip_placeholders(strip_white_label_artifacts(letter_markdown or "")))
    # Strip duplicate H1 name if letter_markdown begins with `# Candidate Name`
    letter_lines = cleaned_letter.splitlines()
    if letter_lines and letter_lines[0].strip().startswith("# "):
        first_h1 = _clean_candidate_name(letter_lines[0].strip()[2:])
        if first_h1.lower() == clean_name.lower():
            cleaned_letter = "\n".join(letter_lines[1:]).strip()

    flowables.extend(markdown_to_flowables(cleaned_letter, doc_type="cover_letter"))

    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


def _scrub_prep_text(val: Any) -> str:
    return normalize_resume_text(strip_placeholders(strip_white_label_artifacts(str(val or ""))))


def generate_prep_pack_pdf(
    prep_content: str,
    target_role: str = "Target Position",
    target_company: str = "Target Employer",
) -> bytes:
    """Compiles the Assessment & STAR Interview Prep Pack into a structured study guide PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=42,
    )

    styles = _get_styles()
    flowables: List[Any] = []

    clean_role = _clean_label_text(target_role) or "Target Position"
    clean_company = _clean_label_text(target_company) or "Target Employer"

    flowables.append(Paragraph("<b>INTERVIEW &amp; ASSESSMENT PREPARATION PACK</b>", styles["CVName"]))
    flowables.append(
        Paragraph(
            f"Tailored for <b>{_sanitize_markdown_text(clean_role)}</b> at <b>{_sanitize_markdown_text(clean_company)}</b>",
            styles["CVSubTitle"],
        )
    )
    flowables.append(_make_hr("#1d4ed8", thickness=1, space_before=4, space_after=10))

    parsed = None
    try:
        parsed = json.loads(prep_content)
    except Exception:
        pass

    if isinstance(parsed, dict):
        # 1. STAR Answers
        star_list = parsed.get("star_interview_answers", [])
        if star_list:
            p1_intro = [
                Paragraph("<b>PART 1: STAR BEHAVIORAL INTERVIEW RESPONSES</b>", styles["SectionHeader"]),
                Paragraph(
                    "Master these high-impact situational stories aligned specifically with this department's operational standards.",
                    styles["BodyATS"],
                ),
                Spacer(1, 6),
            ]
            flowables.append(KeepTogether(p1_intro))

            for idx, item in enumerate(star_list, 1):
                if not isinstance(item, dict):
                    continue
                card_flowables: List[Any] = []
                q = _scrub_prep_text(item.get("question") or f"Scenario Question {idx}")
                q_rtl = _contains_arabic(q)
                card_flowables.append(
                    _make_paragraph(
                        f"<b>Q{idx}: {_sanitize_markdown_text(q, shape_arabic=q_rtl)}</b>",
                        styles["CardQuestion"],
                        is_rtl=q_rtl,
                    )
                )
                for label, key in (("Situation", "situation"), ("Task", "task"), ("Action", "action"), ("Result", "result")):
                    val = _scrub_prep_text(item.get(key) or "")
                    if val:
                        v_rtl = _contains_arabic(val)
                        card_flowables.append(
                            _make_paragraph(
                                f"<b>{label}:</b> {_sanitize_markdown_text(val, shape_arabic=v_rtl)}",
                                styles["BodyATSRTL" if v_rtl else "BodyATS"],
                                is_rtl=v_rtl,
                            )
                        )
                card_flowables.append(Spacer(1, 6))
                flowables.append(KeepTogether(card_flowables))

        # 2. Mock Assessment Questions
        mock_list = parsed.get("mock_assessment_questions", [])
        if mock_list:
            flowables.append(Spacer(1, 8))
            flowables.append(KeepTogether([
                Paragraph("<b>PART 2: COMMON ASSESSMENT QUESTIONS &amp; STRATEGY</b>", styles["SectionHeader"]),
                Paragraph(
                    "Typical role-specific assessment hurdles and key talking points to secure top evaluator scoring.",
                    styles["BodyATS"],
                ),
                Spacer(1, 6),
            ]))

            for idx, item in enumerate(mock_list, 1):
                card_flowables = []
                if isinstance(item, dict):
                    q = _scrub_prep_text(item.get("question") or f"Assessment Question {idx}")
                    ideal = _scrub_prep_text(item.get("ideal_answer") or item.get("answer") or "")
                    notes = _scrub_prep_text(item.get("evaluation_focus") or item.get("notes") or "")
                    q_rtl = _contains_arabic(q)
                    card_flowables.append(
                        _make_paragraph(
                            f"<b>Assessment Q{idx}: {_sanitize_markdown_text(q, shape_arabic=q_rtl)}</b>",
                            styles["CardQuestion"],
                            is_rtl=q_rtl,
                        )
                    )
                    if ideal:
                        i_rtl = _contains_arabic(ideal)
                        card_flowables.append(
                            _make_paragraph(
                                f"<b>Recommended Approach:</b> {_sanitize_markdown_text(ideal, shape_arabic=i_rtl)}",
                                styles["BodyATSRTL" if i_rtl else "BodyATS"],
                                is_rtl=i_rtl,
                            )
                        )
                    if notes:
                        n_rtl = _contains_arabic(notes)
                        card_flowables.append(
                            _make_paragraph(
                                f"<i>Evaluator Focus: {_sanitize_markdown_text(notes, shape_arabic=n_rtl)}</i>",
                                styles["BodyATSRTL" if n_rtl else "BodyATS"],
                                is_rtl=n_rtl,
                            )
                        )
                else:
                    txt = _scrub_prep_text(item)
                    t_rtl = _contains_arabic(txt)
                    card_flowables.append(
                        _make_paragraph(
                            f"\u2022  {_sanitize_markdown_text(txt, shape_arabic=t_rtl)}" if t_rtl else f"&bull;&nbsp;&nbsp;{_sanitize_markdown_text(txt)}",
                            styles["BulletATSRTL" if t_rtl else "BulletATS"],
                            is_rtl=t_rtl,
                        )
                    )
                card_flowables.append(Spacer(1, 5))
                flowables.append(KeepTogether(card_flowables))

        # 3. Coaching Tips
        tips = parsed.get("coaching_tips", [])
        if tips:
            flowables.append(Spacer(1, 8))
            tip_flowables: List[Any] = [
                Paragraph("<b>PART 3: EXECUTIVE COACHING &amp; TALKING POINTS</b>", styles["SectionHeader"]),
            ]
            for tip in tips:
                t_clean = _scrub_prep_text(tip)
                if not t_clean:
                    continue
                t_rtl = _contains_arabic(t_clean)
                tip_flowables.append(
                    _make_paragraph(
                        f"\u2022  {_sanitize_markdown_text(t_clean, shape_arabic=t_rtl)}" if t_rtl else f"&bull;&nbsp;&nbsp;{_sanitize_markdown_text(t_clean)}",
                        styles["BulletATSRTL" if t_rtl else "BulletATS"],
                        is_rtl=t_rtl,
                    )
                )
            flowables.append(KeepTogether(tip_flowables[:6]))
            flowables.extend(tip_flowables[6:])

        # 4. UAE Salary Benchmark & Counter-Offer Negotiation Script
        sal = parsed.get("salary_negotiation")
        if isinstance(sal, dict) and sal:
            flowables.append(Spacer(1, 8))
            sal_flowables: List[Any] = [
                Paragraph("<b>PART 4: UAE SALARY BENCHMARK &amp; COUNTER-OFFER NEGOTIATION SCRIPT</b>", styles["SectionHeader"]),
            ]
            for label, key in (
                ("Benchmark Package Range", "benchmark_range_aed"),
                ("UAE Allowance Structure", "recommended_split"),
                ("Counter-Offer Negotiation Script", "counter_offer_script"),
            ):
                val = _scrub_prep_text(sal.get(key) or "")
                if val:
                    v_rtl = _contains_arabic(val)
                    sal_flowables.append(
                        _make_paragraph(
                            f"<b>{label}:</b> {_sanitize_markdown_text(val, shape_arabic=v_rtl)}",
                            styles["BodyATSRTL" if v_rtl else "BodyATS"],
                            is_rtl=v_rtl,
                        )
                    )
            flowables.append(KeepTogether(sal_flowables))
    else:
        flowables.extend(markdown_to_flowables(_strip_white_label_artifacts(prep_content), doc_type="prep_pack"))

    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


def generate_brief_pdf(
    brief_markdown: str,
    target_role: str = "",
    target_company: str = "",
) -> bytes:
    """Compiles the Executive Company & Role Intelligence Brief into a dossier PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36,
    )

    flowables = markdown_to_flowables(_strip_white_label_artifacts(brief_markdown), doc_type="brief")
    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


def generate_asset_pdf(
    asset_type: str,
    content_text: str,
    target_role: str = "",
    target_company: str = "",
    candidate_name: str = "Candidate",
    ats_score: Optional[int] = None,
    photo_data: Optional[str] = None,
    cv_data: Optional[dict] = None,
    candidate_location: str = "",
    candidate_phone: str = "",
    candidate_email: str = "",
    candidate_linkedin: str = "",
    photo_mode: Optional[str] = None,
) -> bytes:
    """Universal dispatcher for generating a PDF from an asset type."""
    asset_lower = (asset_type or "").lower().strip()
    if asset_lower == "cv":
        safe_candidate_email = "" if is_internal_platform_email(candidate_email) else candidate_email
        effective_cv_data = cv_data
        if (
            not effective_cv_data
            and (candidate_location or candidate_phone or safe_candidate_email or candidate_linkedin)
            and content_text
        ):
            # Preserve caller-supplied contact info if markdown lacks a contact header
            parsed = _build_cv_markdown_sections(content_text, candidate_name=candidate_name)
            if not parsed["header_contacts"]:
                loc_str = ""
                if candidate_location:
                    _, _, loc_str = resolve_candidate_location(raw_location=candidate_location)
                extra_contact = " | ".join(
                    p.strip()
                    for p in (loc_str, candidate_phone, safe_candidate_email, candidate_linkedin)
                    if p and p.strip()
                )
                if extra_contact:
                    raw_lines = content_text.splitlines()
                    if raw_lines and raw_lines[0].strip().startswith("# "):
                        content_text = "\n".join([raw_lines[0], extra_contact] + raw_lines[1:])
                    else:
                        content_text = f"{extra_contact}\n{content_text}"
        return generate_cv_pdf(
            content_text,
            candidate_name=candidate_name,
            target_role=target_role,
            target_company=target_company,
            ats_score=ats_score,
            cv_data=effective_cv_data,
        )
    elif asset_lower in ("cover_letter", "coverletter"):
        return generate_cover_letter_pdf(
            content_text,
            candidate_name=candidate_name,
            target_role=target_role,
            target_company=target_company,
            photo_data=photo_data,
            candidate_location=candidate_location,
            candidate_phone=candidate_phone,
            candidate_email="" if is_internal_platform_email(candidate_email) else candidate_email,
            photo_mode=photo_mode,
        )
    elif asset_lower in ("prep_pack", "preppack"):
        return generate_prep_pack_pdf(
            content_text,
            target_role=target_role or "Target Position",
            target_company=target_company or "Target Employer",
        )
    elif asset_lower == "brief":
        return generate_brief_pdf(
            content_text,
            target_role=target_role,
            target_company=target_company,
        )
    else:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=letter,
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=42,
        )
        flowables = markdown_to_flowables(_strip_white_label_artifacts(content_text))
        doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
        return buf.getvalue()
