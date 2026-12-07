"""
services/docx_service.py
------------------------
Word document (.docx) compilation engine for FLEXIR.AI application packages.
Generates:
- ATS-optimized single-column CV (.docx) - strictly text-only for 90%+ ATS parsing
- Tailored STAR Cover Letter (.docx) - with optional candidate photograph in letterhead
"""

import base64
import io
import re
from typing import Optional
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


def _contains_arabic(text: str) -> bool:
    """Returns True if text contains Arabic script characters."""
    return bool(text and _ARABIC_RE.search(text))


def _set_paragraph_rtl(paragraph, is_rtl: bool) -> None:
    """Applies right-to-left (bidi) paragraph and run properties when text is Arabic."""
    if not is_rtl:
        return
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    pPr.append(bidi)
    for run in paragraph.runs:
        rPr = run._r.get_or_add_rPr()
        rtl = OxmlElement("w:rtl")
        rtl.set(qn("w:val"), "1")
        rPr.append(rtl)
        run.font.name = "Arial"


def _clean_markdown(text: str) -> str:
    """Removes backslashes, LaTeX formatting, branding watermarks, and CV section artifacts."""
    if not text:
        return ""
    text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
    text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
    text = text.replace(r'\%', '%').replace(r'\$', '$').replace(r'\&', '&')
    text = text.replace(r'\_', '_').replace('\\', '')
    text = re.sub(r"(?im)^.*(?:fexr\.io|flexir\.ai).*$\n?", "", text)
    text = re.sub(r"(?im)^.*ats fit rating.*$\n?", "", text)
    text = re.sub(r"(?im)^.*confidential\s*[-\u2013|].*$\n?", "", text)
    text = re.sub(r"(?im)^.*career intelligence.*$\n?", "", text)
    text = re.sub(r"(?i)\b(?:fexr\.io|fexr|flexir\.ai|flexir)\b", "", text)
    text = re.sub(r"(?i)\bconfidential submission\b", "", text)
    text = re.sub(r"(?im)\b(?:super[\s\-]?admin|admin(?:istrator)?)\b(?=\s*(?:$|\||,|\n))", "", text)
    text = re.sub(r"(?im)^[-*]?\s*Role\s*/\s*Project\s*:\s*", "", text)
    text = re.sub(r"(?im)^[-*]?\s*Degree\s*/\s*Education\s*[-:\s]*", "", text)
    text = re.sub(r"(?im)^(EDUCATION|EXPERIENCE)\s*\n+\s*(##\s*\1)", r"\2", text)
    text = re.sub(r"(?im)(##\s*EDUCATION\s*\n+)(?:[-*]?\s*EDUCATION\s*\n+)", r"\1", text)
    text = re.sub(r"(?im)(##\s*PROFESSIONAL EXPERIENCE\s*\n+)(?:[-*]?\s*EXPERIENCE\s*\n+)", r"\1", text)
    return text.strip()


def _clean_candidate_name(name: str) -> str:
    """Strips internal role tags like Admin from candidate display names."""
    if not name:
        return "Candidate"
    cleaned = re.sub(r"(?i)\b(?:super[\s\-]?admin|admin|member)\b", "", name).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,")
    return cleaned or "Candidate"


def generate_cv_docx(
    content_text: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
) -> bytes:
    """
    Compiles candidate CV into a single-column ATS-optimized Word document (.docx).
    Strictly text-only: standard fonts (Calibri/Arial), zero graphics/tables, clean bullet points.
    """
    doc = Document()

    # Standard 0.75-inch margins for ATS scanning
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    clean_content = _clean_markdown(content_text)
    lines = clean_content.splitlines()

    for line in lines:
        line_str = line.strip()
        if not line_str:
            continue

        is_rtl = _contains_arabic(line_str)
        if line_str.startswith("# "):
            p = doc.add_paragraph()
            run = p.add_run(line_str[2:].strip())
            run.font.name = "Arial" if is_rtl else "Calibri"
            run.font.size = Pt(18)
            run.font.bold = True
            run.font.color.rgb = RGBColor(15, 23, 42)  # #0f172a
            _set_paragraph_rtl(p, is_rtl)
        elif line_str.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(line_str[3:].strip())
            run.font.name = "Arial" if is_rtl else "Calibri"
            run.font.size = Pt(13)
            run.font.bold = True
            run.font.color.rgb = RGBColor(30, 41, 59)
            _set_paragraph_rtl(p, is_rtl)
        elif line_str.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            run = p.add_run(line_str[4:].strip())
            run.font.name = "Arial" if is_rtl else "Calibri"
            run.font.size = Pt(11)
            run.font.bold = True
            _set_paragraph_rtl(p, is_rtl)
        elif line_str.startswith("- ") or line_str.startswith("* "):
            p = doc.add_paragraph(style="List Bullet")
            bullet_text = line_str[2:].strip()
            # Handle **bold** inside bullet points
            parts = re.split(r'(\*\*.*?\*\*)', bullet_text)
            for part in parts:
                if part.startswith("**") and part.endswith("**"):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                else:
                    p.add_run(part)
            _set_paragraph_rtl(p, is_rtl)
        else:
            p = doc.add_paragraph()
            parts = re.split(r'(\*\*.*?\*\*)', line_str)
            for part in parts:
                if part.startswith("**") and part.endswith("**"):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                else:
                    p.add_run(part)
            _set_paragraph_rtl(p, is_rtl)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_cover_letter_docx(
    content_text: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    photo_data: Optional[str] = None,
) -> bytes:
    """
    Compiles tailored STAR Cover Letter into a Word document (.docx).
    Places user photograph in header letterhead if provided.
    """
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    clean_name = _clean_candidate_name(candidate_name)
    clean_role = _clean_candidate_name(target_role) if target_role else ""

    # Header with optional photo in a 2-column table
    if photo_data:
        try:
            raw_b64 = photo_data.split(",")[-1] if "," in photo_data else photo_data
            img_bytes = base64.b64decode(raw_b64)
            img_stream = io.BytesIO(img_bytes)

            table = doc.add_table(rows=1, cols=2)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False

            # Left column: Candidate Name & Target Role (white-label)
            cell_left = table.cell(0, 0)
            cell_left.width = Inches(5.0)
            p_left = cell_left.paragraphs[0]
            r1 = p_left.add_run(clean_name)
            r1.font.size = Pt(16)
            r1.font.bold = True
            if clean_role and clean_role.lower() != "candidate":
                p_role = cell_left.add_paragraph()
                r2 = p_role.add_run(clean_role)
                r2.font.size = Pt(11)
                r2.font.bold = True
                r2.font.color.rgb = RGBColor(29, 78, 216)

            # Right column: Photograph
            cell_right = table.cell(0, 1)
            cell_right.width = Inches(1.5)
            p_right = cell_right.paragraphs[0]
            p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p_right.add_run().add_picture(img_stream, width=Inches(1.2))

            doc.add_paragraph()  # spacer
        except Exception:
            p = doc.add_paragraph()
            r = p.add_run(clean_name)
            r.font.size = Pt(16)
            r.font.bold = True
    else:
        p = doc.add_paragraph()
        r = p.add_run(clean_name)
        r.font.size = Pt(16)
        r.font.bold = True
        if clean_role and clean_role.lower() != "candidate":
            p2 = doc.add_paragraph()
            r2 = p2.add_run(clean_role)
            r2.font.size = Pt(11)
            r2.font.color.rgb = RGBColor(29, 78, 216)

    clean_content = _clean_markdown(content_text)
    paragraphs = clean_content.split("\n\n")

    for para_str in paragraphs:
        text = para_str.strip()
        if not text:
            continue
        is_rtl = _contains_arabic(text)
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.line_spacing = 1.15
        parts = re.split(r'(\*\*.*?\*\*)', text)
        for part in parts:
            if part.startswith("**") and part.endswith("**"):
                run = p.add_run(part[2:-2])
                run.bold = True
            else:
                p.add_run(part)
        _set_paragraph_rtl(p, is_rtl)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
