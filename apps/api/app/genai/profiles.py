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


def to_iso2(nationality: str | None) -> str | None:
    if not nationality:
        return None
    value = nationality.strip()
    if len(value) == 2 and value.isalpha():
        return value.upper()
    return COUNTRIES.get(value.lower())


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
