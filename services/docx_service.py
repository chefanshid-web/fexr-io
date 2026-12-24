"""
services/docx_service.py
------------------------
Word document (.docx) compilation engine for FLEXIR.AI application packages.
Generates:
- ATS-optimized strictly single-column CV (.docx) — zero tables, graphics, or photos
- Upgraded 1-Page STAR Cover Letter (.docx) — with aspect-preserving headshot in borderless letterhead
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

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
from services.pdf_service import (
    _CANONICAL_SECTION_TITLES_AR,
    _CANONICAL_SECTION_TITLES_EN,
    _build_cv_markdown_sections,
    _clean_bullets_preserving_bold,
    _clean_candidate_name,
    _clean_label_text,
    _contains_arabic,
    _format_education_line,
    _format_work_role_header,
    _header_text_to_two_lines,
    _is_role_header_line,
    _strip_role_heading_markers,
    _structured_cv_has_content,
)

logger = logging.getLogger(__name__)

_URL_EMAIL_PROTECT_RE = re.compile(
    r"(?i)(?:https?://\S+|(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/\S+|[a-z0-9_.+-]+@[a-z0-9-]+\.[a-z0-9-.]+)"
)
_INLINE_MD_RE = re.compile(
    r"(\*\*\*.+?\*\*\*|\*\*.+?\*\*|(?<!\*)\*(?!\*).+?(?<!\*)\*(?!\*)|(?<!\w)_.+?_(?!\w)|`.+?`)"
)

_COLOR_NAVY = RGBColor(15, 23, 42)     # #0f172a
_COLOR_SLATE = RGBColor(30, 41, 59)    # #1e293b
_COLOR_MUTED = RGBColor(71, 85, 105)   # #475569
_COLOR_ACCENT = RGBColor(29, 78, 216)  # #1d4ed8
_COLOR_TEAL = RGBColor(15, 118, 110)   # #0f766e


def _set_paragraph_rtl(paragraph: Any, is_rtl: bool) -> None:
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
        if run.font.name != "Courier New":
            run.font.name = "Arial"


def _add_bottom_border(paragraph: Any, color_hex: str = "CBD5E1", sz: str = "6") -> None:
    """Adds a clean single-line bottom border to a section heading paragraph (no tables)."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color_hex)
    pBdr.append(bottom)
    pPr.append(pBdr)


def _remove_table_borders(table: Any) -> None:
    """Ensures Word letterhead table has zero visible borders."""
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tblPr.append(borders)


def _clean_markdown(text: str) -> str:
    """Cleans LaTeX escapes, white-label artifacts, placeholders, and kerning typos."""
    if not text:
        return ""
    s = str(text)
    s = re.sub(r"\\\((.+?)\\\)", r"\1", s)
    s = re.sub(r"\\\[(.+?)\\\]", r"\1", s)
    s = s.replace(r"\%", "%").replace(r"\$", "$").replace(r"\&", "&").replace(r"\_", "_").replace(r"\#", "#")
    s = s.replace("\\", "")
    s = strip_white_label_artifacts(s)
    s = strip_placeholders(s)
    s = normalize_resume_text(s)
    return s.strip()


def _add_formatted_runs(
    paragraph: Any,
    text: str,
    is_rtl: bool = False,
    font_size_pt: float = 10.5,
    color_rgb: RGBColor = _COLOR_SLATE,
    base_bold: bool = False,
    base_italic: bool = False,
) -> None:
    """
    Parses inline markdown (links, ***bold+italic***, **bold**, *italic*, word-bounded _italic_,
    `code`) while protecting URLs/emails and enforcing consistent Calibri/Arial typography.
    """
    if not text:
        return

    s = re.sub(r"\\\((.+?)\\\)", r"\1", str(text))
    s = re.sub(r"\\\[(.+?)\\\]", r"\1", s)
    s = s.replace(r"\%", "%").replace(r"\$", "$").replace(r"\&", "&").replace(r"\_", "_").replace(r"\#", "#")
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", s)

    tokens: List[str] = []

    def _protect(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(m.group(0))
        return f"@@DXTOK{idx}@@"

    s = _URL_EMAIL_PROTECT_RE.sub(_protect, s)

    def _restore(val: str) -> str:
        for idx, tok in enumerate(tokens):
            val = val.replace(f"@@DXTOK{idx}@@", tok)
        return val

    font_name = "Arial" if is_rtl else "Calibri"
    parts = _INLINE_MD_RE.split(s)

    for part in parts:
        if not part:
            continue
        bold = base_bold
        italic = base_italic
        run_font = font_name
        run_color = color_rgb
        content = part

        if part.startswith("***") and part.endswith("***") and len(part) > 6:
            content = part[3:-3]
            bold = True
            italic = True
        elif part.startswith("**") and part.endswith("**") and len(part) > 4:
            content = part[2:-2]
            bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            content = part[1:-1]
            italic = True
        elif part.startswith("_") and part.endswith("_") and len(part) > 2:
            content = part[1:-1]
            italic = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            content = part[1:-1]
            run_font = "Courier New"
            run_color = _COLOR_TEAL

        run = paragraph.add_run(_restore(content))
        run.font.name = run_font
        run.font.size = Pt(font_size_pt)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = run_color


def _configure_docx_styles(doc: Document, body_pt: float = 10.5) -> None:
    """Configures native Word XML styles (Normal, Heading 1, Heading 2) for ATS compatibility."""
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(body_pt)
    normal.font.color.rgb = _COLOR_SLATE

    h1 = doc.styles["Heading 1"]
    h1.font.name = "Calibri"
    h1.font.size = Pt(17)
    h1.font.bold = True
    h1.font.color.rgb = _COLOR_NAVY

    h2 = doc.styles["Heading 2"]
    h2.font.name = "Calibri"
    h2.font.size = Pt(11.5)
    h2.font.bold = True
    h2.font.color.rgb = _COLOR_NAVY


def _add_cv_section_heading(doc: Document, title: str, is_rtl: bool = False, all_caps_visual: bool = False) -> Any:
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    display_title = title if (is_rtl or all_caps_visual) else title.upper()
    _add_formatted_runs(p, display_title, is_rtl=is_rtl, font_size_pt=11.5, color_rgb=_COLOR_NAVY, base_bold=True)
    if all_caps_visual and not is_rtl:
        for run in p.runs:
            run.font.all_caps = True
    _add_bottom_border(p)
    _set_paragraph_rtl(p, is_rtl)
    return p


def _add_docx_bullet(doc: Document, text: str, space_after_pt: float = 2) -> Any:
    """Adds a plain ATS-friendly bullet paragraph with explicit bullet glyph and hanging indent."""
    clean_b = str(text or "").strip()
    is_rtl = _contains_arabic(clean_b)
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.space_after = Pt(space_after_pt)
    p.paragraph_format.left_indent = Inches(0.18)
    p.paragraph_format.first_line_indent = Inches(-0.18)
    _add_formatted_runs(p, f"\u2022 {clean_b}", is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
    _set_paragraph_rtl(p, is_rtl)
    return p


def _add_cv_role_and_bullets(
    doc: Document,
    header_text: Optional[str],
    bullets: List[str],
    paragraphs: List[str],
    meta_text: Optional[str] = None,
) -> None:
    line1 = (header_text or "").strip()
    line2 = (meta_text or "").strip()
    if line1 and meta_text is None:
        line1, line2 = _header_text_to_two_lines(line1)

    if line1:
        is_rtl = _contains_arabic(line1)
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(5)
        p.paragraph_format.space_after = Pt(0.5 if line2 else 1.5)
        p.paragraph_format.keep_with_next = True
        _add_formatted_runs(p, line1, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_NAVY, base_bold=True)
        _set_paragraph_rtl(p, is_rtl)

    if line2:
        is_rtl = _contains_arabic(line2)
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        _add_formatted_runs(p, line2, is_rtl=is_rtl, font_size_pt=8.5, color_rgb=_COLOR_MUTED, base_italic=True)
        _set_paragraph_rtl(p, is_rtl)

    for p_str in paragraphs:
        is_rtl = _contains_arabic(p_str)
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2.5)
        _add_formatted_runs(p, p_str, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
        _set_paragraph_rtl(p, is_rtl)

    for b_str in bullets:
        clean_b = str(b_str or "").strip()
        if clean_b:
            _add_docx_bullet(doc, clean_b)


def _render_structured_cv_to_docx(
    doc: Document,
    norm: Dict[str, Any],
    candidate_name: str = "",
    language: str = "",
    bilingual_summary_title: bool = False,
) -> bool:
    """Renders a normalized StructuredCVDocument dict to strictly single-column ATS DOCX."""
    if not _structured_cv_has_content(norm):
        return False

    full_name = f"{norm.get('first_name') or ''} {norm.get('last_name') or ''}".strip()
    if not full_name and candidate_name and candidate_name.strip().lower() != "candidate":
        full_name = _clean_candidate_name(candidate_name)

    if full_name:
        is_rtl = _contains_arabic(full_name)
        p = doc.add_paragraph(style="Heading 1")
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        _add_formatted_runs(p, full_name, is_rtl=is_rtl, font_size_pt=17, color_rgb=_COLOR_NAVY, base_bold=True)
        _set_paragraph_rtl(p, is_rtl)

    if norm.get("_show_headline") and norm.get("target_job_title"):
        hl_txt = str(norm["target_job_title"]).strip()
        if hl_txt and not is_placeholder_text(hl_txt):
            is_rtl = _contains_arabic(hl_txt)
            p_hl = doc.add_paragraph(style="Normal")
            p_hl.paragraph_format.space_after = Pt(2)
            p_hl.paragraph_format.keep_with_next = True
            _add_formatted_runs(p_hl, hl_txt, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_ACCENT, base_bold=True)
            _set_paragraph_rtl(p_hl, is_rtl)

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
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        _add_formatted_runs(p, contact_line, is_rtl=is_rtl, font_size_pt=9.5, color_rgb=_COLOR_MUTED)
        _set_paragraph_rtl(p, is_rtl)

    is_ar_doc = (language or "").strip().lower() == "ar" or (
        _contains_arabic(norm.get("summary") or "")
        and not re.search(r"[A-Za-z]{4,}", norm.get("summary") or "")
    )
    titles = _CANONICAL_SECTION_TITLES_AR if is_ar_doc else _CANONICAL_SECTION_TITLES_EN

    # 2. PROFESSIONAL SUMMARY
    summary = (norm.get("summary") or "").strip()
    if summary and not is_placeholder_text(summary):
        is_rtl = _contains_arabic(summary)
        sum_title = "Professional Summary" if (bilingual_summary_title and not is_ar_doc) else titles["summary"]
        _add_cv_section_heading(doc, sum_title, is_rtl=is_ar_doc or is_rtl, all_caps_visual=(bilingual_summary_title and not is_ar_doc))
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        _add_formatted_runs(p, summary, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
        _set_paragraph_rtl(p, is_rtl)

    # 3. CORE SKILLS
    skills = [s for s in (norm.get("skills") or []) if s and not is_placeholder_text(s)]
    if skills:
        skills_str = " \u2022 ".join(skills)
        is_rtl = _contains_arabic(skills_str)
        _add_cv_section_heading(doc, titles["skills"], is_rtl=is_ar_doc or is_rtl)
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        _add_formatted_runs(p, skills_str, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
        _set_paragraph_rtl(p, is_rtl)

    # 4. PROFESSIONAL EXPERIENCE (2-line role headers + crisp ATS bullets)
    work_items = norm.get("work_history") or []
    rendered_roles: List[Tuple[str, str, List[str]]] = []
    for w in work_items:
        line1, line2 = format_work_role_two_lines(w)
        bullets = _clean_bullets_preserving_bold([str(b) for b in (w.get("highlights") or [])], summary_text=summary)
        if line1 or line2 or bullets:
            rendered_roles.append((line1, line2, bullets))
    if rendered_roles:
        _add_cv_section_heading(doc, titles["experience"], is_rtl=is_ar_doc)
        for line1, line2, bullets in rendered_roles:
            _add_cv_role_and_bullets(doc, line1 or None, bullets, [], meta_text=line2 or "")

    # 5. EDUCATION & CERTIFICATION (education entries + certification bullets together)
    edu_items = norm.get("education_items") or []
    edu_rendered = []
    for e in edu_items:
        ln = _format_education_line(e)
        if ln:
            sup = str(e.get("supporting_line") or "").strip() if isinstance(e, dict) else ""
            edu_rendered.append((ln, sup))
    certs = [str(c).strip() for c in (norm.get("certifications") or []) if c and not is_placeholder_text(str(c))]
    if edu_rendered or certs:
        _add_cv_section_heading(doc, titles["education"], is_rtl=is_ar_doc)
        for ln, sup in edu_rendered:
            is_rtl = _contains_arabic(ln)
            p = doc.add_paragraph(style="Normal")
            p.paragraph_format.space_after = Pt(1.5 if sup else 2.5)
            _add_formatted_runs(p, f"**{ln}**", is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE, base_bold=True)
            _set_paragraph_rtl(p, is_rtl)
            if sup:
                s_rtl = _contains_arabic(sup)
                p_sup = doc.add_paragraph(style="Normal")
                p_sup.paragraph_format.space_after = Pt(2.5)
                _add_formatted_runs(p_sup, sup, is_rtl=s_rtl, font_size_pt=9.5, color_rgb=_COLOR_MUTED, base_italic=True)
                _set_paragraph_rtl(p_sup, s_rtl)
        for c in certs:
            _add_docx_bullet(doc, c)

    # 6. PERSONAL DETAILS (optional, only if present)
    p_details = [str(pd).strip() for pd in (norm.get("personal_details") or []) if pd and not is_placeholder_text(str(pd))]
    if p_details:
        _add_cv_section_heading(doc, titles["personal_details"], is_rtl=is_ar_doc)
        for pd in p_details:
            _add_docx_bullet(doc, pd)

    # 7. LANGUAGES (optional, only if present)
    langs = [l for l in (norm.get("languages") or []) if l and not is_placeholder_text(l)]
    if langs:
        lang_str = " \u2022 ".join(langs)
        is_rtl = _contains_arabic(lang_str)
        _add_cv_section_heading(doc, titles["languages"], is_rtl=is_ar_doc or is_rtl)
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        _add_formatted_runs(p, lang_str, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
        _set_paragraph_rtl(p, is_rtl)

    # 8. REFERENCE (optional, only if present)
    refs = [str(r).strip() for r in (norm.get("references") or []) if r and not is_placeholder_text(str(r))]
    if refs:
        _add_cv_section_heading(doc, titles["references"], is_rtl=is_ar_doc)
        ref_str = " | ".join(refs) if len(refs) <= 2 and all(len(r) <= 45 for r in refs) else ""
        if ref_str:
            is_rtl = _contains_arabic(ref_str)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            _add_formatted_runs(p, ref_str, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
            _set_paragraph_rtl(p, is_rtl)
        else:
            for r in refs:
                _add_docx_bullet(doc, r)

    return True


def _render_parsed_sections_to_docx(
    doc: Document,
    parsed: Dict[str, Any],
    include_header: bool = True,
    extra_only: bool = False,
) -> None:
    """Renders _build_cv_markdown_sections output to strictly single-column ATS DOCX."""
    if include_header and not extra_only:
        if parsed["header_name"]:
            is_rtl = _contains_arabic(parsed["header_name"])
            p = doc.add_paragraph(style="Heading 1")
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            _add_formatted_runs(p, parsed["header_name"], is_rtl=is_rtl, font_size_pt=17, color_rgb=_COLOR_NAVY, base_bold=True)
            _set_paragraph_rtl(p, is_rtl)

        for sub in parsed["header_subtitles"]:
            is_rtl = _contains_arabic(sub)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            _add_formatted_runs(p, sub, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_ACCENT, base_bold=True)
            _set_paragraph_rtl(p, is_rtl)

        for contact in parsed["header_contacts"]:
            is_rtl = _contains_arabic(contact)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(5)
            _add_formatted_runs(p, contact, is_rtl=is_rtl, font_size_pt=9.5, color_rgb=_COLOR_MUTED)
            _set_paragraph_rtl(p, is_rtl)

        for ln in parsed["pre_section_body"]:
            s = ln.strip()
            if s.startswith(("- ", "* ", "• ")):
                b_raw = s[2:].strip()
                _add_docx_bullet(doc, b_raw)
            else:
                is_rtl = _contains_arabic(s)
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(3)
                _add_formatted_runs(p, s, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                _set_paragraph_rtl(p, is_rtl)

    if not extra_only:
        is_bilingual_doc = bool(parsed["extra_sections"] and any(_contains_arabic(ex["title"]) for ex in parsed["extra_sections"]))
        if parsed["summary"]:
            is_rtl = _contains_arabic(parsed["summary"])
            sum_title = "Professional Summary" if (is_bilingual_doc and not is_rtl) else "PROFESSIONAL SUMMARY"
            _add_cv_section_heading(doc, sum_title, is_rtl=is_rtl, all_caps_visual=(is_bilingual_doc and not is_rtl))
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            _add_formatted_runs(p, parsed["summary"], is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
            _set_paragraph_rtl(p, is_rtl)

        if parsed["skills_lines"]:
            _add_cv_section_heading(doc, "CORE SKILLS")
            for ln in parsed["skills_lines"]:
                s = ln.strip()
                if s.startswith(("- ", "* ", "• ")):
                    raw_b = s[2:].strip()
                    if raw_b:
                        _add_docx_bullet(doc, raw_b)
                else:
                    is_rtl = _contains_arabic(s)
                    p = doc.add_paragraph()
                    p.paragraph_format.space_after = Pt(3)
                    _add_formatted_runs(p, s, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                    _set_paragraph_rtl(p, is_rtl)

        if parsed["experience_blocks"]:
            _add_cv_section_heading(doc, "PROFESSIONAL EXPERIENCE")
            for blk in parsed["experience_blocks"]:
                _add_cv_role_and_bullets(doc, blk["header"], blk["bullets"], blk["paragraphs"])

        edu_blocks = parsed.get("education_blocks") or []
        cert_lines = parsed.get("certifications_lines") or []
        if edu_blocks or cert_lines:
            _add_cv_section_heading(doc, "EDUCATION & CERTIFICATION")
            for blk in edu_blocks:
                _add_cv_role_and_bullets(doc, blk["header"], blk["bullets"], blk["paragraphs"], meta_text="")
            for ln in cert_lines:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if raw_b:
                    _add_docx_bullet(doc, raw_b)

        pd_lines = parsed.get("personal_details_lines") or []
        if pd_lines:
            pd_clean = []
            for ln in pd_lines:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if raw_b:
                    pd_clean.append(raw_b)
            if pd_clean:
                _add_cv_section_heading(doc, "PERSONAL DETAILS")
                for raw_b in pd_clean:
                    _add_docx_bullet(doc, raw_b)

        if parsed["languages_lines"]:
            _add_cv_section_heading(doc, "LANGUAGES")
            for ln in parsed["languages_lines"]:
                s = ln.strip()
                if s.startswith(("- ", "* ", "• ")):
                    raw_b = s[2:].strip()
                    if raw_b:
                        _add_docx_bullet(doc, raw_b)
                else:
                    is_rtl = _contains_arabic(s)
                    p = doc.add_paragraph()
                    p.paragraph_format.space_after = Pt(3)
                    _add_formatted_runs(p, s, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                    _set_paragraph_rtl(p, is_rtl)

        ref_lines = parsed.get("references_lines") or []
        if ref_lines:
            ref_clean = []
            for ln in ref_lines:
                s = ln.strip()
                raw_b = s[2:].strip() if s.startswith(("- ", "* ", "• ")) else s
                if raw_b:
                    ref_clean.append(raw_b)
            if ref_clean:
                _add_cv_section_heading(doc, "REFERENCE")
                ref_str = " | ".join(ref_clean) if len(ref_clean) <= 2 and all(len(r) <= 45 for r in ref_clean) else ""
                if ref_str:
                    is_rtl = _contains_arabic(ref_str)
                    p = doc.add_paragraph()
                    p.paragraph_format.space_after = Pt(3)
                    _add_formatted_runs(p, ref_str, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                    _set_paragraph_rtl(p, is_rtl)
                else:
                    for raw_b in ref_clean:
                        _add_docx_bullet(doc, raw_b)

    group_fn = parsed["group_role_blocks_fn"]
    for extra in parsed["extra_sections"]:
        sec_title = extra["title"]
        sec_is_rtl = _contains_arabic(sec_title)
        blocks = group_fn(extra["lines"], dedup_summary="")
        if not blocks:
            continue
        _add_cv_section_heading(doc, sec_title, is_rtl=sec_is_rtl)
        for blk in blocks:
            _add_cv_role_and_bullets(doc, blk["header"], blk["bullets"], blk["paragraphs"])


def generate_cv_docx(
    content_text: str = "",
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    cv_data: Optional[dict] = None,
    page_mode: str = "2-page",
) -> bytes:
    """
    Compiles candidate CV into a strictly single-column ATS-optimized Word document (.docx).
    Uses native Word XML styles (Heading 1, Heading 2, Normal) with zero graphics/tables/photos.
    """
    doc = Document()
    is_compact = (page_mode or "2-page").strip().lower() == "1-page"
    _configure_docx_styles(doc, body_pt=10.0 if is_compact else 10.5)

    margin_tb = Inches(0.45 if is_compact else 0.55)
    margin_lr = Inches(0.55 if is_compact else 0.65)
    for section in doc.sections:
        section.top_margin = margin_tb
        section.bottom_margin = margin_tb
        section.left_margin = margin_lr
        section.right_margin = margin_lr

    rendered = False
    is_bilingual_combo = bool(content_text and _contains_arabic(content_text))
    if isinstance(cv_data, dict) and cv_data:
        if cv_data.get("_pre_normalized"):
            norm = dict(cv_data)
        else:
            norm = normalize_structured_cv(cv_data)
            if cv_data.get("_show_headline"):
                norm["_show_headline"] = True
            if cv_data.get("_clean_display_urls") and "linkedin_url" in cv_data:
                norm["linkedin_url"] = cv_data["linkedin_url"]
        rendered = _render_structured_cv_to_docx(
            doc,
            norm,
            candidate_name=candidate_name,
            language=str(cv_data.get("language") or ""),
            bilingual_summary_title=is_bilingual_combo,
        )
        if rendered and content_text and _contains_arabic(content_text) and not _contains_arabic(json.dumps(norm, ensure_ascii=False)):
            parsed_extra = _build_cv_markdown_sections(content_text, candidate_name=candidate_name)
            _render_parsed_sections_to_docx(doc, parsed_extra, include_header=False, extra_only=True)

    if not rendered:
        parsed = _build_cv_markdown_sections(content_text or "", candidate_name=candidate_name)
        _render_parsed_sections_to_docx(doc, parsed, include_header=True)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _populate_cl_header_container(
    container: Any,
    clean_name: str,
    clean_role: str,
    clean_company: str,
    contact_line: str,
    first_para: Optional[Any] = None,
) -> None:
    """Populates Cover Letter letterhead text cleanly (shared across photo, fallback, and no-photo modes)."""
    name_rtl = _contains_arabic(clean_name)
    p_name = first_para if first_para is not None else container.add_paragraph()
    p_name.paragraph_format.space_after = Pt(1.5)
    p_name.paragraph_format.keep_with_next = True
    _add_formatted_runs(p_name, clean_name, is_rtl=name_rtl, font_size_pt=16, color_rgb=_COLOR_NAVY, base_bold=True)
    _set_paragraph_rtl(p_name, name_rtl)

    if clean_role:
        role_rtl = _contains_arabic(clean_role)
        p_role = container.add_paragraph()
        p_role.paragraph_format.space_after = Pt(1.5)
        p_role.paragraph_format.keep_with_next = True
        _add_formatted_runs(p_role, clean_role, is_rtl=role_rtl, font_size_pt=11, color_rgb=_COLOR_ACCENT, base_bold=True)
        _set_paragraph_rtl(p_role, role_rtl)

    if contact_line:
        c_rtl = _contains_arabic(contact_line)
        p_contact = container.add_paragraph()
        p_contact.paragraph_format.space_after = Pt(1.5)
        _add_formatted_runs(p_contact, contact_line, is_rtl=c_rtl, font_size_pt=9.5, color_rgb=_COLOR_MUTED)
        _set_paragraph_rtl(p_contact, c_rtl)

    if clean_company and clean_company.lower() not in ("target employer", "company"):
        target_line = f"Application for {clean_role} at {clean_company}" if clean_role else f"To: Hiring Team, {clean_company}"
        t_rtl = _contains_arabic(target_line)
        p_target = container.add_paragraph()
        p_target.paragraph_format.space_after = Pt(2)
        _add_formatted_runs(p_target, target_line, is_rtl=t_rtl, font_size_pt=9.5, color_rgb=_COLOR_MUTED)
        _set_paragraph_rtl(p_target, t_rtl)


def generate_cover_letter_docx(
    content_text: str,
    candidate_name: str = "Candidate",
    target_role: str = "",
    target_company: str = "",
    photo_data: Optional[str] = None,
    candidate_location: str = "",
    candidate_phone: str = "",
    candidate_email: str = "",
    photo_mode: Optional[str] = None,
) -> bytes:
    """
    Compiles tailored STAR Cover Letter into a crisp 1-page Word document (.docx).
    Places candidate photograph in borderless header letterhead with preserved aspect ratio if provided.
    """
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
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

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

    name_rtl = _contains_arabic(clean_name)
    photo_rendered = False

    if photo_data:
        try:
            raw_b64 = photo_data.split(",")[-1] if "," in photo_data else photo_data
            img_bytes = base64.b64decode(raw_b64)
            img_stream = io.BytesIO(img_bytes)

            table = doc.add_table(rows=1, cols=2)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            _remove_table_borders(table)

            if name_rtl:
                cell_photo = table.cell(0, 0)
                cell_text = table.cell(0, 1)
                cell_photo.width = Inches(1.4)
                cell_text.width = Inches(5.8)
                p_photo = cell_photo.paragraphs[0]
                p_photo.alignment = WD_ALIGN_PARAGRAPH.LEFT
            else:
                cell_text = table.cell(0, 0)
                cell_photo = table.cell(0, 1)
                cell_text.width = Inches(5.8)
                cell_photo.width = Inches(1.4)
                p_photo = cell_photo.paragraphs[0]
                p_photo.alignment = WD_ALIGN_PARAGRAPH.RIGHT

            _populate_cl_header_container(
                cell_text,
                clean_name=clean_name,
                clean_role=clean_role,
                clean_company=clean_company,
                contact_line=contact_line,
                first_para=cell_text.paragraphs[0],
            )
            p_photo.add_run().add_picture(img_stream, width=Inches(1.0))
            photo_rendered = True
        except Exception as exc:
            logger.debug(f"Could not render photo in cover letter DOCX: {exc}")

    if not photo_rendered:
        _populate_cl_header_container(
            doc,
            clean_name=clean_name,
            clean_role=clean_role,
            clean_company=clean_company,
            contact_line=contact_line,
        )

    # Clean horizontal divider under letterhead
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_before = Pt(2)
    p_div.paragraph_format.space_after = Pt(8)
    _add_bottom_border(p_div, color_hex="CBD5E1", sz="6")

    clean_content = _clean_markdown(content_text)
    raw_lines = clean_content.splitlines()
    if raw_lines and raw_lines[0].strip().startswith("# "):
        first_h1 = _clean_candidate_name(raw_lines[0].strip()[2:])
        if first_h1.lower() == clean_name.lower():
            clean_content = "\n".join(raw_lines[1:]).strip()

    # Render paragraphs and markdown blocks cleanly while preserving single-newline sign-offs
    for block in clean_content.split("\n\n"):
        block_str = block.strip()
        if not block_str:
            continue

        block_lines = [ln.strip() for ln in block_str.splitlines() if ln.strip()]
        if not block_lines:
            continue

        # Check if block contains markdown headings or bullets
        has_structured_lines = any(
            ln.startswith(("# ", "## ", "- ", "* ", "• ")) or _is_role_header_line(ln) or ln in ("---", "___", "***")
            for ln in block_lines
        )

        if not has_structured_lines:
            joined = "\n".join(block_lines)
            is_rtl = _contains_arabic(joined)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(5.5)
            p.paragraph_format.line_spacing = 1.12
            _add_formatted_runs(p, joined, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
            _set_paragraph_rtl(p, is_rtl)
            continue

        for ln in block_lines:
            if ln in ("---", "___", "***"):
                continue
            is_rtl = _contains_arabic(ln)
            if ln.startswith("## "):
                _add_cv_section_heading(doc, ln[3:].strip(), is_rtl=is_rtl)
            elif ln.startswith("# "):
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.keep_with_next = True
                _add_formatted_runs(p, ln[2:].strip(), is_rtl=is_rtl, font_size_pt=12, color_rgb=_COLOR_NAVY, base_bold=True)
                _set_paragraph_rtl(p, is_rtl)
            elif _is_role_header_line(ln):
                sub = _strip_role_heading_markers(ln)
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.keep_with_next = True
                _add_formatted_runs(p, sub, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE, base_bold=True)
                _set_paragraph_rtl(p, is_rtl)
            elif ln.startswith(("- ", "* ", "• ")):
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.space_after = Pt(2.5)
                _add_formatted_runs(p, ln[2:].strip(), is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                _set_paragraph_rtl(p, is_rtl)
            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(5.5)
                p.paragraph_format.line_spacing = 1.12
                _add_formatted_runs(p, ln, is_rtl=is_rtl, font_size_pt=10.5, color_rgb=_COLOR_SLATE)
                _set_paragraph_rtl(p, is_rtl)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
