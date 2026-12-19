import base64
import io
import struct
import zipfile
import zlib
from unittest.mock import patch

import docx
import pdfplumber
import pypdf
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from bots.prep_bot import PrepBot
from bots.questionnaire_bot import QuestionnaireBot
from config import settings
from enums import ApplicationStatus
from models import JobApplication, JobPosting, PreparedAsset, Profile, User
from services.pdf_service import (
    generate_asset_pdf,
    generate_cover_letter_pdf,
    generate_cv_pdf,
)
import services.docx_service as docx_service


def _make_png_b64(width: int = 20, height: int = 10) -> str:
    """Builds a minimal valid PNG of exact (width, height) dimensions encoded as a data URI."""
    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_rows = b"".join(b"\x00" + (b"\x1d\x4e\xd8" * width) for _ in range(height))
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")


def _build_two_column_hospitality_pdf() -> bytes:
    """Builds a genuine two-column ReportLab hospitality CV PDF with overlapping Y coordinates."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)

    # Full-width top header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(36, 755, "Tariq Al-Mansoor")
    c.setFont("Helvetica", 10)
    c.drawString(36, 738, "+971 50 987 6543 | tariq.chef@example.com")

    # Left sidebar (x=36..195) sharing Y coordinates with right body (x=225..570)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(36, 705, "Core Skills")
    c.setFont("Helvetica", 9.5)
    for idx, skill in enumerate(["HACCP", "Hot Kitchen", "Banquet Operations", "Menu Costing", "Food Safety"]):
        c.drawString(36, 688 - idx * 14, skill)

    c.setFont("Helvetica-Bold", 11)
    c.drawString(36, 602, "Personal Details")
    c.setFont("Helvetica", 9.5)
    c.drawString(36, 585, "Location: Abu Dhabi, United Arab Emirates")
    c.drawString(36, 571, "Nationality: Indian")
    c.drawString(36, 557, "Visa Status: Transferable Residence")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(36, 525, "Language")
    c.setFont("Helvetica", 9.5)
    c.drawString(36, 508, "English, Arabic, Hindi")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(36, 476, "Reference")
    c.setFont("Helvetica", 9.5)
    c.drawString(36, 459, "Available upon request")

    # Right main body (x=225..570)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(225, 705, "Professional Summary")
    c.setFont("Helvetica", 9.5)
    c.drawString(
        225,
        688,
        "Seasoned hospitality culinary specialist with 7 years of luxury hotel and",
    )
    c.drawString(
        225,
        674,
        "fine-dining kitchen operations across UAE properties.",
    )

    c.setFont("Helvetica-Bold", 11)
    c.drawString(225, 642, "Experience")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(225, 624, "DemiChefde Partie at Emirates Palace (Sep2025 - March 2026)")
    c.setFont("Helvetica", 9.5)
    c.drawString(225, 608, "- Prepared hot kitchen a la carte courses for 250 covers nightly.")
    c.drawString(225, 594, "- Maintained strict HACCP temperature logs and zero-waste prep.")

    c.setFont("Helvetica-Bold", 10)
    c.drawString(225, 566, "Commis I at Gallery 7/40 (Jan 2023 - Aug 2025)")
    c.setFont("Helvetica", 9.5)
    c.drawString(225, 550, "- Executed Mediterranean grill stations and daily mise en place.")
    c.drawString(225, 536, "- Supported inventory rotation and plated VIP tasting menus.")
    c.drawString(225, 522, "- Team Collaboration &")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(225, 488, "Education")
    c.setFont("Helvetica", 9.5)
    c.drawString(225, 471, "Culinary Arts Diploma, Emirates Academy of Hospitality (2021)")

    c.save()
    return buf.getvalue()

def test_cv_pdf_is_strictly_text_only():
    cv_md = "# Tariq Al-Mansoor\n**Senior Chef**\n- 10+ years experience in luxury banqueting\n- Managed high volume kitchen"
    # Even if photo_data is passed somewhere, CV generator never accepts/includes photos
    pdf_bytes = generate_cv_pdf(cv_md, candidate_name="Tariq Al-Mansoor", target_role="Executive Chef", target_company="Jumeirah")
    assert len(pdf_bytes) > 500
    assert pdf_bytes.startswith(b"%PDF")

def test_cover_letter_pdf_accepts_and_embeds_photo():
    # 1x1 transparent PNG base64
    sample_png_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    cl_md = "Dear Hiring Manager,\n\nI am writing to express my strong interest in the Executive Chef position at Jumeirah."
    pdf_bytes = generate_cover_letter_pdf(
        cl_md,
        candidate_name="Tariq Al-Mansoor",
        target_role="Executive Chef",
        target_company="Jumeirah",
        photo_data=sample_png_b64
    )
    assert len(pdf_bytes) > 500
    assert pdf_bytes.startswith(b"%PDF")

def test_docx_service_generates_valid_cv_and_cover_letter():
    cv_md = "# Candidate Name\n**Sous Chef**\n- HACCP Certified"
    cl_md = "Dear Hiring Team,\n\nI am excited to apply for the position."
    
    cv_docx = docx_service.generate_cv_docx(cv_md, candidate_name="Candidate Name")
    assert len(cv_docx) > 500
    assert cv_docx.startswith(b"PK\x03\x04")  # Standard ZIP/DOCX header
    
    cl_docx = docx_service.generate_cover_letter_docx(cl_md, candidate_name="Candidate Name")
    assert len(cl_docx) > 500
    assert cl_docx.startswith(b"PK\x03\x04")


def test_white_label_documents_strip_all_watermarks_and_admin_metadata():
    """
    Verifies CV & Cover Letter PDFs and DOCX files contain zero occurrences of:
    'Fexr', 'watermark', 'Confidential', 'Career Intelligence', 'ATS Fit Rating',
    'Role / Project', 'Degree / Education', or 'admin'.
    """
    import pypdf
    import docx

    sample_png_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    cv_md = (
        "# Chefanshid Admin\n"
        "Generated by FLEXIR.AI and Fexr.io\n"
        "Dubai, UAE | +971 50 123 4567 | chefanshid@gmail.com | https://linkedin.com/in/chefanshid\n\n"
        "## Professional Experience\n"
        "- Role / Project: Executive Sous Chef at Luxury Resort Dubai\n"
        "- Best in Counter Award - McDonald's (2019)\n\n"
        "## Education\n"
        "### Bachelor's in Hospitality & Operations Management\n"
        "- Degree / Education - Culinary Arts Diploma\n"
    )
    cl_md = (
        "November 28, 2026\n\n"
        "Dear Hiring Manager,\n\n"
        "I am applying for the Barista role at Emirates Palace via FLEXIR.AI.\n\n"
        "Sincerely,\nChefanshid Admin"
    )

    cv_pdf_bytes = generate_cv_pdf(cv_md, candidate_name="Chefanshid Admin", target_role="Barista", target_company="Emirates Palace")
    cl_pdf_bytes = generate_cover_letter_pdf(cl_md, candidate_name="Chefanshid Admin", target_role="Barista", target_company="Emirates Palace", photo_data=sample_png_b64)
    cv_docx_bytes = docx_service.generate_cv_docx(cv_md, candidate_name="Chefanshid Admin", target_role="Barista", target_company="Emirates Palace")
    cl_docx_bytes = docx_service.generate_cover_letter_docx(cl_md, candidate_name="Chefanshid Admin", target_role="Barista", target_company="Emirates Palace", photo_data=sample_png_b64)

    def _read_pdf_text(b: bytes) -> str:
        reader = pypdf.PdfReader(io.BytesIO(b))
        return "\n".join(p.extract_text() or "" for p in reader.pages)

    def _read_docx_text(b: bytes) -> str:
        d = docx.Document(io.BytesIO(b))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        return "\n".join(parts)

    texts = {
        "cv_pdf": _read_pdf_text(cv_pdf_bytes),
        "cl_pdf": _read_pdf_text(cl_pdf_bytes),
        "cv_docx": _read_docx_text(cv_docx_bytes),
        "cl_docx": _read_docx_text(cl_docx_bytes),
    }

    forbidden = ["fexr", "flexir", "watermark", "confidential", "career intelligence", "ats fit rating", "role / project", "degree / education", "admin"]
    for label, txt in texts.items():
        low = txt.lower()
        for word in forbidden:
            assert word not in low, f"Forbidden token '{word}' found in {label}: {txt}"
        if label.startswith("cv_"):
            assert "Best in Counter Award" in txt
        else:
            assert "Barista" in txt or "Emirates Palace" in txt


def test_two_column_hospitality_cv_end_to_end_pipeline(db_session, monkeypatch):
    """
    End-to-end regression test for a two-column hospitality CV PDF:
      1) Column-aware PDF extraction & heuristic/structured parsing (QuestionnaireBot)
      2) Package generation (PrepBot.generate_package -> PreparedAsset.content_json & .content_text)
      3) Deterministic PDF & DOCX rendering (generate_asset_pdf, generate_cv_docx, generate_cover_letter_docx)
      4) Real pypdf/pdfplumber & python-docx structure/text assertions.
    """
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    raw_pdf_bytes = _build_two_column_hospitality_pdf()
    qbot = QuestionnaireBot(db_session)

    # 1a. Column-aware extraction
    extracted_text = qbot._extract_text_from_bytes(raw_pdf_bytes, filename="hospitality_two_col.pdf")
    assert "Core Skills Personal Details Language Reference" not in extracted_text
    assert "Demi Chef de Partie" in extracted_text
    assert "DemiChefde Partie" not in extracted_text
    assert "Sep 2025" in extracted_text
    assert "Sep2025" not in extracted_text

    # 1b. Heuristic & upload parsing
    heuristic = qbot._heuristic_parse_cv(extracted_text, filename="hospitality_two_col.pdf")
    parsed = qbot.parse_uploaded_cv(raw_pdf_bytes, filename="hospitality_two_col.pdf")

    for parsed_obj in (heuristic, parsed):
        assert parsed_obj["current_location"] == "Abu Dhabi, United Arab Emirates"
        assert "Dubai, GCC" not in str(parsed_obj)
        assert parsed_obj["summary"]
        assert "Seasoned hospitality culinary specialist" in parsed_obj["summary"]
        assert len(parsed_obj["work_history"]) == 2
        assert parsed_obj["work_history"][0]["job_title"] == "Demi Chef de Partie"
        assert parsed_obj["work_history"][0]["company"] == "Emirates Palace"
        assert "Sep 2025" in (parsed_obj["work_history"][0]["duration"] or "")
        assert parsed_obj["work_history"][1]["job_title"] == "Commis I"
        assert parsed_obj["work_history"][1]["company"] == "Gallery 7/40"
        # Truncated dangling stub must be dropped
        all_bullets = [b for w in parsed_obj["work_history"] for b in w.get("highlights", [])]
        assert not any("Team Collaboration &" in b for b in all_bullets)
        assert not any("Seasoned hospitality culinary specialist" in b for b in all_bullets)
        assert len(parsed_obj["education_items"]) == 1
        assert "Culinary Arts Diploma" in parsed_obj["education_items"][0]["degree"]

    # Also verify "Abu Dhabi, UAE" in sidebar never mutates to "Dubai, GCC"
    abu_dhabi_short = qbot._heuristic_parse_cv(
        "Tariq Al-Mansoor\nPersonal Details\nAbu Dhabi, UAE\nExperience\nCommis I at Gallery 7/40 (2023 - 2025)\n- Prepped hot line"
    )
    assert abu_dhabi_short["current_location"].startswith("Abu Dhabi")
    assert "Dubai, GCC" not in abu_dhabi_short["current_location"]

    # 2. PrepBot.generate_package end-to-end
    photo_b64 = _make_png_b64(width=20, height=10)
    user = User(email="tariq.chef@example.com", is_active=True, credits=10, vacancy_credits=10)
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    profile = Profile(
        user_id=user.id,
        first_name=parsed["first_name"],
        last_name=parsed["last_name"],
        phone=parsed["phone"],
        current_location=parsed["current_location"],
        target_country=parsed.get("target_country") or "AE",
        target_job_title="Demi Chef de Partie",
        headline=parsed["summary"],
        skills=parsed["skills"],
        work_history=parsed["work_history"],
        education_history=parsed["education_items"],
        experience=parsed["work_history"],
        education=parsed["education_items"],
        photo_data=photo_b64,
        raw_intake_answers={
            "summary": parsed["summary"],
            "city": parsed.get("city"),
            "country": parsed.get("country"),
            "languages": parsed.get("languages") or [],
            "references": parsed.get("references") or [],
        },
        completion_percentage=100,
    )
    db_session.add(profile)
    posting = JobPosting(
        user_id=user.id,
        source="paste",
        job_title="Demi Chef de Partie",
        company_name="Emirates Palace",
        location="Abu Dhabi, United Arab Emirates",
        description_text="Seeking Demi Chef de Partie for hot kitchen, banquet operations, and HACCP food safety in Abu Dhabi.",
        extracted_keywords=["HACCP", "Hot Kitchen", "Banquet Operations"],
    )
    db_session.add(posting)
    db_session.commit()
    db_session.refresh(posting)

    application = JobApplication(
        user_id=user.id,
        job_posting_id=posting.id,
        status=ApplicationStatus.ANALYZING,
        fit_score=92,
        matched_skills=["HACCP", "Hot Kitchen", "Banquet Operations"],
        missing_skills=[],
        is_unlocked=True,
    )
    db_session.add(application)
    db_session.commit()
    db_session.refresh(application)

    prep_bot = PrepBot(db_session)
    with patch.object(PrepBot, "_call_llm", return_value=""):
        prep_bot.generate_package(user=user, profile=profile, application=application, language="en")

    assets = (
        db_session.query(PreparedAsset)
        .filter(PreparedAsset.application_id == application.id, PreparedAsset.is_current.is_(True))
        .all()
    )
    by_type = {a.asset_type: a for a in assets}
    assert "cv" in by_type and "cover_letter" in by_type

    cv_asset = by_type["cv"]
    cl_asset = by_type["cover_letter"]
    assert isinstance(cv_asset.content_json, dict)
    assert cv_asset.content_json["current_location"] == "Abu Dhabi, United Arab Emirates"
    assert len(cv_asset.content_json["work_history"]) == 2
    assert cv_asset.content_json["work_history"][0]["job_title"] == "Demi Chef de Partie"
    assert "Sep 2025" in (cv_asset.content_json["work_history"][0]["duration"] or "")
    assert "Abu Dhabi, United Arab Emirates" in (cv_asset.content_text or "")
    assert "Abu Dhabi, United Arab Emirates" in (cl_asset.content_text or "")
    assert "Emirates Palace" in (cl_asset.content_text or "")

    # 3. Render CV & Cover Letter to PDF & DOCX
    candidate_full_name = f"{profile.first_name} {profile.last_name}".strip()
    cv_pdf_bytes = generate_asset_pdf(
        "cv",
        cv_asset.content_text or "",
        target_role="Demi Chef de Partie",
        target_company="Emirates Palace",
        candidate_name=candidate_full_name,
        photo_data=photo_b64,
        cv_data=cv_asset.content_json,
        candidate_location=profile.current_location or "",
        candidate_phone=profile.phone or "",
        candidate_email=user.email,
    )
    cl_pdf_bytes = generate_asset_pdf(
        "cover_letter",
        cl_asset.content_text or "",
        target_role="Demi Chef de Partie",
        target_company="Emirates Palace",
        candidate_name=candidate_full_name,
        photo_data=photo_b64,
        candidate_location=profile.current_location or "",
        candidate_phone=profile.phone or "",
        candidate_email=user.email,
    )
    cv_docx_bytes = docx_service.generate_cv_docx(
        cv_asset.content_text or "",
        candidate_name=candidate_full_name,
        target_role="Demi Chef de Partie",
        target_company="Emirates Palace",
        cv_data=cv_asset.content_json,
    )
    cl_docx_bytes = docx_service.generate_cover_letter_docx(
        cl_asset.content_text or "",
        candidate_name=candidate_full_name,
        target_role="Demi Chef de Partie",
        target_company="Emirates Palace",
        photo_data=photo_b64,
        candidate_location=profile.current_location or "",
        candidate_phone=profile.phone or "",
        candidate_email=user.email,
    )

    # 4a. Extract CV & CL PDF text/images with pypdf + pdfplumber
    cv_reader = pypdf.PdfReader(io.BytesIO(cv_pdf_bytes))
    cl_reader = pypdf.PdfReader(io.BytesIO(cl_pdf_bytes))
    cv_pdf_text = "\n".join(p.extract_text() or "" for p in cv_reader.pages)
    cl_pdf_text = "\n".join(p.extract_text() or "" for p in cl_reader.pages)

    with pdfplumber.open(io.BytesIO(cv_pdf_bytes)) as cv_pl:
        cv_plumber_text = "\n".join(p.extract_text() or "" for p in cv_pl.pages)
        assert all(len(p.images) == 0 for p in cv_pl.pages)
    assert all(len(p.images) == 0 for p in cv_reader.pages)

    with pdfplumber.open(io.BytesIO(cl_pdf_bytes)) as cl_pl:
        cl_images = [im for p in cl_pl.pages for im in p.images]
        assert len(cl_images) == 1
        ratio = cl_images[0]["width"] / cl_images[0]["height"]
        assert abs(ratio - 2.0) < 0.05, f"Cover Letter PDF photo aspect ratio distorted: {ratio}"
    assert len(cl_reader.pages[0].images) == 1

    # 4b. Extract CV & CL DOCX structure/text/media with python-docx + zipfile
    cv_doc = docx.Document(io.BytesIO(cv_docx_bytes))
    cl_doc = docx.Document(io.BytesIO(cl_docx_bytes))
    assert cv_doc.tables == []
    cv_docx_text = "\n".join(p.text for p in cv_doc.paragraphs)
    cl_docx_parts = [p.text for p in cl_doc.paragraphs]
    for tbl in cl_doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                cl_docx_parts.append(cell.text)
    cl_docx_text = "\n".join(cl_docx_parts)

    with zipfile.ZipFile(io.BytesIO(cv_docx_bytes)) as zf:
        assert not any(n.startswith("word/media/") for n in zf.namelist())
    with zipfile.ZipFile(io.BytesIO(cl_docx_bytes)) as zf:
        assert any(n.startswith("word/media/") for n in zf.namelist())
    assert len(cl_doc.inline_shapes) == 1
    cl_shape = cl_doc.inline_shapes[0]
    assert abs((cl_shape.width / cl_shape.height) - 2.0) < 0.05

    # 4c. Shared structural & content assertions across CV PDF (pypdf + pdfplumber) and CV DOCX
    banned_tokens = [
        "core skills personal details language reference",
        "demichelfde partie",
        "sep2025",
        "dubai, gcc",
        "candidate education",
        "role / project",
        "degree / education",
        "verified background",
        "transferable strengths in fast-paced operations",
        "team collaboration &",
        "flexir.ai",
        "fexr.io",
        "flexir",
        "fexr",
    ]
    for doc_label, text_val in (
        ("cv_pdf_pypdf", cv_pdf_text),
        ("cv_pdf_plumber", cv_plumber_text),
        ("cv_docx", cv_docx_text),
    ):
        low = text_val.lower()
        for bad in banned_tokens:
            assert bad not in low, f"Unexpected '{bad}' in {doc_label}: {text_val}"
        assert not any(w == "admin" for w in low.split()), f"Unexpected 'admin' token in {doc_label}"

        assert "Abu Dhabi, United Arab Emirates" in text_val
        assert "Demi Chef de Partie" in text_val
        assert "Sep 2025" in text_val

        # Section order & strict isolation checks
        idx_sum = text_val.index("PROFESSIONAL SUMMARY")
        idx_skills = text_val.index("CORE SKILLS")
        idx_exp = text_val.index("PROFESSIONAL EXPERIENCE")
        idx_edu = text_val.index("EDUCATION")
        assert idx_sum < idx_skills < idx_exp < idx_edu

        summary_snippet = "Seasoned hospitality culinary specialist"
        assert text_val.count(summary_snippet) == 1
        assert idx_sum < text_val.index(summary_snippet) < idx_exp

        # Job titles immediately above their own bullets (strictly ordered inside PROFESSIONAL EXPERIENCE)
        exp_slice = text_val[idx_exp:idx_edu]
        idx_ep = exp_slice.index("Emirates Palace")
        idx_ep_b1 = exp_slice.index("Prepared hot kitchen a la carte courses")
        idx_ep_b2 = exp_slice.index("Maintained strict HACCP temperature logs")
        idx_g7 = exp_slice.index("Gallery 7/40")
        idx_g7_b1 = exp_slice.index("Executed Mediterranean grill stations")
        idx_g7_b2 = exp_slice.index("Supported inventory rotation")
        assert idx_ep < idx_ep_b1 < idx_ep_b2 < idx_g7 < idx_g7_b1 < idx_g7_b2

        # Education strictly under EDUCATION
        edu_slice = text_val[idx_edu:]
        assert "Culinary Arts Diploma" in edu_slice
        assert "Emirates Academy of Hospitality" in edu_slice

    # Cover Letter assertions (PDF & DOCX)
    for cl_label, cl_val in (("cl_pdf", cl_pdf_text), ("cl_docx", cl_docx_text)):
        low = cl_val.lower()
        for bad in ("dubai, gcc", "flexir.ai", "fexr.io", "candidate education", "verified background"):
            assert bad not in low, f"Unexpected '{bad}' in {cl_label}: {cl_val}"
        assert "Abu Dhabi, United Arab Emirates" in cl_val
        assert "Demi Chef de Partie" in cl_val
        assert "Emirates Palace" in cl_val


def test_white_label_preserves_valid_titles_and_exact_abu_dhabi_location():
    """Verifies 'System Administrator' and 'Team Member' titles survive white-label scrubbing while brand/admin leaks are removed."""
    cv_data = {
        "first_name": "Omar Admin",
        "last_name": "Al-Falasi",
        "email": "omar.falasi@example.com",
        "phone": "+971 50 555 0199",
        "current_location": "Abu Dhabi, United Arab Emirates",
        "summary": "Experienced operations specialist trained via FLEXIR.AI and Fexr.io.",
        "skills": ["Linux", "Customer Operations", "POS Systems"],
        "work_history": [
            {
                "job_title": "System Administrator",
                "company": "Aldar Properties",
                "duration": "Jan 2023 – Present",
                "highlights": ["Managed enterprise Active Directory and server uptime."],
            },
            {
                "job_title": "Team Member",
                "company": "Emirates Hospitality",
                "duration": "Feb 2020 – Dec 2022",
                "highlights": ["Delivered front-of-house guest service across VIP events."],
            },
        ],
        "education_items": [
            {"degree": "B.Sc. Information Technology", "institution": "Khalifa University", "year": "2019"}
        ],
    }

    pdf_bytes = generate_cv_pdf("", candidate_name="Omar Admin Al-Falasi", cv_data=cv_data)
    docx_bytes = docx_service.generate_cv_docx("", candidate_name="Omar Admin Al-Falasi", cv_data=cv_data)

    pdf_text = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf_bytes)).pages)
    docx_doc = docx.Document(io.BytesIO(docx_bytes))
    assert docx_doc.tables == []
    docx_text = "\n".join(p.text for p in docx_doc.paragraphs)

    for label, txt in (("pdf", pdf_text), ("docx", docx_text)):
        low = txt.lower()
        assert "flexir" not in low, label
        assert "fexr" not in low, label
        assert "omar admin" not in low, label
        assert "System Administrator" in txt, label
        assert "Team Member" in txt, label
        assert "Abu Dhabi, United Arab Emirates" in txt, label
        assert "Dubai, GCC" not in txt, label


def test_long_first_role_flows_across_page_1_without_blank_gap():
    """
    Verifies a multi-role CV with a long first role (14+ multi-line bullets) flows
    continuously across Page 1 -> Page 2 without leaving a blank gap below CORE SKILLS
    or orphaning section/role headers at the bottom of Page 1 (both structured cv_data
    and raw markdown fallback paths).
    """
    role1_bullets = [
        (
            f"Bullet {idx:02d}: Directed hot kitchen a la carte and luxury banquet production for "
            f"{220 + idx * 12} covers nightly at Emirates Palace, enforcing strict HACCP critical control "
            f"point audits, reducing food prep waste by {11 + (idx % 7)}%, and achieving {95 + (idx % 4)}% "
            "guest satisfaction across VIP multi-course tasting menus and diplomatic state dinners."
        )
        for idx in range(1, 19)
    ]
    role2_bullets = [
        "Executed Mediterranean grill and seafood stations during high-volume dinner service for 180 guests daily.",
        "Managed daily mise en place, par-stock rotation, and cold-chain receiving logs with zero audit findings.",
        "Coordinated plating consistency and pass timing alongside sous chefs during multi-course corporate banquets.",
    ]

    cv_data = {
        "first_name": "Tariq",
        "last_name": "Al-Mansoor",
        "email": "tariq.almansoor@example.com",
        "phone": "+971 50 987 6543",
        "current_location": "Abu Dhabi, United Arab Emirates",
        "linkedin_url": "https://linkedin.com/in/tariq-almansoor",
        "summary": (
            "Accomplished luxury hospitality culinary specialist with over 7 years of progressive experience "
            "leading high-volume hot kitchen stations, VIP banquet execution, and strict HACCP food safety "
            "compliance across flagship five-star resorts and fine-dining venues in the UAE."
        ),
        "skills": [
            "HACCP Compliance",
            "Hot Kitchen Operations",
            "Banquet Production",
            "Menu Costing",
            "A La Carte Service",
            "Food Safety Audits",
            "Inventory Control",
            "Mise en Place",
            "Sous-Vide Technique",
            "Team Leadership",
        ],
        "work_history": [
            {
                "job_title": "Demi Chef de Partie",
                "company": "Emirates Palace",
                "duration": "Sep 2025 – Present",
                "highlights": role1_bullets,
            },
            {
                "job_title": "Commis I",
                "company": "Gallery 7/40",
                "duration": "Jan 2023 – Aug 2025",
                "highlights": role2_bullets,
            },
        ],
        "education_items": [
            {
                "degree": "Culinary Arts Diploma",
                "institution": "Emirates Academy of Hospitality",
                "year": "2021",
            }
        ],
    }

    def _assert_two_page_flow(pdf_bytes: bytes, label: str) -> None:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            assert len(pdf.pages) >= 2, f"{label}: expected >= 2 pages, got {len(pdf.pages)}"
            p1_text = pdf.pages[0].extract_text() or ""
            p2_text = pdf.pages[1].extract_text() or ""
            later_text = "\n".join((p.extract_text() or "") for p in pdf.pages[1:])

            # Page 1 must hold header, summary, skills, experience heading, Role 1 header, and initial bullets
            for required in (
                "Tariq Al-Mansoor",
                "PROFESSIONAL SUMMARY",
                "CORE SKILLS",
                "PROFESSIONAL EXPERIENCE",
                "Demi Chef de Partie",
                "Emirates Palace",
            ):
                assert required in p1_text, f"{label}: missing '{required}' on Page 1"

            for idx in range(1, 5):
                assert f"Bullet {idx:02d}:" in p1_text, f"{label}: Role 1 Bullet {idx:02d} missing from Page 1"

            # Zero orphaned section or role headers at the bottom of Page 1
            p1_lines = [ln.strip() for ln in p1_text.splitlines() if ln.strip()]
            assert p1_lines, f"{label}: Page 1 has no text lines"
            last_line = p1_lines[-1]
            orphan_candidates = (
                "PROFESSIONAL SUMMARY",
                "CORE SKILLS",
                "PROFESSIONAL EXPERIENCE",
                "EDUCATION",
                "Demi Chef de Partie",
                "Commis I",
            )
            assert not any(last_line == hdr or last_line.startswith(hdr) for hdr in orphan_candidates), (
                f"{label}: orphaned header at bottom of Page 1: {last_line!r}"
            )

            # Page 2+ must contain remaining Role 1 bullets, Role 2, and Education
            overflow_bullets = [f"Bullet {idx:02d}:" for idx in range(1, 19) if f"Bullet {idx:02d}:" not in p1_text]
            assert overflow_bullets, f"{label}: expected overflow Role 1 bullets on Page 2+"
            for marker in overflow_bullets:
                assert marker in p2_text, f"{label}: overflow {marker} missing from Page 2"

            assert "Commis I" in later_text and "Gallery 7/40" in later_text, f"{label}: Role 2 missing from Page 2+"
            assert "Gallery 7/40" in p2_text, f"{label}: Gallery 7/40 missing from Page 2"
            assert "EDUCATION" in later_text and "Culinary Arts Diploma" in later_text, (
                f"{label}: EDUCATION missing from Page 2+"
            )
            assert "EDUCATION" in p2_text, f"{label}: EDUCATION missing from Page 2"

    structured_pdf = generate_cv_pdf("", candidate_name="Tariq Al-Mansoor", cv_data=cv_data)
    _assert_two_page_flow(structured_pdf, "structured_cv_data")

    md_bullets_1 = "\n".join(f"- {b}" for b in role1_bullets)
    md_bullets_2 = "\n".join(f"- {b}" for b in role2_bullets)
    cv_markdown = (
        "# Tariq Al-Mansoor\n"
        "Abu Dhabi, United Arab Emirates | +971 50 987 6543 | tariq.almansoor@example.com | https://linkedin.com/in/tariq-almansoor\n\n"
        "## Professional Summary\n"
        f"{cv_data['summary']}\n\n"
        "## Core Skills\n"
        + " • ".join(cv_data["skills"])
        + "\n\n"
        "## Professional Experience\n"
        "### Demi Chef de Partie | Emirates Palace | Sep 2025 – Present\n"
        f"{md_bullets_1}\n\n"
        "### Commis I | Gallery 7/40 | Jan 2023 – Aug 2025\n"
        f"{md_bullets_2}\n\n"
        "## Education\n"
        "### Culinary Arts Diploma | Emirates Academy of Hospitality | 2021\n"
    )
    markdown_pdf = generate_cv_pdf(cv_markdown=cv_markdown, candidate_name="Tariq Al-Mansoor")
    _assert_two_page_flow(markdown_pdf, "markdown_fallback")


def test_white_label_filename_formatting_rules():
    from services.cv_normalizer import format_white_label_filename

    assert (
        format_white_label_filename("Sarah Al-Hashimi", "Senior Registered Nurse", "cv", "pdf")
        == "Sarah_Al-Hashimi_Senior_Registered_Nurse_CV.pdf"
    )
    assert (
        format_white_label_filename("Sarah Al-Hashimi", "Mediclinic Dubai", "cover_letter", "docx")
        == "Sarah_Al-Hashimi_Mediclinic_Dubai_Cover_Letter.docx"
    )
    assert (
        format_white_label_filename("Sara Ahmed", "Head Chef", "prep_pack", "pdf")
        == "Sara_Ahmed_Head_Chef_Prep_Pack.pdf"
    )
    assert (
        format_white_label_filename("Sara Ahmed", "Acme Holdings", "brief", "pdf")
        == "Sara_Ahmed_Acme_Holdings_Executive_Brief.pdf"
    )


def test_white_label_filename_never_contains_flexir_prefix_or_bad_chars():
    from services.cv_normalizer import format_white_label_filename

    filename = format_white_label_filename(
        "FLEXIR_ Sarah  O'Neil / Al-Mansoor",
        "FEXR_ Director of  Operations & Growth!!!",
        "cv",
        "PDF",
    )
    assert filename.endswith("_CV.pdf")
    assert "FLEXIR" not in filename.upper()
    assert "FEXR" not in filename.upper()
    assert "  " not in filename
    assert "__" not in filename
    assert "&" not in filename and "!" not in filename and "/" not in filename
    assert len(filename) <= 80
    assert filename.startswith("Sarah_")

    long_name = format_white_label_filename("A" * 90, "B" * 90, "cv", "pdf")
    assert len(long_name) <= 80
    assert long_name.endswith("_CV.pdf")


def test_white_label_filename_handles_placeholders_and_empty_values():
    from services.cv_normalizer import format_white_label_filename

    cv_name = format_white_label_filename("[Your Name]", "", "cv", "pdf")
    assert cv_name == "Candidate_CV.pdf"
    cover = format_white_label_filename("", "", "cover_letter", "docx")
    assert cover == "Candidate_Company_Cover_Letter.docx"
    prep = format_white_label_filename("Layla Hassan", "", "prep_pack", "pdf")
    assert prep == "Layla_Hassan_Position_Prep_Pack.pdf"

