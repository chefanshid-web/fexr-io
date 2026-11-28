"""
services/docx_service.py
------------------------
Word document (.docx) compilation engine for Fexr.io application packages.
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


def _clean_markdown(text: str) -> str:
    """Removes backslashes and LaTeX formatting."""
    if not text:
        return ""
    text = re.sub(r'\\\((.+?)\\\)', r'\1', text)
    text = re.sub(r'\\\[(.+?)\\\]', r'\1', text)
    text = text.replace(r'\%', '%').replace(r'\$', '$').replace(r'\&', '&')
    text = text.replace(r'\_', '_').replace('\\', '')
    return text.strip()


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

        if line_str.startswith("# "):
            p = doc.add_paragraph()
            run = p.add_run(line_str[2:].strip())
            run.font.name = "Calibri"
            run.font.size = Pt(18)
            run.font.bold = True
            run.font.color.rgb = RGBColor(15, 23, 42)  # #0f172a
        elif line_str.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(line_str[3:].strip())
            run.font.name = "Calibri"
            run.font.size = Pt(13)
            run.font.bold = True
            run.font.color.rgb = RGBColor(30, 41, 59)
        elif line_str.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            run = p.add_run(line_str[4:].strip())
            run.font.name = "Calibri"
            run.font.size = Pt(11)
            run.font.bold = True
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
        else:
            p = doc.add_paragraph()
            parts = re.split(r'(\*\*.*?\*\*)', line_str)
            for part in parts:
                if part.startswith("**") and part.endswith("**"):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                else:
                    p.add_run(part)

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

    # Header with optional photo in a 2-column table
    if photo_data:
        try:
            raw_b64 = photo_data.split(",")[-1] if "," in photo_data else photo_data
            img_bytes = base64.b64decode(raw_b64)
            img_stream = io.BytesIO(img_bytes)

            table = doc.add_table(rows=1, cols=2)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False

            # Left column: Title & Role
            cell_left = table.cell(0, 0)
            cell_left.width = Inches(5.0)
            p_left = cell_left.paragraphs[0]
            r1 = p_left.add_run(candidate_name)
            r1.font.size = Pt(16)
            r1.font.bold = True
            if target_role:
                p_role = cell_left.add_paragraph()
                r2 = p_role.add_run(f"Application for {target_role.upper()}")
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
            # Fallback text header if image decode fails
            p = doc.add_paragraph()
            r = p.add_run(f"APPLICATION FOR {target_role.upper() if target_role else 'EXECUTIVE ROLE'}")
            r.font.size = Pt(14)
            r.font.bold = True
    else:
        p = doc.add_paragraph()
        r = p.add_run(f"APPLICATION FOR {target_role.upper() if target_role else 'EXECUTIVE ROLE'}")
        r.font.size = Pt(14)
        r.font.bold = True
        if target_company:
            p2 = doc.add_paragraph()
            r2 = p2.add_run(f"Target Employer: {target_company} | Confidential Submission")
            r2.font.size = Pt(10)
            r2.font.italic = True

    clean_content = _clean_markdown(content_text)
    paragraphs = clean_content.split("\n\n")

    for para_str in paragraphs:
        text = para_str.strip()
        if not text:
            continue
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

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
