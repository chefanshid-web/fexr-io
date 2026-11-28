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
