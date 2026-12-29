"""Map the student's saved ScholarAI profile onto the keys the deterministic eligibility engine uses.

Only the fields needed for rule checks are mapped; the result is passed to the *local* model only
(no third-party AI provider receives profile data)."""

from __future__ import annotations

COUNTRIES = {
    "turkey": "TR",
    "türkiye": "TR",
    "turkiye": "TR",
    "egypt": "EG",
    "argentina": "AR",
    "belize": "BZ",
    "venezuela": "VE",
    "bosnia and herzegovina": "BA",
    "brunei": "BN",
    "pakistan": "PK",
    "japan": "JP",
    "bahrain": "BH",
    "cambodia": "KH",
    "morocco": "MA",
    "philippines": "PH",
    "sudan": "SD",
    "tajikistan": "TJ",
    "jordan": "JO",
    "tunisia": "TN",
    "turkmenistan": "TM",
    "ukraine": "UA",
    "marshall islands": "MH",
    "syria": "SY",
    "iraq": "IQ",
    "iran": "IR",
    "india": "IN",
    "indonesia": "ID",
    "nigeria": "NG",
    "kenya": "KE",
    "ghana": "GH",
    "ethiopia": "ET",
    "bangladesh": "BD",
    "vietnam": "VN",
    "viet nam": "VN",
    "mongolia": "MN",
    "kazakhstan": "KZ",
    "uzbekistan": "UZ",
    "kyrgyzstan": "KG",
    "azerbaijan": "AZ",
    "georgia": "GE",
    "palestine": "PS",
    "lebanon": "LB",
    "algeria": "DZ",
    "libya": "LY",
    "yemen": "YE",
    "afghanistan": "AF",
    "nepal": "NP",
    "sri lanka": "LK",
    "china": "CN",
    "korea": "KR",
    "south korea": "KR",
    "hungary": "HU",
    "germany": "DE",
    "united states": "US",
    "usa": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "saudi arabia": "SA",
    "united arab emirates": "AE",
    "brazil": "BR",
    "mexico": "MX",
    "colombia": "CO",
    "peru": "PE",
    "chile": "CL",
}


# How people write a nationality in English, next to the country names above.
DEMONYMS = {
    "turkish": "TR",
    "egyptian": "EG",
    "pakistani": "PK",
    "japanese": "JP",
    "moroccan": "MA",
    "sudanese": "SD",
    "jordanian": "JO",
    "tunisian": "TN",
    "ukrainian": "UA",
    "syrian": "SY",
    "iraqi": "IQ",
    "iranian": "IR",
    "indian": "IN",
    "indonesian": "ID",
    "nigerian": "NG",
    "kenyan": "KE",
    "ghanaian": "GH",
    "ethiopian": "ET",
    "bangladeshi": "BD",
    "vietnamese": "VN",
    "kazakh": "KZ",
    "uzbek": "UZ",
    "azerbaijani": "AZ",
    "georgian": "GE",
    "palestinian": "PS",
    "lebanese": "LB",
    "algerian": "DZ",
    "libyan": "LY",
    "yemeni": "YE",
    "afghan": "AF",
    "nepali": "NP",
    "chinese": "CN",
    "south korean": "KR",
    "hungarian": "HU",
    "german": "DE",
    "american": "US",
    "british": "GB",
    "saudi": "SA",
    "brazilian": "BR",
    "mexican": "MX",
}


def to_iso2(nationality: str | None) -> str | None:
    if not nationality:
        return None
    value = nationality.strip()
    if len(value) == 2 and value.isalpha():
        return value.upper()
    return COUNTRIES.get(value.lower()) or DEMONYMS.get(value.lower())


def degree_key(degree: str | None) -> str | None:
    text = (degree or "").lower()
    if not text:
        return None
    if "phd" in text or "doctor" in text:
        return "doctoral"
    if "master" in text or "msc" in text or "m.sc" in text or text.startswith("ma"):
        return "master"
    if (
        "bachelor" in text
        or "bsc" in text
        or "b.sc" in text
        or "undergrad" in text
        or "licen" in text
    ):
        return "bachelor"
    if "high" in text or "secondary" in text:
        return "high-school"
    return None


def with_document_facts(data: dict | None, facts: list[tuple[str, object]]) -> dict:
    """Profile data with the values read from the student's own documents. As in the eligibility
    analysis, a document outranks what was typed for grades, language tests and graduation."""
    out = dict(data or {})
    found: dict = {}
    for key, value in facts:
        if value not in (None, ""):
            found.setdefault(key, value)
    if found.get("gpa") is not None and found.get("gpa_scale") is not None:
        out["gpa"], out["gpa_scale"] = found["gpa"], found["gpa_scale"]
    for test in ("ielts", "toefl"):
        if found.get(test) is not None:
            out["english_test"], out["english_score"] = test, found[test]
            break
    if found.get("graduation_date"):
        out["graduation_date"] = found["graduation_date"]
    for key in ("degree", "nationality", "date_of_birth"):
        if found.get(key) and not out.get(key):
            out[key] = found[key]
    return out


def eligibility_profile(data: dict | None) -> dict:
    data = data or {}
    out: dict = {}
    if data.get("gpa") is not None:
        out["gpa"] = data["gpa"]
        out["gpa_scale"] = data.get("gpa_scale") or 4
    if data.get("date_of_birth"):
        out["birth_date"] = str(data["date_of_birth"])
    if iso := to_iso2(data.get("nationality")):
        out["nationality"] = iso
    if deg := degree_key(data.get("degree")):
        out["highest_degree"] = deg
    if data.get("graduation_date"):
        out["expected_graduation"] = str(data["graduation_date"])
    test, score = (data.get("english_test") or "").lower(), data.get("english_score")
    if test and score is not None:
        out["languages"] = {test: score}
    return out


def target_level(data: dict | None) -> str | None:
    return degree_key((data or {}).get("target_degree"))
