"""
tests/test_ats_8_rule_engine.py
-------------------------------
Comprehensive verification for the FLEXIR.AI 8-Rule ATS CV Builder,
/ats-check Engine, HITL Clarification Loop, 6-Dimension Genuine Score Breakdown,
FINAL_QA Highlight Test, and Watermark-Free PDF/DOCX Exporters.
"""

from __future__ import annotations

import io
import uuid
from unittest.mock import patch

import docx
import pypdf
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from models import CVSession
from services.ats_final_qa import assemble_final_cv, run_highlight_test
from services.ats_preflight import (
    DOMAIN_ACRONYM_SEED,
    RELOCATION_TAG_TEXT,
    audit_and_fix_spelling,
    build_seeded_spellchecker,
    fix_allowlist_spacing,
)
from services.ats_scoring import compute_six_dimension_score


def _make_fajfar_messy_pdf() -> bytes:
    """Builds Muhammed Fajfar's messy original CV as a valid single-column PDF."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 750
    lines = [
        "Muhammed Fajfar",
        "Kochi, India | +91 98765 43210 | fajfar.k@example.com | https://www.linkedin.com/in/fajfar-developer | https://github.com/fajfar-dev",
        "PROFESSIONAL SUMMARY",
        "Detail-oriented Billing& Store professional with 6 years of experience in POS billing, P&L tracking, and 24/7 retail operations.",
        "CORE SKILLS",
        "POS Billing, Inventory& Stock, Customer Service/Support, Python, HTML/CSS, B2B/B2C, UI/UX",
        "PROFESSIONAL EXPERIENCE",
        "Billing& Store Executive | Lulu Hypermarket | Feb 2025 - Present",
        "- Handled daily POS billing and customer checkout",
        "- Managed stock replenishment and cash tally",
        "Store Assistant | Reliance Retail | Jan 2023 - Present",
        "- Assisted floor customers and shelf restocking",
        "Junior Web Developer Intern | CodeCraft Solutions | Jun 2021 - Dec 2021",
        "- Built HTML pages and tested backend forms",
        "EDUCATION",
        "Bachelor of Computer Applications(BCA), University of Calicut, 2021",
    ]
    c.setFont("Helvetica", 10)
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


def _make_blank_image_like_pdf(pages: int = 1) -> bytes:
    """Builds a PDF with < 50 words/page (Canva / image-only simulation)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for i in range(pages):
        c.setFont("Helvetica", 10)
        c.drawString(50, 700, f"Page {i + 1}")
        c.showPage()
    c.save()
    return buf.getvalue()


def _make_two_column_pdf() -> bytes:
    """Builds a 2-column PDF to verify top-to-bottom, left-to-right column flattening."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 750, "Amina Hassan")
    c.setFont("Helvetica", 9.5)
    # Left column (x=40)
    left_lines = [
        "CONTACT",
        "Dubai, UAE",
        "+971 50 555 1212",
        "amina.hassan@example.com",
        "SKILLS",
        "POS Billing",
        "Inventory Control",
        "CSAT",
    ]
    y = 710
    for ln in left_lines:
        c.drawString(40, y, ln)
        y -= 16

    # Right column (x=320)
    right_lines = [
        "SUMMARY",
        "Experienced store supervisor managing daily retail operations across Dubai.",
        "EXPERIENCE",
        "Store Supervisor | Carrefour UAE | Mar 2023 - Present",
        "- Supervised 12 cashiers and maintained 99% cash accuracy.",
        "EDUCATION",
        "B.Com, Dubai University, 2020",
    ]
    y = 710
    for ln in right_lines:
        c.drawString(320, y, ln)
        y -= 16
    c.save()
    return buf.getvalue()


def test_rule2_allowlist_spacing_and_syntax():
    sample = (
        "Managed Billing& Store with P&L, R&D, H&M, AT&T, UI/UX, CI/CD, B2B/B2C, and 24/7. "
        "Earned Applications(BCA)and Sales/Marketing skills at https://www.linkedin.com/in/fajfar-developer "
        "or email test.user@example.com on 02/2025."
    )
    fixed = fix_allowlist_spacing(sample)
    assert "Billing & Store" in fixed
    assert "Applications (BCA) and" in fixed
    assert "Sales / Marketing" in fixed
    # Protected allowlist, URLs, emails, and numeric dates remain untouched
    for protected in ("P&L", "R&D", "H&M", "AT&T", "UI/UX", "CI/CD", "B2B/B2C", "24/7", "https://www.linkedin.com/in/fajfar-developer", "test.user@example.com", "02/2025"):
        assert protected in fixed


def test_upload_oom_and_page_cap_guardrails(client):
    # > 10MB -> HTTP 413 Payload Too Large
    oversized = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 64))
    resp_413 = client.post(
        "/api/v1/ats-check/sessions",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert resp_413.status_code == 413

    # > 10 pages -> HTTP 400
    eleven_pages = _make_blank_image_like_pdf(pages=11)
    resp_pages = client.post(
        "/api/v1/ats-check/sessions",
        files={"file": ("long.pdf", eleven_pages, "application/pdf")},
    )
    assert resp_pages.status_code == 400
    assert "10 pages" in resp_pages.json()["detail"]


def test_rule3_canva_image_pdf_ocr_rescue(client):
    blank_pdf = _make_blank_image_like_pdf(pages=1)
    rescued_text = (
        "Sara Al-Qasimi\n"
        "Dubai, UAE | +971 50 321 7788 | sara.q@example.com\n"
        "PROFESSIONAL SUMMARY\n"
        "Retail Supervisor with 3 years of experience in POS operations and inventory control.\n"
        "CORE SKILLS\n"
        "POS, KPI, CSAT, Inventory Control\n"
        "PROFESSIONAL EXPERIENCE\n"
        "Retail Supervisor | Majid Al Futtaim | Jan 2023 - Present\n"
        "- Led 150+ daily customer checkouts with 99% accuracy.\n"
        "EDUCATION\n"
        "Bachelor of Business Administration, Zayed University, 2022\n"
    )
    with patch("services.ats_preflight._run_ocr_rescue", return_value=rescued_text):
        resp = client.post(
            "/api/v1/ats-check/sessions",
            files={"file": ("canva_cv.pdf", blank_pdf, "application/pdf")},
            data={"target_role": "Retail Supervisor", "target_market": "UAE/GCC"},
        )
    assert resp.status_code == 201
    data = resp.json()
    assert data["ocr_rescued"] is True
    assert data["score_breakdown"]["ats_invisible_initial"] is True
    assert data["score_breakdown"]["before_total"] == 0
    assert '0% Parseable ("ATS Invisible")' in data["score_breakdown"]["before_label"]
    assert data["score_breakdown"]["after_total"] > 50
    assert data["locked_facts"]["full_name"] == "Sara Al-Qasimi"
    assert data["highlight_test_passed"] is True


def test_multicolumn_pdf_flattening(client):
    two_col_pdf = _make_two_column_pdf()
    resp = client.post(
        "/api/v1/ats-check/sessions",
        files={"file": ("two_col.pdf", two_col_pdf, "application/pdf")},
        data={"target_role": "Store Supervisor", "target_market": "UAE/GCC"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["locked_facts"]["full_name"] == "Amina Hassan"
    assert "Carrefour UAE" in data["locked_facts"]["company_names"]
    assert data["highlight_test_passed"] is True


def test_fajfar_end_to_end_8_rules_hitl_and_exports(client, db_session):
    fajfar_pdf = _make_fajfar_messy_pdf()

    # Step 1: Upload messy CV -> triggers pre-flight & HITL AWAITING_USER_INPUT
    create_resp = client.post(
        "/api/v1/ats-check/sessions",
        files={"file": ("fajfar_messy.pdf", fajfar_pdf, "application/pdf")},
        data={
            "target_role": "Billing & Store Executive",
            "target_market": "UAE/GCC",
            "page_mode": "1-page",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    session_id = created["session_id"]

    assert created["status"] == "AWAITING_USER_INPUT"
    assert created["locked_facts"]["full_name"] == "Muhammed Fajfar"
    assert created["locked_facts"]["phone"] == "+91 98765 43210"
    assert created["locked_facts"]["email"] == "fajfar.k@example.com"
    assert created["locked_facts"]["location"] == "Kochi, India"
    assert "Lulu Hypermarket" in created["locked_facts"]["company_names"]
    assert "Reliance Retail" in created["locked_facts"]["company_names"]
    assert "University of Calicut" in created["locked_facts"]["school_names"]

    # Verify all expected HITL controls & issues were detected
    q_by_id = {q["id"]: q for q in created["hitl_questions"]}
    assert "resolve_present_overlap" in q_by_id and q_by_id["resolve_present_overlap"]["control_type"] == "date_picker"
    assert "gcc_contact_update" in q_by_id and q_by_id["gcc_contact_update"]["control_type"] == "gcc_contact_update"
    assert "career_track_select" in q_by_id and q_by_id["career_track_select"]["control_type"] == "radio_track"
    assert "linkedin_action" in q_by_id and q_by_id["linkedin_action"]["control_type"] == "linkedin_3_option"
    assert len(q_by_id["linkedin_action"]["options"]) == 3
    assert "approved_skills" in q_by_id and q_by_id["approved_skills"]["control_type"] == "skill_chips"
    assert "impact_metrics" in q_by_id and q_by_id["impact_metrics"]["control_type"] == "number_input"
    assert q_by_id["impact_metrics"]["allow_skip"] is True

    issue_ids = {i["id"] for i in created["audit_issues"]}
    assert "rule2_spacing_syntax" in issue_ids
    assert "chronology_overlapping_present" in issue_ids
    assert "chronology_years_claim_mismatch" in issue_ids
    assert "gcc_contact_non_gcc" in issue_ids
    assert "track_conflict_detected" in issue_ids
    assert "offtrack_link_omitted" in issue_ids
    assert "linkedin_slug_mismatch" in issue_ids
    assert "metrics_missing" in issue_ids

    # Verify Rule 7: locked_facts immutability even if raw_cv is mutated
    assert created["raw_cv"]
    # Verify GET resume endpoint works
    resume_resp = client.get(f"/api/v1/ats-check/sessions/{session_id}")
    assert resume_resp.status_code == 200
    assert resume_resp.json()["session_id"] == session_id

    # Step 2: Submit HITL clarification (keep overseas + relocation tag, update LinkedIn or keep,
    # resolve overlap on role #1, pick retail track, approve 2 skill chips, skip metrics first)
    clarify_resp = client.post(
        f"/api/v1/ats-check/sessions/{session_id}/clarify",
        json={
            "answers": {
                "career_track_select": "retail_operations",
                "linkedin_action": {"choice": "keep", "updated_url": ""},
                "gcc_contact_update": {"mode": "relocation_tag"},
                "resolve_present_overlap": {"end_dates": {"1": "Jan 2025"}},
                "approved_skills": ["POS Billing", "Cash Reconciliation"],
                "impact_metrics": {"skipped": True},
            },
            "page_mode": "1-page",
        },
    )
    assert clarify_resp.status_code == 200
    ready = clarify_resp.json()
    assert ready["status"] == "READY"
    assert ready["highlight_test_passed"] is True

    # Rule 1: GitHub omitted, LinkedIn kept because user chose 'keep', unapproved skills NOT added,
    # Education preserved & reframed
    final_cv = ready["final_cv"]
    assert final_cv.get("portfolio_url") is None
    assert final_cv.get("linkedin_url") == "linkedin.com/in/fajfar-developer"
    assert "Cash Reconciliation" in final_cv["skills"]
    assert "Loss Prevention" not in final_cv["skills"]  # unapproved skill chip must NOT be added
    assert any("University of Calicut" in (e.get("institution") or "") for e in final_cv["education_items"])
    assert any("Bachelor of Computer Applications (BCA)" in (e.get("degree") or "") for e in final_cv["education_items"])
    assert any(e.get("supporting_line") for e in final_cv["education_items"])

    # Rule 6: Relocation header tag present cleanly
    assert ready["locked_facts"]["relocation_tag"] == RELOCATION_TAG_TEXT
    assert RELOCATION_TAG_TEXT in ready["ats_extracted_text"]

    # Rule 2 & Highlight Test checks on extracted PDF text
    extracted = ready["ats_extracted_text"]
    assert "Billing & Store" in extracted
    assert "Billing& Store" not in extracted
    assert "Applications (BCA)" in extracted
    assert "Applications(BCA)" not in extracted
    assert "P&L" in extracted and "UI/UX" in extracted and "B2B/B2C" in extracted and "24/7" in extracted
    assert "Feb 2025 – Present" in extracted
    assert "Jan 2023 – Jan 2025" in extracted
    assert "https://www." not in extracted
    assert "FLEXIR" not in extracted.upper()

    # Rule 8: Genuine 6-dimension score breakdown & deductions
    sb = ready["score_breakdown"]
    assert len(sb["dimensions"]) == 6
    assert sum(d["weight"] for d in sb["dimensions"]) == 100
    assert sb["after_total"] > sb["before_total"]
    assert any(d["fix_action_id"] == "impact_metrics" for d in sb["deductions"])

    # Step 3: Fix-to-Boost re-open for metrics -> genuine boost!
    boost_resp = client.post(
        f"/api/v1/ats-check/sessions/{session_id}/clarify",
        json={
            "focus_action_id": "impact_metrics",
            "answers": {
                "impact_metrics": {
                    "daily_customers": "140",
                    "accuracy_pct": "99",
                    "skus_managed": "1200",
                    "skipped": False,
                }
            },
        },
    )
    assert boost_resp.status_code == 200
    boosted = boost_resp.json()
    assert boosted["score_breakdown"]["after_total"] > sb["after_total"]
    assert boosted["highlight_test_passed"] is True

    # Step 4: Watermark-free PDF export (1-page) & DOCX export (native Heading 1 / Heading 2 / Normal)
    pdf_resp = client.get(f"/api/v1/ats-check/sessions/{session_id}/export.pdf?page_mode=1-page")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    pdf_reader = pypdf.PdfReader(io.BytesIO(pdf_resp.content))
    assert len(pdf_reader.pages) == 1
    assert all(len(p.images) == 0 for p in pdf_reader.pages)

    docx_resp = client.get(f"/api/v1/ats-check/sessions/{session_id}/export.docx?page_mode=1-page")
    assert docx_resp.status_code == 200
    doc = docx.Document(io.BytesIO(docx_resp.content))
    assert doc.tables == []
    style_names = {p.style.name for p in doc.paragraphs if p.text.strip()}
    assert "Heading 1" in style_names
    assert "Heading 2" in style_names
    assert "Normal" in style_names
    docx_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Muhammed Fajfar" in docx_text
    assert "FLEXIR" not in docx_text.upper()

    # Verify DB persistence in cv_sessions
    db_row = db_session.query(CVSession).filter(CVSession.id == uuid.UUID(session_id)).first()
    assert db_row is not None
    assert db_row.status == "READY"


def test_rule7_locked_facts_immutable_against_llm_mutation_and_spellcheck_seeded():
    raw_cv = {
        "first_name": "Muhammed",
        "last_name": "Fajfar",
        "email": "fajfar.k@example.com",
        "phone": "+91 98765 43210",
        "current_location": "Kochi, India",
        "skills": ["POS", "BCA", "KPI", "CSAT"],
        "work_history": [
            {
                "job_title": "Billing& Store Executive",
                "company": "Lulu Hypermarket",
                "duration": "Feb 2025 - Present",
                "highlights": ["Managed POS billing and KPI tracking."],
            }
        ],
        "education_items": [
            {"degree": "Bachelor of Computer Applications(BCA)", "institution": "University of Calicut", "year": "2021"}
        ],
    }
    locked = {
        "full_name": "Muhammed Fajfar",
        "phone": "+91 98765 43210",
        "email": "fajfar.k@example.com",
        "location": "Kochi, India",
        "company_names": ["Lulu Hypermarket"],
        "school_names": ["University of Calicut"],
        "linkedin_url": "https://www.linkedin.com/in/fajfar-developer",
        "portfolio_url": None,
        "visa_status": None,
        "relocation_tag": None,
    }
    # Simulate corrupted LLM fields trying to mutate locked facts
    mutated_cv = dict(raw_cv)
    mutated_cv["first_name"] = "FakeName"
    mutated_cv["last_name"] = "Changed"
    mutated_cv["phone"] = "+971 50 000 0000"
    mutated_cv["email"] = "wrong@example.com"
    mutated_cv["work_history"][0]["company"] = "Invented Corp"
    mutated_cv["education_items"][0]["institution"] = "Fake University"

    assembled, facts = assemble_final_cv(mutated_cv, locked, user_answers={})
    assert assembled["first_name"] == "Muhammed"
    assert assembled["last_name"] == "Fajfar"
    assert assembled["phone"] == "+91 98765 43210"
    assert assembled["email"] == "fajfar.k@example.com"
    assert assembled["work_history"][0]["company"] == "Lulu Hypermarket"
    assert assembled["education_items"][0]["institution"] == "University of Calicut"

    # Seeded spellchecker must accept locked names & domain acronyms (POS, BCA, KPI, CSAT)
    sc = build_seeded_spellchecker(facts, extra_tokens=DOMAIN_ACRONYM_SEED)
    _, errs = audit_and_fix_spelling(
        "Muhammed Fajfar worked at Lulu Hypermarket in Kochi using POS, KPI, CSAT, and BCA.",
        sc,
        auto_fix=False,
    )
    assert errs == []


def test_rule8_keyword_stuffing_cap_penalized():
    locked = {
        "full_name": "Ali Reza",
        "phone": "+971 50 111 2222",
        "email": "ali@example.com",
        "location": "Dubai, UAE",
        "company_names": ["Emirates Mart"],
        "school_names": ["Dubai College"],
    }
    stuffed_cv = {
        "target_job_title": "POS Billing POS Executive",
        "summary": "POS POS POS expert in billing.",
        "skills": ["POS", "Billing"],
        "work_history": [
            {
                "job_title": "Billing Executive",
                "company": "Emirates Mart",
                "duration": "Jan 2023 – Present",
                "highlights": ["Operated POS terminal daily with 99% accuracy."],
            }
        ],
        "education_items": [{"degree": "BBA", "institution": "Dubai College", "year": "2020"}],
    }
    score = compute_six_dimension_score(
        raw_cv=stuffed_cv,
        final_cv=stuffed_cv,
        raw_locked_facts=locked,
        final_locked_facts=locked,
        target_role="POS Billing Executive",
    )
    assert any("POS" in flag for flag in score["keyword_stuffing_flags"])


def test_highlight_test_fails_if_locked_fact_missing():
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawString(40, 750, "Wrong Name")
    c.drawString(40, 730, "PROFESSIONAL SUMMARY")
    c.drawString(40, 710, "CORE SKILLS")
    c.save()
    res = run_highlight_test(
        buf.getvalue(),
        locked_facts={
            "full_name": "Muhammed Fajfar",
            "phone": "+91 98765 43210",
            "email": "fajfar.k@example.com",
            "location": "Kochi, India",
            "company_names": ["Lulu Hypermarket"],
            "school_names": ["University of Calicut"],
        },
    )
    assert res["highlight_test_passed"] is False
    assert res["details"]["locked_facts_match_ok"] is False
