"""Evaluate stated job requirements. Never infer a work permit from residence."""
import re

COUNTRIES = {
    "ae": ("uae|united arab emirates|emirati", "dubai|abu dhabi|sharjah"),
    "sa": ("saudi|saudi arabia|ksa|saudi arabian", "riyadh|jeddah|dammam"),
    "qa": ("qatar|qatari", "doha"),
    "kw": ("kuwait|kuwaiti", "kuwait city"),
    "bh": ("bahrain|bahraini", "manama"),
    "om": ("oman|omani", "muscat"),
}


def evaluate(country, text, nationality=None, visa=None, location=None, years=None, credentials=""):
    code = (country or "").lower()
    if code not in COUNTRIES or not text.strip():
        return "uncertain", "Confirm destination and job requirements."
    names, cities = COUNTRIES[code]
    jd = text.lower()
    nat = (nationality or "").lower().strip()
    permit = (visa or "").lower().replace("_", " ")
    local = bool(re.fullmatch(fr"(?:{names}|{code})(?: national| citizen)?", nat))
    missing = []
    if re.search(fr"\b(?:{names})s?(?: nationals?| citizens?)? only\b|strictly for (?:{names})", jd):
        if nat in ("", "unknown", "gcc national", "n/a"):
            missing.append("nationality")
        elif not local:
            return "restricted", f"{code.upper()} nationals only."
    if re.search(r"local candidates only|must (?:currently )?(?:reside|be based|be living) in", jd):
        if not location:
            missing.append("current residence")
        elif not re.search(fr"\b(?:{names}|{cities}|{code})\b", location.lower()):
            return "restricted", f"Requires residence in {code.upper()}."
    minimum = re.search(r"\b(\d+)\+?\s*years?(?: of)? experience", jd)
    if minimum:
        if years is None:
            missing.append("years of experience")
        elif years < int(minimum[1]):
            return "restricted", "Below stated experience requirement."
    for pattern, label in [(r"driving licen[cs]e", "driving licence"), (r"bachelor", "bachelor’s degree"),
                           (r"master['’]?s degree", "master’s degree"), (r"\bdiploma\b", "diploma")]:
        if re.search(pattern, jd) and not re.search(pattern, credentials.lower()):
            missing.append(label)
    authorized = local or (
        re.search(fr"\b(?:{names}|{code})\b", permit)
        and re.search(r"\b(work permit|authorized to work|work visa)\b", permit)
        and not re.search(r"no |not |expired|cancel|need|visit", permit)
    )
    denied = re.search(r"no (?:visa )?sponsorship|cannot sponsor|sponsorship (?:is )?not|own visa required", jd)
    sponsored = re.search(r"(?:visa |visa sponsorship |sponsorship )(?:and relocation )?(?:is )?(?:provided|available|offered)", jd)
    if not authorized:
        if denied and re.search(r"needs? sponsorship|visit|no work permit", permit):
            return "restricted", "Employer requires existing work authorization."
        if denied or not sponsored or not permit or not nat:
            missing.append(f"{code.upper()} work authorization or employer sponsorship")
    if missing:
        return "uncertain", "Confirm " + ", ".join(missing) + "."
    return "likely_eligible", f"{code.upper()} authorization or explicit sponsorship matches stated requirements."
