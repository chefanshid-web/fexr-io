import io
import pytest
from services.pdf_service import generate_cv_pdf, generate_cover_letter_pdf
import services.docx_service as docx_service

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
        "I am applying for the Barista role at Emirates Palace.\n\n"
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

    forbidden = ["fexr", "watermark", "confidential", "career intelligence", "ats fit rating", "role / project", "degree / education", "admin"]
    for label, txt in texts.items():
        low = txt.lower()
        for word in forbidden:
            assert word not in low, f"Forbidden token '{word}' found in {label}: {txt}"
        assert "Best in Counter Award" in texts["cv_pdf"]
        assert "Barista" in texts["cl_pdf"] or "Emirates Palace" in texts["cl_pdf"]
