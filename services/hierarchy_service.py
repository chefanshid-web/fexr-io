"""
services/hierarchy_service.py
------------------------------
Decision-Maker & Line Manager Hierarchy Engine.

Finds the DIRECT decision-maker for a candidate's target job posting,
bypassing top-level executives in favor of direct supervisors and department heads.
"""

from __future__ import annotations

import re
from typing import Any, List, Tuple


# Common department keywords for automated detection when department is omitted
DEPARTMENT_KEYWORDS: dict[str, list[str]] = {
    "Kitchen": [
        "chef", "cook", "commis", "pastry", "culinary", "kitchen", "steward", "f&b",
        "food and beverage", "bakery", "butcher"
    ],
    "Sales": [
        "sales", "account executive", "business development", "bdr", "sdr",
        "account manager", "commercial", "tele-sales", "telesales"
    ],
    "Purchase": [
        "purchase", "purchasing", "procurement", "buyer", "sourcing",
        "supply chain", "inventory", "vendor"
    ],
    "Marketing": [
        "marketing", "seo", "sem", "content", "social media", "brand",
        "copywriter", "growth", "digital marketing"
    ],
    "Engineering": [
        "software", "developer", "engineer", "devops", "frontend", "backend",
        "fullstack", "architect", "qa", "test", "data engineer", "machine learning", "ai"
    ],
    "Construction & Civil Engineering": [
        "civil", "mechanical", "electrical", "mep", "hvac", "structural",
        "quantity surveyor", "site engineer", "project engineer", "bim", "autocad"
    ],
    "Healthcare": [
        "nurse", "doctor", "physician", "pharmacist", "clinical", "medical",
        "therapist", "radiologist", "dentist", "healthcare", "hospital"
    ],
    "Product & Design": [
        "product manager", "product owner", "ux", "ui", "designer", "figma"
    ],
    "Legal & Compliance": [
        "legal", "lawyer", "counsel", "paralegal", "compliance", "governance"
    ],
    "Education": [
        "teacher", "educator", "professor", "lecturer", "instructor", "tutor", "curriculum"
    ],
    "Human Resources": [
        "hr", "human resources", "talent", "recruitment", "recruiter",
        "people", "onboarding"
    ],
    "Finance": [
        "accountant", "accounting", "finance", "audit", "tax", "controller",
        "bookkeeper", "payroll"
    ],
    "Operations": [
        "operations", "logistics", "warehouse", "facility", "maintenance",
        "dispatcher", "fleet"
    ],
    "Customer Support": [
        "customer service", "customer support", "client success", "support agent",
        "helpdesk", "call center"
    ],
}


# Executive fallback escalation titles for hotel/kitchen/culinary
HOTEL_EXECUTIVE_FALLBACK_TITLES: list[str] = [
    "Executive Sous Chef",
    "Executive Chef",
    "Head Chef",
    "Outlet Manager",
]

# Highly niche culinary and hospitality departments and their specific primary decision-maker heads
NICHE_DEPARTMENT_MAPPINGS: dict[str, list[str]] = {
    "Cold Kitchen": [
        "Cold Kitchen Chef",
        "Chef Garde Manger",
        "Garde Manger Chef",
        "Head of Cold Kitchen",
    ],
    "Garde Manger": [
        "Chef Garde Manger",
        "Garde Manger Chef",
        "Cold Kitchen Chef",
        "Head of Cold Kitchen",
    ],
    "Pastry": [
        "Pastry Chef",
        "Head Pastry Chef",
        "Executive Pastry Chef",
        "Bakery Chef",
    ],
    "Bakery": [
        "Bakery Chef",
        "Head Baker",
        "Pastry Chef",
        "Head Pastry Chef",
    ],
    "Butchery": [
        "Head Butcher",
        "Master Butcher",
        "Butchery Supervisor",
        "Butchery Chef",
    ],
    "Banquets": [
        "Banquet Chef",
        "Events Head Chef",
        "Banquet Sous Chef",
    ],
    "Sushi": [
        "Head Sushi Chef",
        "Sushi Head Chef",
        "Specialty Chef",
    ],
    "Pizzeria": [
        "Pizza Chef",
        "Head Pizza Chef",
        "Master Pizzaiolo",
    ],
}


def check_niche_department(job_title: str, department: str = "") -> tuple[bool, list[str]]:
    """
    Checks if the job title or department refers to a highly niche department.
    Returns (is_niche, primary_titles).
    """
    combined = f"{department} {job_title}".lower()
    for niche_name, titles in NICHE_DEPARTMENT_MAPPINGS.items():
        pattern = r"\b" + re.escape(niche_name.lower()) + r"\b"
        if re.search(pattern, combined):
            return True, list(titles)
    return False, []


def get_fallback_manager_titles(job_title: str, department: str = "") -> list[str]:
    """
    Returns escalated fallback decision-maker titles when the primary specific head cannot be found.
    For Kitchen/Culinary/Hotel roles: ['Executive Sous Chef', 'Executive Chef', 'Head Chef', 'Outlet Manager']
    For other corporate roles: director and VP level escalation.
    """
    dept = detect_department(job_title, department)
    is_niche, _ = check_niche_department(job_title, department)

    if (
        is_niche
        or dept in {"Kitchen", "Culinary"}
        or any(k in f"{department} {job_title}".lower() for k in ["chef", "cook", "kitchen", "commis", "pastry"])
    ):
        return list(HOTEL_EXECUTIVE_FALLBACK_TITLES)

    return [
        f"{dept} Director",
        f"Head of {dept}",
        f"VP of {dept}",
        "General Manager",
        "Managing Director",
    ]


def get_niche_and_fallback_titles(job_title: str, department: str = "") -> tuple[list[str], list[str], bool]:
    """
    Returns (primary_target_titles, fallback_target_titles, is_niche).
    """
    is_niche, niche_titles = check_niche_department(job_title, department)
    if is_niche:
        return niche_titles, list(HOTEL_EXECUTIVE_FALLBACK_TITLES), True

    primary = get_target_manager_titles(job_title, department)
    fallback = get_fallback_manager_titles(job_title, department)
    return primary, fallback, False


def detect_department(job_title: str, explicit_dept: str = "") -> str:
    """Infers the operational department from explicit input or job title keywords."""
    if explicit_dept and explicit_dept.strip():
        return explicit_dept.strip()

    title_lower = job_title.lower()
    for dept, keywords in DEPARTMENT_KEYWORDS.items():
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw) + r"\b", title_lower):
                return dept

    # Default fallback: clean leading/trailing tokens
    words = [w for w in title_lower.split() if w not in {"junior", "senior", "lead", "assistant", "executive", "intern"}]
    if words:
        return words[0].capitalize()
    return "Operations"


def classify_seniority(job_title: str) -> str:
    """
    Classifies a job title into seniority levels: 'Entry', 'Mid', or 'Senior'.
    
    Rules:
    - Entry: Assistant, Executive (individual contributor in GCC/UK), Commis, Junior, Intern, Coordinator, Specialist, Associate.
    - Mid: Chef de Partie, Manager, Lead, Supervisor, Senior, Sous Chef, Consultant.
    - Senior: Director, VP, Vice President, Head of, General Manager, Chief, Partner.
    """
    t = job_title.lower().strip()

    # Senior keywords (check first for phrases like 'Executive Director' or 'Senior Director')
    if any(k in t for k in [
        "director", "vp", "vice president", "head of", "general manager",
        "chief", "partner", "president", "managing director", "c-level", "cxo"
    ]):
        return "Senior"

    # Mid keywords
    if any(k in t for k in [
        "chef de partie", "party chef", "senior manager", "area manager",
        "lead", "sous chef", "consultant", "supervisor"
    ]):
        return "Mid"

    # In culinary, Commis is distinctly Entry
    if "commis" in t:
        return "Entry"

    # In sales/general, 'Sales Executive', 'Executive', 'Assistant', 'Junior', 'Associate'
    # are entry-level individual contributors
    if any(k in t for k in [
        "assistant", "executive", "junior", "jr", "intern", "associate",
        "coordinator", "officer", "trainee", "clerk", "entry"
    ]):
        return "Entry"

    # Default checks: 'manager' without senior prefix is mid
    if "manager" in t:
        return "Mid"

    if "senior" in t or "sr" in t:
        return "Mid"

    # Default to Entry for general contributor titles
    return "Entry"


def get_target_manager_titles(job_title: str, department: str = "") -> list[str]:
    """
    Maps a job title and optional department to targeted DIRECT line manager titles.

    Examples:
      - 'Sales Executive' -> ['Sales Supervisor', 'Area Sales Manager', 'Sales Team Lead', 'Sales Manager']
      - 'Commis Chef' -> ['Sous Chef', 'Head Chef', 'Executive Sous Chef']
      - 'Chef de Partie' -> ['Head Chef', 'Executive Sous Chef', 'Sous Chef', 'Outlet Manager']
      - 'Senior Sales Manager' -> ['Sales Director', 'Head of Sales', 'VP of Sales', 'General Manager']
      - 'Commis', 'Cold Kitchen' -> ['Cold Kitchen Chef', 'Chef Garde Manger', ...]
    """
    # 0. Check for highly niche department (e.g. Cold Kitchen, Pastry)
    is_niche, niche_titles = check_niche_department(job_title, department)
    if is_niche and niche_titles:
        return list(niche_titles)

    dept = detect_department(job_title, department)
    seniority = classify_seniority(job_title)
    title_lower = job_title.lower()

    target_titles: list[str] = []

    # Domain specific exact overrides
    # 1. Culinary / Kitchen
    if dept in {"Kitchen", "Culinary"} or "chef" in title_lower or "commis" in title_lower:
        if "commis" in title_lower:
            target_titles = ["Sous Chef", "Head Chef", "Executive Sous Chef"]
        elif "chef de partie" in title_lower:
            target_titles = ["Head Chef", "Executive Sous Chef", "Sous Chef", "Outlet Manager"]
        elif "sous chef" in title_lower:
            target_titles = ["Head Chef", "Executive Chef", "Director of Food & Beverage"]
        elif "head chef" in title_lower or seniority == "Senior":
            target_titles = ["Executive Chef", "Food and Beverage Director", "General Manager"]
        else:
            if seniority == "Entry":
                target_titles = ["Sous Chef", "Head Chef", "Kitchen Supervisor"]
            elif seniority == "Mid":
                target_titles = ["Head Chef", "Executive Sous Chef", "Outlet Manager"]
            else:
                target_titles = ["Executive Chef", "Food and Beverage Director", "General Manager"]

    # 2. Sales
    elif dept == "Sales":
        if "executive" in title_lower or seniority == "Entry":
            target_titles = [
                "Sales Supervisor",
                "Area Sales Manager",
                "Sales Team Lead",
                "Sales Manager",
            ]
        elif seniority == "Mid":
            target_titles = [
                "Head of Sales",
                "Sales Director",
                "Area Sales Manager",
                "Senior Sales Manager",
                "Outlet Manager",
            ]
        else:  # Senior
            target_titles = [
                "Sales Director",
                "VP of Sales",
                "Head of Sales",
                "General Manager",
                "Commercial Director",
            ]

    # 3. Purchase / Procurement
    elif dept in {"Purchase", "Procurement"}:
        if seniority == "Entry":
            target_titles = [
                "Purchasing Supervisor",
                "Procurement Team Lead",
                "Purchasing Manager",
                "Procurement Manager",
            ]
        elif seniority == "Mid":
            target_titles = [
                "Head of Procurement",
                "Purchasing Director",
                "Procurement Department Head",
                "Senior Purchasing Manager",
            ]
        else:
            target_titles = [
                "Procurement Director",
                "Supply Chain Director",
                "VP of Procurement",
                "General Manager",
            ]

    # 3.5. Healthcare / Clinical
    elif dept == "Healthcare":
        if seniority == "Entry":
            target_titles = [
                "Charge Nurse",
                "Clinical Supervisor",
                "Unit Manager",
                "Medical Coordinator",
            ]
        elif seniority == "Mid":
            target_titles = [
                "Nursing Director",
                "Head of Clinical Operations",
                "Medical Director",
                "Department Head - Healthcare",
            ]
        else:
            target_titles = [
                "Medical Director",
                "Chief Nursing Officer",
                "Chief Medical Officer",
                "Hospital Director",
            ]

    # 3.6. Software / Product / Construction Engineering
    elif dept in {"Engineering", "Construction & Civil Engineering", "Product & Design"}:
        if seniority == "Entry":
            target_titles = [
                "Engineering Manager",
                "Tech Lead",
                "Senior Project Manager",
                "Department Lead",
            ]
        elif seniority == "Mid":
            target_titles = [
                f"Head of {dept}",
                "Engineering Director",
                "VP of Engineering",
                "Chief Technology Officer",
            ]
        else:
            target_titles = [
                "VP of Engineering",
                "Engineering Director",
                "Chief Technology Officer",
                "General Manager",
            ]

    # 4. General / Other Departments
    else:
        if seniority == "Entry":
            target_titles = [
                f"{dept} Supervisor",
                f"{dept} Team Lead",
                f"Area {dept} Manager",
                f"{dept} Manager",
                f"{dept} Coordinator",
            ]
        elif seniority == "Mid":
            target_titles = [
                f"Head of {dept}",
                f"{dept} Department Head",
                f"{dept} Director",
                f"Senior {dept} Manager",
                "Department Lead",
            ]
        else:  # Senior
            target_titles = [
                f"{dept} Director",
                f"VP of {dept}",
                f"Head of {dept}",
                "General Manager",
                "Managing Director",
            ]

    # Ensure uniqueness while strictly preserving ordering
    seen = set()
    deduped = []
    for t in target_titles:
        cleaned = t.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            deduped.append(cleaned)

    return deduped


def get_department_hierarchy_map(department: str) -> dict[str, list[str]]:
    """
    Returns an organizational hierarchy map for a department across all seniority tiers.
    Used for manual exploration and deep-research administrative views.
    """
    clean_dept = department.strip().capitalize() if department else "Operations"

    if clean_dept in {"Kitchen", "Culinary"}:
        return {
            "Entry": ["Commis I", "Commis II", "Commis III", "Kitchen Assistant"],
            "Mid": ["Chef de Partie", "Demi Chef de Partie", "Junior Sous Chef"],
            "Senior": ["Sous Chef", "Head Chef", "Executive Chef", "F&B Director"],
            "Direct_Manager_Mapping": {
                "Entry_Targets": ["Sous Chef", "Head Chef"],
                "Mid_Targets": ["Head Chef", "Executive Sous Chef", "Outlet Manager"],
                "Senior_Targets": ["Executive Chef", "General Manager"],
            },
        }

    if clean_dept == "Sales":
        return {
            "Entry": ["Sales Executive", "Business Development Representative", "Sales Coordinator"],
            "Mid": ["Sales Manager", "Senior Sales Executive", "Account Manager"],
            "Senior": ["Area Sales Manager", "Head of Sales", "Sales Director", "VP of Sales"],
            "Direct_Manager_Mapping": {
                "Entry_Targets": ["Sales Supervisor", "Area Sales Manager", "Sales Team Lead"],
                "Mid_Targets": ["Head of Sales", "Sales Director", "Area Sales Manager"],
                "Senior_Targets": ["Sales Director", "VP of Sales", "General Manager"],
            },
        }

    # Standard corporate department template
    return {
        "Entry": [f"{clean_dept} Assistant", f"{clean_dept} Executive", f"{clean_dept} Coordinator"],
        "Mid": [f"{clean_dept} Specialist", f"{clean_dept} Manager", f"{clean_dept} Team Lead"],
        "Senior": [f"Head of {clean_dept}", f"{clean_dept} Director", f"VP of {clean_dept}"],
        "Direct_Manager_Mapping": {
            "Entry_Targets": [f"{clean_dept} Supervisor", f"{clean_dept} Team Lead", f"{clean_dept} Manager"],
            "Mid_Targets": [f"Head of {clean_dept}", f"{clean_dept} Department Head", f"{clean_dept} Director"],
            "Senior_Targets": [f"{clean_dept} Director", f"VP of {clean_dept}", "General Manager"],
        },
    }

