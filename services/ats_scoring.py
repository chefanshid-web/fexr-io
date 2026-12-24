"""
services/ats_scoring.py
-----------------------
Rule 8: Exact 6-Dimension Genuine ATS Scoring & Fix-to-Boost Deduction Cards.

Dimensions & Weights (100%):
  1. Hard Skill / Keyword Match (35%) — placement multipliers (Headline 3x > Summary 2x > Skills 1.5x > Bullets 1x) + stuffing cap (>4)
  2. Parseability & Formatting (20%) — 0 if ATS-invisible pre-OCR, spacing/syntax, clean URLs, single-column
  3. Job Title Alignment (15%) — target role alignment & track conflict penalty
  4. Chronology & Date Logic (10%) — normalized dates, reverse order, no overlapping Present, no gaps >6m / mismatch >3m
  5. Quantified Impact (10%) — ratio of bullets with measurable metrics
  6. Completeness (10%) — contact, GCC check, summary, skills, experience, education
"""

from __future__ import annotations

import re
from typing import Any, Optional

from services.ats_preflight import (
    _METRIC_RE,
    _TRACK_LABELS,
    audit_career_track_and_links,
    audit_chronology,
    audit_gcc_contact,
    find_spacing_violations,
)

_STOPWORDS: set[str] = {
    "and", "the", "for", "with", "are", "you", "your", "our", "will", "from", "this", "that",
    "have", "has", "role", "team", "work", "working", "looking", "seeking", "strong", "proven",
    "skills", "experience", "candidate", "requirements", "responsibilities", "years", "including",
    "ability", "must", "preferred", "minimum", "plus", "apply", "please", "position", "company",
    "dubai", "uae", "gcc", "saudi", "qatar", "india", "kochi", "abu", "dhabi",
}

_DEFAULT_TRACK_KEYWORDS: dict[str, list[str]] = {
    "retail_operations": [
        "POS", "Billing", "Inventory", "Cash", "Customer Service", "Retail",
        "Stock", "Merchandising", "Reconciliation", "Checkout",
    ],
    "tech_software": [
        "Python", "SQL", "API", "FastAPI", "Git", "Docker", "Testing", "Backend",
    ],
    "finance_accounting": [
        "VAT", "Reconciliation", "Accounting", "IFRS", "Audit", "Payroll", "Excel", "Reporting",
    ],
    "hospitality": [
        "HACCP", "Food Safety", "Guest", "Inventory", "FIFO", "Operations", "Hygiene",
    ],
    "sales_marketing": [
        "Sales", "CRM", "B2B", "Pipeline", "Clients", "Negotiation", "KPI", "Growth",
    ],
}


def _extract_target_keywords(
    target_role: str,
    job_description: str,
    chosen_track: str,
    skills: list[str],
) -> list[str]:
    kws: list[str] = []
    seen: set[str] = set()

    def _add(tok: str) -> None:
        t = tok.strip()
        if not t or len(t) < 2 or t.lower() in _STOPWORDS:
            return
        if t.lower() not in seen:
            seen.add(t.lower())
            kws.append(t)

    for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9+.#/-]{1,}", target_role or ""):
        _add(tok)

    if job_description and job_description.strip():
        for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9+.#/-]{2,}", job_description):
            _add(tok)
            if len(kws) >= 14:
                break
    else:
        for tok in _DEFAULT_TRACK_KEYWORDS.get(chosen_track, _DEFAULT_TRACK_KEYWORDS["retail_operations"]):
            _add(tok)
        for sk in skills[:4]:
            _add(sk)

    return kws[:12] or ["Operations", "Execution", "Reporting", "Customer Service"]


def _count_occurrences(kw: str, text: str) -> int:
    if not kw or not text:
        return 0
    return len(re.findall(rf"(?<![A-Za-z0-9]){re.escape(kw.lower())}(?![A-Za-z0-9])", text.lower()))


def _score_single_cv_snapshot(
    cv_dict: dict[str, Any],
    locked_facts: dict[str, Any],
    target_role: str,
    target_market: str,
    job_description: str,
    raw_text_for_parseability: str = "",
    ats_invisible_flag: bool = False,
    is_final_snapshot: bool = False,
    highlight_test_passed: Optional[bool] = None,
) -> dict[str, Any]:
    """Computes genuine 6-dimension scores for one CV snapshot (either Before or After)."""
    headline = str(cv_dict.get("target_job_title") or cv_dict.get("headline_role") or target_role or "").strip()
    summary = str(cv_dict.get("summary") or "").strip()
    skills = [str(s).strip() for s in (cv_dict.get("skills") or []) if str(s).strip()]
    work_items = [w for w in (cv_dict.get("work_history") or []) if isinstance(w, dict)]
    edu_items = [e for e in (cv_dict.get("education_items") or []) if isinstance(e, dict)]

    bullets_text = " ".join(
        str(b) for w in work_items for b in (w.get("highlights") or [])
    )
    skills_text = " ".join(skills)
    full_text = " ".join([headline, summary, skills_text, bullets_text])

    track_audit = audit_career_track_and_links(
        cv_dict,
        locked_facts,
        target_role=target_role or headline,
        raw_text=raw_text_for_parseability or full_text,
    )
    chosen_track = track_audit["chosen_track"]

    # 1. Hard Skill / Keyword Match (35%) with placement multipliers & stuffing cap (>4)
    target_kws = _extract_target_keywords(target_role or headline, job_description, chosen_track, skills)
    weighted_hits = 0.0
    max_possible = max(1.0, len(target_kws) * 3.0)
    stuffing_flags: list[str] = []
    stuffing_penalty = 0.0
    matched_kws: list[str] = []
    missing_kws: list[str] = []

    for kw in target_kws:
        total_occ = _count_occurrences(kw, full_text)
        if total_occ > 4:
            stuffing_flags.append(f"'{kw}' appears {total_occ} times (>4 stuffing cap)")
            stuffing_penalty += 2.0

        h_hit = _count_occurrences(kw, headline) > 0
        s_hit = _count_occurrences(kw, summary) > 0
        sk_hit = _count_occurrences(kw, skills_text) > 0
        b_hit = _count_occurrences(kw, bullets_text) > 0

        best_mult = 0.0
        if h_hit:
            best_mult = 3.0
        elif s_hit:
            best_mult = 2.0
        elif sk_hit:
            best_mult = 1.5
        elif b_hit:
            best_mult = 1.0

        # Cap effective credit per keyword to 3.0 even if repeated across every section
        if best_mult > 0:
            matched_kws.append(kw)
            weighted_hits += min(3.0, best_mult)
        else:
            missing_kws.append(kw)

    # Also reward breadth of genuine track-aligned skills
    skill_breadth_bonus = min(1.0, len(skills) / 8.0)
    kw_ratio = min(1.0, (weighted_hits / max_possible) * 0.85 + skill_breadth_bonus * 0.25)
    dim_keywords = round(max(0.0, min(35.0, kw_ratio * 35.0 - stuffing_penalty)), 1)

    # 2. Parseability & Formatting (20%)
    if ats_invisible_flag and not is_final_snapshot:
        dim_parseability = 0.0
        parse_note = '0% Parseable ("ATS Invisible") — image/Canva PDF lacked selectable text'
        spacing_count = 0
    else:
        spacing_check_src = raw_text_for_parseability or " ".join([headline, summary, skills_text, bullets_text])
        spacing_violations = find_spacing_violations(spacing_check_src)
        spacing_count = len(spacing_violations)
        dim_parseability = 20.0
        notes: list[str] = []
        if spacing_count > 0:
            penalty = min(8.0, spacing_count * 2.0)
            dim_parseability -= penalty
            notes.append(f"{spacing_count} spacing/syntax error(s) around &/(//")
        raw_li = str(cv_dict.get("linkedin_url") or locked_facts.get("linkedin_url") or "")
        if "https://www." in raw_li.lower() or "http://www." in raw_li.lower():
            dim_parseability -= 1.5
            notes.append("untrimmed https://www. display URL")
        if is_final_snapshot and highlight_test_passed is False:
            dim_parseability = min(dim_parseability, 12.0)
            notes.append("FINAL_QA highlight check flagged issues")
        dim_parseability = round(max(0.0, dim_parseability), 1)
        parse_note = "; ".join(notes) if notes else "Clean single-column ATS text layer"

    # 3. Job Title Alignment (15%)
    dim_title = 15.0
    title_notes: list[str] = []
    if not headline:
        dim_title -= 7.0
        title_notes.append("Missing target headline role")
    elif target_role:
        role_tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]{2,}", target_role) if t.lower() not in _STOPWORDS]
        hl_low = headline.lower()
        overlap = sum(1 for t in role_tokens if t in hl_low)
        if role_tokens and overlap == 0:
            dim_title -= 5.0
            title_notes.append(f"Headline '{headline}' misaligned with target '{target_role}'")
    if track_audit["conflicting_tracks"] and not is_final_snapshot:
        dim_title -= 5.0
        title_notes.append("Conflicting career tracks reduce title clarity")
    if track_audit["linkedin_mismatch"]:
        dim_title -= 2.0
        title_notes.append("LinkedIn slug signals conflicting track")
    dim_title = round(max(0.0, dim_title), 1)

    # 4. Chronology & Date Logic (10%)
    chronology = audit_chronology(work_items, summary_text=summary)
    dim_chronology = 10.0
    chrono_notes: list[str] = []
    if len(chronology["present_roles"]) > 1:
        dim_chronology -= 4.0
        chrono_notes.append(f"{len(chronology['present_roles'])} overlapping Present roles")
    if chronology["claim_mismatch_months"] > 3:
        dim_chronology -= 2.0
        chrono_notes.append("Summary years claim mismatches timeline (>3 months)")
    gap_issues = [i for i in chronology["issues"] if i["id"].startswith("chronology_gap_")]
    if gap_issues:
        dim_chronology -= min(2.0, len(gap_issues) * 1.5)
        chrono_notes.append(gap_issues[0]["title"])
    bad_dates = [i for i in chronology["issues"] if "future" in i["id"] or "inverted" in i["id"]]
    if bad_dates:
        dim_chronology -= 3.0
        chrono_notes.append(bad_dates[0]["title"])
    if not work_items:
        dim_chronology = 2.0
        chrono_notes.append("No structured work timeline detected")
    dim_chronology = round(max(0.0, dim_chronology), 1)

    # 5. Quantified Impact (10%)
    all_bullets = [str(b) for w in work_items for b in (w.get("highlights") or []) if str(b).strip()]
    quantified = sum(1 for b in all_bullets if _METRIC_RE.search(b))
    if not all_bullets:
        dim_impact = 0.0
        impact_note = "No achievement bullets detected"
    elif quantified == 0:
        # Operational scope fallback gets modest baseline credit (3.0) over raw (2.0),
        # while genuine verified metrics score 5.5 - 10.0.
        has_scope_fallback = bool(cv_dict.get("_metrics_skipped"))
        dim_impact = 3.0 if has_scope_fallback else 2.0
        impact_note = (
            "Truthful operational scope fallback applied (no metrics invented)"
            if has_scope_fallback
            else "0 bullets include quantified metrics (%, count, or currency)"
        )
    else:
        ratio = min(1.0, quantified / max(1, min(6, len(all_bullets))))
        dim_impact = round(4.0 + ratio * 6.0, 1)
        impact_note = f"{quantified}/{len(all_bullets)} bullets contain verified metrics"

    # 6. Completeness (10%)
    dim_completeness = 10.0
    comp_notes: list[str] = []
    if not locked_facts.get("full_name"):
        dim_completeness -= 1.5
        comp_notes.append("Missing full name")
    if not locked_facts.get("email"):
        dim_completeness -= 1.5
        comp_notes.append("Missing email")
    if not locked_facts.get("phone"):
        dim_completeness -= 1.0
        comp_notes.append("Missing phone")
    if not edu_items:
        dim_completeness -= 2.0
        comp_notes.append("Missing education section")
    if not summary:
        dim_completeness -= 1.5
        comp_notes.append("Missing professional summary")

    gcc_check = audit_gcc_contact(locked_facts, target_market=target_market)
    has_relocation_tag = bool(locked_facts.get("relocation_tag"))
    if gcc_check.get("needs_gcc_clarification") and not has_relocation_tag:
        dim_completeness -= 2.5
        comp_notes.append("Non-GCC contact/location without relocation tag")
    dim_completeness = round(max(0.0, dim_completeness), 1)

    total = int(round(
        dim_keywords + dim_parseability + dim_title + dim_chronology + dim_impact + dim_completeness
    ))
    total = max(0, min(100, total))

    return {
        "total": total,
        "dimensions": {
            "keywords": {"score": dim_keywords, "max": 35.0, "label": "Hard Skill / Keyword Match", "weight": 35, "notes": f"Matched {len(matched_kws)}/{len(target_kws)} target keywords"},
            "parseability": {"score": dim_parseability, "max": 20.0, "label": "Parseability & Formatting", "weight": 20, "notes": parse_note},
            "title_alignment": {"score": dim_title, "max": 15.0, "label": "Job Title Alignment", "weight": 15, "notes": "; ".join(title_notes) or f"Aligned to {_TRACK_LABELS.get(chosen_track, chosen_track)}"},
            "chronology": {"score": dim_chronology, "max": 10.0, "label": "Chronology & Date Logic", "weight": 10, "notes": "; ".join(chrono_notes) or "Reverse-chronological timeline verified"},
            "impact": {"score": dim_impact, "max": 10.0, "label": "Quantified Impact", "weight": 10, "notes": impact_note},
            "completeness": {"score": dim_completeness, "max": 10.0, "label": "Completeness", "weight": 10, "notes": "; ".join(comp_notes) or "All required ATS fields present"},
        },
        "stuffing_flags": stuffing_flags,
        "matched_keywords": matched_kws,
        "missing_keywords": missing_kws,
        "spacing_count": spacing_count,
        "track_audit": track_audit,
        "chronology": chronology,
        "gcc_check": gcc_check,
    }


def compute_six_dimension_score(
    raw_cv: dict[str, Any],
    final_cv: Optional[dict[str, Any]],
    raw_locked_facts: dict[str, Any],
    final_locked_facts: Optional[dict[str, Any]],
    target_role: str = "",
    target_market: str = "UAE/GCC",
    job_description: str = "",
    raw_text: str = "",
    ats_invisible_initial: bool = False,
    highlight_test_passed: Optional[bool] = None,
    user_answers: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Computes genuine Before -> After 6-dimension scores and clickable Fix-to-Boost deduction cards.
    Never fabricates or inflates scores.
    """
    before = _score_single_cv_snapshot(
        raw_cv,
        raw_locked_facts,
        target_role=target_role,
        target_market=target_market,
        job_description=job_description,
        raw_text_for_parseability=raw_text,
        ats_invisible_flag=ats_invisible_initial,
        is_final_snapshot=False,
    )

    if final_cv:
        after = _score_single_cv_snapshot(
            final_cv,
            final_locked_facts or raw_locked_facts,
            target_role=target_role,
            target_market=target_market,
            job_description=job_description,
            raw_text_for_parseability="",
            ats_invisible_flag=False,
            is_final_snapshot=True,
            highlight_test_passed=highlight_test_passed,
        )
    else:
        after = before

    dimensions_list: list[dict[str, Any]] = []
    for key in ("keywords", "parseability", "title_alignment", "chronology", "impact", "completeness"):
        b_dim = before["dimensions"][key]
        a_dim = after["dimensions"][key]
        dimensions_list.append({
            "key": key,
            "label": a_dim["label"],
            "weight": a_dim["weight"],
            "before_score": b_dim["score"],
            "after_score": a_dim["score"],
            "max_score": a_dim["max"],
            "notes": a_dim["notes"],
        })

    # Build actionable Fix-to-Boost deduction cards from the active (after) snapshot
    answers = user_answers or {}
    deductions: list[dict[str, Any]] = []
    a_dims = after["dimensions"]

    if a_dims["keywords"]["score"] < 35.0:
        lost = round(35.0 - a_dims["keywords"]["score"], 1)
        if lost >= 1.0:
            missing_preview = ", ".join(after["missing_keywords"][:4])
            deductions.append({
                "id": "ded_keywords",
                "dimension": "Hard Skill / Keyword Match",
                "points_lost": lost,
                "reason": (
                    f"Missing or low-placement JD/track skills ({missing_preview})."
                    if missing_preview
                    else "Add confirmed track skills to boost keyword placement score."
                ),
                "fix_action_id": "approved_skills",
                "boost_preview": f"+{min(lost, 8.0):.0f} pts",
                "resolved": bool(answers.get("approved_skills")),
            })

    if a_dims["title_alignment"]["score"] < 15.0:
        lost = round(15.0 - a_dims["title_alignment"]["score"], 1)
        if lost >= 1.0:
            fix_id = "linkedin_action" if after["track_audit"].get("linkedin_mismatch") else "career_track_select"
            deductions.append({
                "id": "ded_title",
                "dimension": "Job Title Alignment",
                "points_lost": lost,
                "reason": a_dims["title_alignment"]["notes"],
                "fix_action_id": fix_id,
                "boost_preview": f"+{lost:.0f} pts",
                "resolved": False,
            })

    if a_dims["chronology"]["score"] < 10.0:
        lost = round(10.0 - a_dims["chronology"]["score"], 1)
        if lost >= 1.0:
            deductions.append({
                "id": "ded_chronology",
                "dimension": "Chronology & Date Logic",
                "points_lost": lost,
                "reason": a_dims["chronology"]["notes"],
                "fix_action_id": "resolve_present_overlap",
                "boost_preview": f"+{lost:.0f} pts",
                "resolved": False,
            })

    if a_dims["impact"]["score"] < 10.0:
        lost = round(10.0 - a_dims["impact"]["score"], 1)
        if lost >= 1.0:
            deductions.append({
                "id": "ded_impact",
                "dimension": "Quantified Impact",
                "points_lost": lost,
                "reason": a_dims["impact"]["notes"],
                "fix_action_id": "impact_metrics",
                "boost_preview": f"+{min(lost, 6.0):.0f} pts",
                "resolved": bool(answers.get("impact_metrics") and not answers["impact_metrics"].get("skipped")),
            })

    if a_dims["completeness"]["score"] < 10.0:
        lost = round(10.0 - a_dims["completeness"]["score"], 1)
        if lost >= 1.0:
            deductions.append({
                "id": "ded_completeness",
                "dimension": "Completeness",
                "points_lost": lost,
                "reason": a_dims["completeness"]["notes"],
                "fix_action_id": "gcc_contact_update" if after["gcc_check"].get("needs_gcc_clarification") else None,
                "boost_preview": f"+{lost:.0f} pts",
                "resolved": False,
            })

    if a_dims["parseability"]["score"] < 20.0:
        lost = round(20.0 - a_dims["parseability"]["score"], 1)
        if lost >= 1.0:
            deductions.append({
                "id": "ded_parseability",
                "dimension": "Parseability & Formatting",
                "points_lost": lost,
                "reason": a_dims["parseability"]["notes"],
                "fix_action_id": None,
                "boost_preview": None,
                "resolved": False,
            })

    before_label = '0% Parseable ("ATS Invisible")' if ats_invisible_initial else f"{before['total']}% ATS Score"
    after_label = f"{after['total']}% ATS Score"

    return {
        "before_total": 0 if ats_invisible_initial else before["total"],
        "after_total": after["total"],
        "before_label": before_label,
        "after_label": after_label,
        "ats_invisible_initial": ats_invisible_initial,
        "keyword_stuffing_flags": after["stuffing_flags"],
        "dimensions": dimensions_list,
        "deductions": deductions,
    }
