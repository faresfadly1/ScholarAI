"""What the assistant may compare with the rules when the student switched "Use my profile" on."""

from __future__ import annotations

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
    if code := DEMONYMS.get(str(out.get("nationality") or "").strip().lower()):
        out["nationality"] = code
    return out
