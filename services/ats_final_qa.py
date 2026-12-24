"""
services/ats_final_qa.py
------------------------
Final CV Assembly, Locked-Facts Injection, Watermark-Free PDF/DOCX Rendering,
and Automated Highlight Test (FINAL_QA) via pypdf round-trip verification.
"""

from __future__ import annotations

import copy
import io
import logging
import re
from typing import Any, Optional

import pypdf

from services.ats_preflight import (
    _TECH_LINK_RE,
    _TRACK_LABELS,
    RELOCATION_TAG_TEXT,
    audit_and_fix_spelling,
    build_reframed_education_line,
    build_seeded_spellchecker,
    detect_career_tracks,
    find_spacing_violations,
    format_phone_clean,
    infer_target_track,
    inject_locked_facts,
    normalize_cv_dates,
    normalize_display_url,
    fix_allowlist_spacing,
)
from services.docx_service import generate_cv_docx
from services.pdf_service import generate_cv_pdf

logger = logging.getLogger(__name__)

_TRACK_DEFAULT_HEADLINES: dict[str, str] = {
    "retail_operations": "Retail, Billing & Store Operations Specialist",
    "tech_software": "Software Engineer & Application Developer",
    "finance_accounting": "Accounts & Financial Operations Specialist",
    "hospitality": "Hospitality & Culinary Operations Specialist",
    "sales_marketing": "Sales & Customer Growth Specialist",
}


def apply_hitl_to_locked_facts(
    base_locked_facts: dict[str, Any],
    user_answers: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Rule 7: locked_facts may ONLY be updated by explicit user HITL submissions.
    """
    facts = copy.deepcopy(base_locked_facts or {})
    answers = user_answers or {}

    # Rule 6: GCC contact update OR relocation tag
    gcc_ans = answers.get("gcc_contact_update")
    if isinstance(gcc_ans, dict):
        mode = str(gcc_ans.get("mode") or "").strip().lower()
        if mode == "update_gcc":
            new_phone = format_phone_clean(gcc_ans.get("phone") or facts.get("phone") or "")
            new_loc = fix_allowlist_spacing(str(gcc_ans.get("location") or facts.get("location") or "").strip())
            new_visa = str(gcc_ans.get("visa_status") or facts.get("visa_status") or "").strip()
            if new_phone:
                facts["phone"] = new_phone
            if new_loc:
                facts["location"] = new_loc
            if new_visa:
                facts["visa_status"] = new_visa
            facts["relocation_tag"] = None
        elif mode == "relocation_tag":
            facts["relocation_tag"] = RELOCATION_TAG_TEXT

    # Rule 1: LinkedIn 3-option handling (keep / update / hide — never silently stripped)
    li_ans = answers.get("linkedin_action")
    if isinstance(li_ans, dict):
        choice = str(li_ans.get("choice") or "keep").strip().lower()
        if choice == "hide":
            facts["linkedin_url"] = None
        elif choice == "update":
            updated = str(li_ans.get("updated_url") or "").strip()
            if updated:
                facts["linkedin_url"] = updated

    return facts


def assemble_final_cv(
    raw_cv: dict[str, Any],
    locked_facts: dict[str, Any],
    user_answers: Optional[dict[str, Any]] = None,
    target_role: Optional[str] = None,
    target_market: str = "UAE/GCC",
    job_description: Optional[str] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Assembles the production-locked final CV dictionary applying Rules 1, 2, 5, 6, 7.
    """
    answers = user_answers or {}
    effective_facts = apply_hitl_to_locked_facts(locked_facts, answers)
    cv = copy.deepcopy(raw_cv or {})

    # Determine career track from explicit HITL radio_track or target_role
    detected_tracks = detect_career_tracks(cv)
    chosen_track = str(answers.get("career_track_select") or "").strip()
    if not chosen_track:
        chosen_track = infer_target_track(target_role, detected_tracks)
    is_tech_track = chosen_track == "tech_software"

    # Headline alignment (3x ATS keyword placement)
    raw_headline = str(target_role or cv.get("target_job_title") or "").strip()
    if not raw_headline or (chosen_track != "tech_software" and any(k in raw_headline.lower() for k in ("developer", "programmer")) and "career_track_select" in answers):
        raw_headline = _TRACK_DEFAULT_HEADLINES.get(chosen_track, "Operations Specialist")
    headline = fix_allowlist_spacing(raw_headline)
    cv["target_job_title"] = headline

    # Rule 1: Role-aware link filtering
    portfolio = str(effective_facts.get("portfolio_url") or "").strip()
    if portfolio and not is_tech_track and _TECH_LINK_RE.search(portfolio):
        cv["portfolio_url"] = None
    elif portfolio:
        cv["portfolio_url"] = normalize_display_url(portfolio)

    # LinkedIn URL (only hidden if user explicitly picked 'hide' in 3-option HITL)
    raw_li = effective_facts.get("linkedin_url")
    cv["linkedin_url"] = normalize_display_url(raw_li) if raw_li else None

    # Rule 1 + Rule 2: Skills (keep existing cleaned skills + ONLY user-approved skill chips)
    base_skills = [fix_allowlist_spacing(str(s).strip()) for s in (cv.get("skills") or []) if str(s).strip()]
    # On non-tech track, de-prioritize off-track dev skills if conflicting track was resolved
    if not is_tech_track and answers.get("career_track_select"):
        offtrack_tech = {"python", "html", "css", "html/css", "html / css", "javascript", "react", "django", "fastapi"}
        base_skills = [s for s in base_skills if s.lower() not in offtrack_tech]

    approved_chips = answers.get("approved_skills")
    if isinstance(approved_chips, list):
        for chip in approved_chips:
            c_clean = fix_allowlist_spacing(str(chip or "").strip())
            if c_clean and c_clean.lower() not in {s.lower() for s in base_skills}:
                base_skills.append(c_clean)

    # Deduplicate skills cleanly (case-insensitive)
    dedup_skills: list[str] = []
    seen_sk: set[str] = set()
    for sk in base_skills:
        if sk and sk.lower() not in seen_sk:
            seen_sk.add(sk.lower())
            dedup_skills.append(sk)
    cv["skills"] = dedup_skills

    # Rule 1 + Rule 2 + Chronology: Work history
    work_items = copy.deepcopy(cv.get("work_history") or cv.get("experience_json") or [])
    overlap_ans = answers.get("resolve_present_overlap")
    end_date_overrides = overlap_ans.get("end_dates", {}) if isinstance(overlap_ans, dict) else {}

    cleaned_work: list[dict[str, Any]] = []
    for idx, w in enumerate(work_items):
        if not isinstance(w, dict):
            continue
        w_copy = dict(w)
        w_copy["job_title"] = fix_allowlist_spacing(str(w_copy.get("job_title") or w_copy.get("title") or "").strip())

        # Apply explicit HITL end_date override for overlapping Present roles
        override_end = str(end_date_overrides.get(str(idx)) or "").strip()
        if override_end and override_end.lower() not in ("present", "current"):
            w_copy["end_date"] = override_end
            w_copy["is_current"] = False
            s_tok = str(w_copy.get("start_date") or "").strip()
            if not s_tok and w_copy.get("duration") and "–" in str(w_copy.get("duration")):
                s_tok = str(w_copy["duration"]).split("–", 1)[0].strip()
            w_copy["duration"] = normalize_cv_dates(s_tok, override_end)
        else:
            dur = str(w_copy.get("duration") or "").strip()
            if not dur:
                dur = normalize_cv_dates(
                    str(w_copy.get("start_date") or ""),
                    "Present" if w_copy.get("is_current") else str(w_copy.get("end_date") or ""),
                )
            else:
                dur = normalize_cv_dates(dur)
            w_copy["duration"] = dur

        raw_bullets = [fix_allowlist_spacing(str(b).strip()) for b in (w_copy.get("highlights") or []) if str(b).strip()]
        w_copy["highlights"] = raw_bullets
        cleaned_work.append(w_copy)

    # Rule 5: Non-Blocking Metrics injection or truthful operational scope fallback on primary role
    metrics_ans = answers.get("impact_metrics")
    if cleaned_work and isinstance(metrics_ans, dict):
        if metrics_ans.get("skipped"):
            cv["_metrics_skipped"] = True
            scope_bullet = (
                "Executed end-to-end daily operational workflows, accuracy verification, and customer service coordination."
            )
            if not any("operational workflows" in b.lower() for b in cleaned_work[0]["highlights"]):
                cleaned_work[0]["highlights"].append(scope_bullet)
        else:
            daily_cust = str(metrics_ans.get("daily_customers") or "").strip()
            acc_pct = str(metrics_ans.get("accuracy_pct") or "").strip()
            skus = str(metrics_ans.get("skus_managed") or "").strip()
            metric_bullets: list[str] = []
            if daily_cust:
                metric_bullets.append(
                    fix_allowlist_spacing(f"Served {daily_cust}+ daily customer transactions at the checkout counter.")
                )
            if acc_pct:
                metric_bullets.append(
                    fix_allowlist_spacing(f"Maintained {acc_pct.rstrip('%')}% POS billing and daily cash reconciliation accuracy.")
                )
            if skus:
                metric_bullets.append(
                    fix_allowlist_spacing(f"Managed inventory replenishment and stock audits across {skus}+ store SKUs.")
                )
            for mb in reversed(metric_bullets):
                if mb not in cleaned_work[0]["highlights"]:
                    cleaned_work[0]["highlights"].insert(0, mb)

    cv["work_history"] = cleaned_work

    # Rule 1 + Rule 2: Education preservation & reframing
    edu_items = copy.deepcopy(cv.get("education_items") or cv.get("education_json") or [])
    cleaned_edu: list[dict[str, Any]] = []
    for e in edu_items:
        if not isinstance(e, dict):
            continue
        e_copy = dict(e)
        e_copy["degree"] = fix_allowlist_spacing(str(e_copy.get("degree") or "").strip())
        e_copy["supporting_line"] = fix_allowlist_spacing(build_reframed_education_line(e_copy, chosen_track))
        cleaned_edu.append(e_copy)
    cv["education_items"] = cleaned_edu

    # Rule 2: Summary spacing + clean framing aligned to chosen track
    summary = fix_allowlist_spacing(str(cv.get("summary") or "").strip())
    if not summary:
        track_label = _TRACK_LABELS.get(chosen_track, "Operations")
        summary = (
            f"Results-focused {headline} with hands-on experience in {track_label.lower()}, "
            "accurate daily reporting, and customer-first execution."
        )
    if effective_facts.get("relocation_tag") and "relocation" not in summary.lower():
        summary = f"{summary} {effective_facts['relocation_tag']}."
    cv["summary"] = fix_allowlist_spacing(summary)

    # Rule 7: Seeded Spellcheck Gate on generated prose (summary, skills, bullets)
    extra_seed = [headline, *dedup_skills, *(effective_facts.get("company_names") or []), *(effective_facts.get("school_names") or [])]
    sc = build_seeded_spellchecker(effective_facts, extra_tokens=extra_seed)
    cv["summary"], _ = audit_and_fix_spelling(cv["summary"], sc, auto_fix=True)
    for w in cv["work_history"]:
        fixed_bullets = []
        for b in w.get("highlights") or []:
            b_fixed, _ = audit_and_fix_spelling(b, sc, auto_fix=True)
            fixed_bullets.append(fix_allowlist_spacing(b_fixed))
        w["highlights"] = fixed_bullets

    # Rule 7: Re-inject immutable locked_facts in Python so LLM/helpers can NEVER alter them
    cv = inject_locked_facts(cv, effective_facts)
    cv["_pre_normalized"] = True
    cv["_show_headline"] = True
    cv["_clean_display_urls"] = True
    return cv, effective_facts


def run_highlight_test(
    pdf_bytes: bytes,
    locked_facts: dict[str, Any],
    cv_dict: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    FINAL_QA Automated Highlight Test:
    Round-trip parses generated PDF with pypdf and verifies:
      1. Native selectable text layer (>95% readable ratio)
      2. Single-column canonical section reading order
      3. Zero allowlist-violating &/(// spacing errors
      4. Zero spellcheck errors against locked_facts + domain-seeded dictionary
      5. 100% character-by-character match against locked_facts
         (full_name, phone, email, location, company_names, school_names).
    """
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    pages_text = [(page.extract_text() or "") for page in reader.pages]
    extracted_text = "\n".join(pages_text).strip()

    # 1. Native selectable text layer check (> 95% printable/readable characters, non-empty)
    non_space = re.sub(r"\s+", "", extracted_text)
    readable_chars = re.findall(r"[A-Za-z0-9\u0600-\u06FF.,;:'\"()&/@+\-–—•|!?%$€£]", non_space)
    readable_ratio = (len(readable_chars) / len(non_space)) if non_space else 0.0
    selectable_ok = bool(non_space) and readable_ratio >= 0.95 and all(len(page.images) == 0 for page in reader.pages)

    # 2. Single-column canonical reading order check
    text_upper = extracted_text.upper()
    canonical_markers = [
        "PROFESSIONAL SUMMARY",
        "CORE SKILLS",
        "PROFESSIONAL EXPERIENCE",
        "EDUCATION",
    ]
    positions = [text_upper.find(m) for m in canonical_markers if text_upper.find(m) != -1]
    single_column_order_ok = len(positions) >= 2 and positions == sorted(positions)

    # 3. Zero allowlist-violating &/(// spacing errors
    spacing_errors = find_spacing_violations(extracted_text)
    spacing_ok = len(spacing_errors) == 0

    # 4. Zero spellcheck errors (seeded with locked_facts + skills + domain acronyms)
    extra_tokens: list[str] = []
    if isinstance(cv_dict, dict):
        extra_tokens.extend(str(s) for s in (cv_dict.get("skills") or []))
        extra_tokens.append(str(cv_dict.get("target_job_title") or ""))
        for w in cv_dict.get("work_history") or []:
            if isinstance(w, dict):
                extra_tokens.append(str(w.get("job_title") or ""))
                extra_tokens.append(str(w.get("city") or ""))
        for e in cv_dict.get("education_items") or []:
            if isinstance(e, dict):
                extra_tokens.append(str(e.get("degree") or ""))
    sc = build_seeded_spellchecker(locked_facts, extra_tokens=extra_tokens)
    _, spell_errors = audit_and_fix_spelling(extracted_text, sc, auto_fix=False)
    spell_ok = len(spell_errors) == 0

    # 5. 100% character-by-character match against locked_facts
    # Normalize internal PDF line-wrap whitespace only when checking multi-word entities across line breaks
    compact_extracted = re.sub(r"\s+", " ", extracted_text)
    missing_locked: list[str] = []
    for key in ("full_name", "phone", "email", "location"):
        val = str(locked_facts.get(key) or "").strip()
        if val and val not in extracted_text and val not in compact_extracted:
            missing_locked.append(f"{key}: {val!r}")
    for list_key in ("company_names", "school_names"):
        for val in locked_facts.get(list_key) or []:
            v = str(val or "").strip()
            if v and v not in extracted_text and v not in compact_extracted:
                missing_locked.append(f"{list_key}: {v!r}")
    locked_match_ok = len(missing_locked) == 0

    passed = bool(selectable_ok and single_column_order_ok and spacing_ok and spell_ok and locked_match_ok)
    return {
        "highlight_test_passed": passed,
        "ats_extracted_text": extracted_text,
        "details": {
            "page_count": len(reader.pages),
            "selectable_text_layer_ok": selectable_ok,
            "readable_ratio": round(readable_ratio, 4),
            "single_column_order_ok": single_column_order_ok,
            "spacing_ok": spacing_ok,
            "spacing_errors": spacing_errors,
            "spellcheck_ok": spell_ok,
            "spellcheck_errors": spell_errors,
            "locked_facts_match_ok": locked_match_ok,
            "missing_locked_facts": missing_locked,
        },
    }


def render_and_verify_cv(
    final_cv: dict[str, Any],
    effective_facts: dict[str, Any],
    page_mode: str = "1-page",
) -> dict[str, Any]:
    """Renders watermark-free PDF & DOCX and executes the FINAL_QA Highlight Test."""
    candidate_name = str(effective_facts.get("full_name") or "Candidate")
    target_role = str(final_cv.get("target_job_title") or "")
    pdf_bytes = generate_cv_pdf(
        cv_markdown="",
        candidate_name=candidate_name,
        target_role=target_role,
        cv_data=final_cv,
        page_mode=page_mode,
    )
    docx_bytes = generate_cv_docx(
        content_text="",
        candidate_name=candidate_name,
        target_role=target_role,
        cv_data=final_cv,
        page_mode=page_mode,
    )
    qa = run_highlight_test(pdf_bytes, effective_facts, cv_dict=final_cv)
    return {
        "pdf_bytes": pdf_bytes,
        "docx_bytes": docx_bytes,
        "highlight_test_passed": qa["highlight_test_passed"],
        "highlight_test_details": qa["details"],
        "ats_extracted_text": qa["ats_extracted_text"],
    }
