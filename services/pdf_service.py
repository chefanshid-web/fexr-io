"""
services/pdf_service.py
-----------------------
Professional PDF compilation engine for Fexr.io application packages.
Generates ATS-optimized, high-contrast, clean typography PDFs for:
- Tailored ATS Resumes / CVs
- Tailored STAR Cover Letters
- Assessment & Interview Prep Packs (Q&A)
- Executive Company & Role Intelligence Briefs
- Master Combined Application Dossiers
"""

import io
import re
import html
import json
import logging
from typing import Optional, Dict, Any, List

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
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
from reportlab.pdfgen import canvas

logger = logging.getLogger(__name__)


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas for adding 'Page X of Y' footers and top running header."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            super().showPage()
        super().save()

    def draw_page_number(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748b"))

        # Footer
        footer_text = f"Fexr.io GCC Career Intelligence  |  Page {self._pageNumber} of {page_count}"
        self.drawRightString(letter[0] - 36, 24, footer_text)
        self.drawString(36, 24, "Confidential - Prepared for Direct Application")
        self.setStrokeColor(colors.HexColor("#e2e8f0"))
        self.setLineWidth(0.5)
        self.line(36, 34, letter[0] - 36, 34)

        self.restoreState()


def _sanitize_markdown_text(text: str) -> str:
    """Escapes HTML entities and converts bold/italic markdown into ReportLab XML."""
    if not text:
        return ""
    # Strip any accidental LaTeX delimiters before escaping HTML
    text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
    text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
    text = text.replace(r'\%', '%').replace(r'\$', '$').replace(r'\&', '&')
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
    """Builds a cohesive, ATS-friendly typography stylesheet."""
    styles = getSampleStyleSheet()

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
        name="CVSubTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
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
        name="BodyATS",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=3,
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
            text = _sanitize_markdown_text(line[2:])
            flowables.append(Paragraph(text, styles["CVName"]))
            continue

        # Markdown H2 (## Section) or H3 (### Subsection)
        if line.startswith("## ") or line.startswith("### "):
            is_h2 = line.startswith("## ")
            heading_raw = line[3:] if is_h2 else line[4:]
            heading_text = _sanitize_markdown_text(heading_raw)

            flowables.append(Paragraph(heading_text.upper(), styles["SectionHeader"]))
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
            bullet_body = _sanitize_markdown_text(line[2:])
            flowables.append(
                Paragraph(f"&bull;&nbsp;&nbsp;{bullet_body}", styles["BulletATS"])
            )
            continue

        # Check for sub-role / date headers: e.g. **Commis I** | Mandarin Oriental | 2022 - Present
        if line.startswith("**") and line.endswith("**"):
            sub_text = _sanitize_markdown_text(line)
            flowables.append(Paragraph(sub_text, styles["SubSectionHeader"]))
            continue

        # Regular paragraph
        p_text = _sanitize_markdown_text(line)
        flowables.append(Paragraph(p_text, styles["BodyATS"]))

    return flowables


def generate_cv_pdf(
    cv_markdown: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    ats_score: Optional[int] = 92,
) -> bytes:
    """Compiles the ATS-tailored CV into a clean, single-column PDF document."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=42,
    )

    flowables = []

    # Optional Top ATS Fit Badge banner
    if ats_score:
        styles = _get_styles()
        banner_text = (
            f"<b>Fexr.io ATS Fit Rating:</b> {ats_score}%  |  "
            f"Tailored specifically for <b>{_sanitize_markdown_text(target_role)}</b> at "
            f"<b>{_sanitize_markdown_text(target_company)}</b>"
        )
        banner_table = Table(
            [[Paragraph(banner_text, styles["BadgeText"])]],
            colWidths=[letter[0] - 72],
        )
        banner_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0fdf4")),
            ("BORDER", (0, 0), (-1, -1), 0.75, colors.HexColor("#86efac")),
            ("PADDING", (0, 0), (-1, -1), 4),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ]))
        flowables.append(banner_table)
        flowables.append(Spacer(1, 6))

    # Parse CV markdown body
    flowables.extend(markdown_to_flowables(cv_markdown, doc_type="cv"))

    doc.build(flowables, canvasmaker=NumberedCanvas)
    return buf.getvalue()


def generate_cover_letter_pdf(
    letter_markdown: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    photo_data: Optional[str] = None,
) -> bytes:
    """Compiles the tailored STAR Cover Letter into a professional business letter PDF."""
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

    # Letter Header (with photo if available)
    header_title = Paragraph(f"<b>APPLICATION FOR {target_role.upper()}</b>", styles["CVName"])
    sub_title = Paragraph(f"Target Employer: <b>{target_company}</b>  |  Confidential Submission", styles["CVSubTitle"])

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

    if photo_img:
        text_cell = [header_title, Spacer(1, 2), sub_title]
        header_table = Table([[text_cell, photo_img]], colWidths=[letter[0] - 88 - 70, 70])
        header_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        flowables.append(header_table)
    else:
        flowables.append(header_title)
        flowables.append(sub_title)
    flowables.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.HexColor("#1d4ed8"),
            spaceBefore=4,
            spaceAfter=12,
        )
    )

    flowables.extend(markdown_to_flowables(letter_markdown, doc_type="cover_letter"))

    doc.build(flowables, canvasmaker=NumberedCanvas)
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
                card_flowables.append(Paragraph(f"<b>Q{idx}: {q}</b>", styles["CardQuestion"]))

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
                    "Typical GCC hospitality assessment hurdles and key talking points to secure top evaluator scoring.",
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
                    card_flowables.append(Paragraph(f"<b>Assessment Q{idx}: {q}</b>", styles["CardQuestion"]))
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

    else:
        # Fallback to markdown parser
        flowables.extend(markdown_to_flowables(prep_content, doc_type="prep_pack"))

    doc.build(flowables, canvasmaker=NumberedCanvas)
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
        bottomMargin=42,
    )

    flowables = markdown_to_flowables(brief_markdown, doc_type="brief")
    doc.build(flowables, canvasmaker=NumberedCanvas)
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
        flowables = markdown_to_flowables(content_text)
        doc.build(flowables, canvasmaker=NumberedCanvas)
        return buf.getvalue()
