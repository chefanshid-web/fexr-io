"""
services/pdf_service.py
-----------------------
Professional PDF compilation engine for FLEXIR.AI application packages.
Generates ATS-optimized, high-contrast, clean typography PDFs for:
- Tailored ATS Resumes / CVs
- Tailored STAR Cover Letters
- Assessment & Interview Prep Packs (Q&A)
- Executive Company & Role Intelligence Briefs
- Master Combined Application Dossiers
"""

import io
import os
import re
import html
import json
import logging
from typing import Optional, Dict, Any, List, Tuple

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    HRFlowable,
    Table,
    TableStyle,
    KeepTogether,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except ImportError:
    arabic_reshaper = None
    bidi_get_display = None

logger = logging.getLogger(__name__)

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_ARABIC_FONTS_REGISTERED: Optional[Tuple[str, str]] = None


def _contains_arabic(text: str) -> bool:
    """Returns True if text contains any Arabic script characters."""
    return bool(text and _ARABIC_RE.search(text))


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


def _shape_arabic_plain_text(text: str) -> str:
    """Reshapes Arabic ligatures and applies Unicode BiDi ordering for PDF drawing."""
    if not text or not _contains_arabic(text):
        return text
    if arabic_reshaper is not None and bidi_get_display is not None:
        try:
            reshaped = arabic_reshaper.reshape(text)
            return bidi_get_display(reshaped)
        except Exception as exc:
            logger.debug(f"Arabic reshape fallback: {exc}")
    return text


class CleanWhiteLabelCanvas(canvas.Canvas):
    """Clean white-label canvas with zero watermarks, zero branding, and zero internal footers."""
    pass


def _strip_white_label_artifacts(text: str) -> str:
    """Removes branding, watermark strings, internal role tags, and CV section artifacts."""
    if not text:
        return ""
    # Strip branding / watermark lines or phrases (Fexr.io + FLEXIR.AI)
    cleaned = re.sub(r"(?im)^.*(?:fexr\.io|flexir\.ai).*$\n?", "", text)
    cleaned = re.sub(r"(?im)^.*ats fit rating.*$\n?", "", cleaned)
    cleaned = re.sub(r"(?im)^.*confidential\s*[-\u2013|].*$\n?", "", cleaned)
    cleaned = re.sub(r"(?im)^.*career intelligence.*$\n?", "", cleaned)
    cleaned = re.sub(r"(?i)\b(?:fexr\.io|fexr|flexir\.ai|flexir)\b", "", cleaned)
    cleaned = re.sub(r"(?i)\bconfidential submission\b", "", cleaned)
    # Strip internal admin role labels from candidate names / lines
    cleaned = re.sub(r"(?im)\b(?:super[\s\-]?admin|admin(?:istrator)?)\b(?=\s*(?:$|\||,|\n))", "", cleaned)
    # Strip CV intake section placeholder prefixes & duplicated section headers
    cleaned = re.sub(r"(?im)^[-*]?\s*Role\s*/\s*Project\s*:\s*", "", cleaned)
    cleaned = re.sub(r"(?im)^[-*]?\s*Degree\s*/\s*Education\s*[-:\s]*", "", cleaned)
    cleaned = re.sub(r"(?im)^(EDUCATION|EXPERIENCE)\s*\n+\s*(##\s*\1)", r"\2", cleaned)
    cleaned = re.sub(r"(?im)(##\s*EDUCATION\s*\n+)(?:[-*]?\s*EDUCATION\s*\n+)", r"\1", cleaned)
    cleaned = re.sub(r"(?im)(##\s*PROFESSIONAL EXPERIENCE\s*\n+)(?:[-*]?\s*EXPERIENCE\s*\n+)", r"\1", cleaned)
    return cleaned.strip()


def _clean_candidate_name(name: str) -> str:
    """Strips internal role tags like Admin from candidate display names."""
    if not name:
        return "Candidate"
    cleaned = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", name).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
    return cleaned or "Candidate"


def _sanitize_markdown_text(text: str, shape_arabic: bool = False) -> str:
    """Escapes HTML entities and converts bold/italic markdown into ReportLab XML."""
    if not text:
        return ""
    # Strip any accidental LaTeX delimiters before escaping HTML
    text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
    text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
    text = text.replace(r'\%', '%').replace(r'\$', '$').replace(r'\&', '&')
    if shape_arabic and _contains_arabic(text):
        plain = re.sub(r"\*\*(.+?)\*\*", r"\1", text.strip())
        plain = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", plain)
        plain = plain.replace("`", "")
        return html.escape(_shape_arabic_plain_text(plain))

    text = html.escape(text.strip())
    # Bold **text** -> <b>text</b>
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # Italic *text* or _text_ -> <i>text</i>
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    text = re.sub(r"_(.+?)_", r"<i>\1</i>", text)
    # Code `text` -> <font name="Courier">text</font>
    text = re.sub(r"`(.+?)`", r'<font name="Courier" color="#0f766e">\1</font>', text)
    return text


def _get_styles():
    """Builds a cohesive, ATS-friendly typography stylesheet (LTR + RTL Arabic)."""
    styles = getSampleStyleSheet()
    ar_reg, ar_bold = _ensure_arabic_fonts()

    styles.add(ParagraphStyle(
        name="CVName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="CVNameRTL",
        parent=styles["Heading1"],
        fontName=ar_bold,
        fontSize=18,
        leading=24,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="CVSubTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#1d4ed8"),
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="CVSubTitleRTL",
        parent=styles["Normal"],
        fontName=ar_bold,
        fontSize=10.5,
        leading=15,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1d4ed8"),
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="CVContact",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeader",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=8,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeaderRTL",
        parent=styles["Heading2"],
        fontName=ar_bold,
        fontSize=11,
        leading=16,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=8,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubSectionHeader",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=6,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="SubSectionHeaderRTL",
        parent=styles["Heading3"],
        fontName=ar_bold,
        fontSize=10,
        leading=15,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=6,
        spaceAfter=2,
        keepWithNext=True,
    ))

    styles.add(ParagraphStyle(
        name="BodyATS",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=3,
    ))

    styles.add(ParagraphStyle(
        name="BodyATSRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9.5,
        leading=15,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="BulletATS",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        leftIndent=14,
        firstLineIndent=-10,
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="BulletATSRTL",
        parent=styles["Normal"],
        fontName=ar_reg,
        fontSize=9.5,
        leading=15,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1e293b"),
        rightIndent=12,
        spaceAfter=3,
    ))

    styles.add(ParagraphStyle(
        name="CardQuestion",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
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


def markdown_to_flowables(raw_text: str, doc_type: str = "cv") -> List[Any]:
    """Converts structured markdown into ReportLab Platypus flowables."""
    styles = _get_styles()
    flowables = []

    lines = raw_text.splitlines()
    i = 0
    total = len(lines)

    while i < total:
        line = lines[i].strip()
        i += 1

        if not line:
            flowables.append(Spacer(1, 4))
            continue

        # Markdown H1 (# Title)
        if line.startswith("# "):
            raw_h1 = line[2:]
            is_rtl = _contains_arabic(raw_h1)
            text = _sanitize_markdown_text(raw_h1, shape_arabic=is_rtl)
            flowables.append(Paragraph(text, styles["CVNameRTL" if is_rtl else "CVName"]))
            continue

        # Markdown H2 (## Section) or H3 (### Subsection)
        if line.startswith("## ") or line.startswith("### "):
            is_h2 = line.startswith("## ")
            heading_raw = line[3:] if is_h2 else line[4:]
            is_rtl = _contains_arabic(heading_raw)
            heading_text = _sanitize_markdown_text(
                heading_raw if is_rtl else heading_raw.upper(),
                shape_arabic=is_rtl,
            )

            flowables.append(Paragraph(heading_text, styles["SectionHeaderRTL" if is_rtl else "SectionHeader"]))
            flowables.append(
                HRFlowable(
                    width="100%",
                    thickness=0.75,
                    color=colors.HexColor("#cbd5e1"),
                    spaceBefore=2,
                    spaceAfter=4,
                )
            )
            continue

        # Divider (--- or ___)
        if line.startswith("---") or line.startswith("___") or line == "***":
            flowables.append(
                HRFlowable(
                    width="100%",
                    thickness=0.5,
                    color=colors.HexColor("#e2e8f0"),
                    spaceBefore=4,
                    spaceAfter=4,
                )
            )
            continue

        # Bullet line (* or -)
        if line.startswith("* ") or line.startswith("- "):
            raw_b = line[2:]
            is_rtl = _contains_arabic(raw_b)
            bullet_body = _sanitize_markdown_text(raw_b, shape_arabic=is_rtl)
            flowables.append(
                Paragraph(
                    f"{bullet_body}&nbsp;&nbsp;&bull;" if is_rtl else f"&bull;&nbsp;&nbsp;{bullet_body}",
                    styles["BulletATSRTL" if is_rtl else "BulletATS"],
                )
            )
            continue

        # Check for sub-role / date headers: e.g. **Commis I** | Mandarin Oriental | 2022 - Present
        if line.startswith("**") and line.endswith("**"):
            is_rtl = _contains_arabic(line)
            sub_text = _sanitize_markdown_text(line, shape_arabic=is_rtl)
            flowables.append(Paragraph(sub_text, styles["SubSectionHeaderRTL" if is_rtl else "SubSectionHeader"]))
            continue

        # Regular paragraph
        is_rtl = _contains_arabic(line)
        p_text = _sanitize_markdown_text(line, shape_arabic=is_rtl)
        flowables.append(Paragraph(p_text, styles["BodyATSRTL" if is_rtl else "BodyATS"]))

    return flowables


def generate_cv_pdf(
    cv_markdown: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    ats_score: Optional[int] = None,
) -> bytes:
    """Compiles the tailored CV into a 100% white-label, single-column ATS PDF document."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36,
    )

    cleaned_cv = _strip_white_label_artifacts(cv_markdown)
    flowables = markdown_to_flowables(cleaned_cv, doc_type="cv")

    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


def generate_cover_letter_pdf(
    letter_markdown: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    photo_data: Optional[str] = None,
) -> bytes:
    """Compiles the tailored Cover Letter into a 100% white-label executive letter PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=44,
        rightMargin=44,
        topMargin=44,
        bottomMargin=44,
    )

    flowables = []
    styles = _get_styles()
    clean_name = _clean_candidate_name(candidate_name)

    photo_img = None
    if photo_data:
        try:
            import base64
            from reportlab.platypus import Image as RLImage
            raw_b64 = photo_data.split(",")[-1] if "," in photo_data else photo_data
            img_bytes = base64.b64decode(raw_b64)
            img_io = io.BytesIO(img_bytes)
            photo_img = RLImage(img_io, width=60, height=75)
        except Exception as e:
            logger.debug(f"Could not render photo in cover letter PDF: {e}")

    name_is_rtl = _contains_arabic(clean_name)
    header_title = Paragraph(
        _sanitize_markdown_text(clean_name, shape_arabic=name_is_rtl)
        if name_is_rtl
        else f"<b>{_sanitize_markdown_text(clean_name)}</b>",
        styles["CVNameRTL" if name_is_rtl else "CVName"],
    )
    clean_role = _clean_candidate_name(target_role) if target_role else ""
    header_blocks = [header_title]
    if clean_role and clean_role.lower() != "candidate":
        role_is_rtl = _contains_arabic(clean_role)
        header_blocks.append(
            Paragraph(
                _sanitize_markdown_text(clean_role, shape_arabic=role_is_rtl),
                styles["CVSubTitleRTL" if role_is_rtl else "CVSubTitle"],
            )
        )

    if photo_img:
        header_table = Table([[header_blocks, photo_img]], colWidths=[letter[0] - 88 - 70, 70])
        header_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        flowables.append(header_table)
    else:
        flowables.extend(header_blocks)

    flowables.append(
        HRFlowable(
            width="100%",
            thickness=0.75,
            color=colors.HexColor("#cbd5e1"),
            spaceBefore=4,
            spaceAfter=12,
        )
    )

    cleaned_letter = _strip_white_label_artifacts(letter_markdown)
    flowables.extend(markdown_to_flowables(cleaned_letter, doc_type="cover_letter"))

    doc.build(flowables, canvasmaker=CleanWhiteLabelCanvas)
    return buf.getvalue()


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
    flowables = []

    # Title Banner
    flowables.append(Paragraph("<b>INTERVIEW & ASSESSMENT PREPARATION PACK</b>", styles["CVName"]))
    flowables.append(
        Paragraph(
            f"Tailored for <b>{_sanitize_markdown_text(target_role)}</b> at <b>{_sanitize_markdown_text(target_company)}</b>",
            styles["CVSubTitle"],
        )
    )
    flowables.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.HexColor("#1d4ed8"),
            spaceBefore=4,
            spaceAfter=10,
        )
    )

    # Attempt to parse as JSON
    parsed = None
    try:
        parsed = json.loads(prep_content)
    except Exception:
        pass

    if isinstance(parsed, dict):
        # 1. STAR Answers
        star_list = parsed.get("star_interview_answers", [])
        if star_list:
            flowables.append(Paragraph("<b>PART 1: STAR BEHAVIORAL INTERVIEW RESPONSES</b>", styles["SectionHeader"]))
            flowables.append(
                Paragraph(
                    "Master these high-impact situational stories aligned specifically with this department's operational standards.",
                    styles["BodyATS"],
                )
            )
            flowables.append(Spacer(1, 6))

            for idx, item in enumerate(star_list, 1):
                card_flowables = []
                q = item.get("question", f"Scenario Question {idx}")
                card_flowables.append(Paragraph(f"<b>Q{idx}: {_sanitize_markdown_text(str(q))}</b>", styles["CardQuestion"]))

                s = item.get("situation", "")
                t = item.get("task", "")
                a = item.get("action", "")
                r = item.get("result", "")

                if s:
                    card_flowables.append(Paragraph(f"<b>Situation:</b> {_sanitize_markdown_text(s)}", styles["BodyATS"]))
                if t:
                    card_flowables.append(Paragraph(f"<b>Task:</b> {_sanitize_markdown_text(t)}", styles["BodyATS"]))
                if a:
                    card_flowables.append(Paragraph(f"<b>Action:</b> {_sanitize_markdown_text(a)}", styles["BodyATS"]))
                if r:
                    card_flowables.append(Paragraph(f"<b>Result:</b> {_sanitize_markdown_text(r)}", styles["BodyATS"]))

                card_flowables.append(Spacer(1, 6))
                flowables.append(KeepTogether(card_flowables))

        # 2. Mock Assessment Questions
        mock_list = parsed.get("mock_assessment_questions", [])
        if mock_list:
            flowables.append(Spacer(1, 8))
            flowables.append(Paragraph("<b>PART 2: COMMON ASSESSMENT QUESTIONS & STRATEGY</b>", styles["SectionHeader"]))
            flowables.append(
                Paragraph(
                    "Typical role-specific assessment hurdles and key talking points to secure top evaluator scoring.",
                    styles["BodyATS"],
                )
            )
            flowables.append(Spacer(1, 6))

            for idx, item in enumerate(mock_list, 1):
                card_flowables = []
                if isinstance(item, dict):
                    q = item.get("question", f"Assessment Question {idx}")
                    ideal = item.get("ideal_answer", item.get("answer", ""))
                    notes = item.get("evaluation_focus", item.get("notes", ""))
                    card_flowables.append(Paragraph(f"<b>Assessment Q{idx}: {_sanitize_markdown_text(str(q))}</b>", styles["CardQuestion"]))
                    if ideal:
                        card_flowables.append(Paragraph(f"<b>Recommended Approach:</b> {_sanitize_markdown_text(ideal)}", styles["BodyATS"]))
                    if notes:
                        card_flowables.append(Paragraph(f"<i>Evaluator Focus: {_sanitize_markdown_text(notes)}</i>", styles["BodyATS"]))
                else:
                    card_flowables.append(Paragraph(f"&bull;&nbsp;&nbsp;{_sanitize_markdown_text(str(item))}", styles["BulletATS"]))
                card_flowables.append(Spacer(1, 5))
                flowables.append(KeepTogether(card_flowables))

        # 3. Coaching Tips
        tips = parsed.get("coaching_tips", [])
        if tips:
            flowables.append(Spacer(1, 8))
            flowables.append(Paragraph("<b>PART 3: EXECUTIVE COACHING & TALKING POINTS</b>", styles["SectionHeader"]))
            for tip in tips:
                flowables.append(Paragraph(f"&bull;&nbsp;&nbsp;{_sanitize_markdown_text(str(tip))}", styles["BulletATS"]))

        # 4. UAE Salary Benchmark & Counter-Offer Negotiation Script
        sal = parsed.get("salary_negotiation")
        if isinstance(sal, dict) and sal:
            flowables.append(Spacer(1, 8))
            flowables.append(
                Paragraph(
                    "<b>PART 4: UAE SALARY BENCHMARK & COUNTER-OFFER NEGOTIATION SCRIPT</b>",
                    styles["SectionHeader"],
                )
            )
            if sal.get("benchmark_range_aed"):
                flowables.append(
                    Paragraph(
                        f"<b>Benchmark Package Range:</b> {_sanitize_markdown_text(str(sal['benchmark_range_aed']))}",
                        styles["BodyATS"],
                    )
                )
            if sal.get("recommended_split"):
                flowables.append(
                    Paragraph(
                        f"<b>UAE Allowance Structure:</b> {_sanitize_markdown_text(str(sal['recommended_split']))}",
                        styles["BodyATS"],
                    )
                )
            if sal.get("counter_offer_script"):
                flowables.append(
                    Paragraph(
                        f"<b>Counter-Offer Negotiation Script:</b> {_sanitize_markdown_text(str(sal['counter_offer_script']))}",
                        styles["BodyATS"],
                    )
                )

    else:
        # Fallback to markdown parser
        flowables.extend(markdown_to_flowables(prep_content, doc_type="prep_pack"))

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
    target_role: str = "Target Position",
    target_company: str = "Target Employer",
    candidate_name: str = "Candidate",
    ats_score: Optional[int] = 92,
    photo_data: Optional[str] = None,
) -> bytes:
    """Universal dispatcher for generating a PDF from an asset type."""
    asset_lower = (asset_type or "").lower().strip()
    if asset_lower == "cv":
        return generate_cv_pdf(
            content_text,
            candidate_name=candidate_name,
            target_role=target_role,
            target_company=target_company,
            ats_score=ats_score,
        )
    elif asset_lower in ("cover_letter", "coverletter"):
        return generate_cover_letter_pdf(
            content_text,
            candidate_name=candidate_name,
            target_role=target_role,
            target_company=target_company,
            photo_data=photo_data,
        )
    elif asset_lower in ("prep_pack", "preppack"):
        return generate_prep_pack_pdf(
            content_text,
            target_role=target_role,
            target_company=target_company,
        )
    elif asset_lower == "brief":
        return generate_brief_pdf(
            content_text,
            target_role=target_role,
            target_company=target_company,
        )
    else:
        # Default markdown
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
