"""Read explicitly labeled metadata without inventing missing details."""

import re
from datetime import date


def extract_metadata(text):
    data = {}
    labels = {
        "provider": "Provider",
        "university": "University",
        "country": "Country",
        "degree_level": "Degree(?: level)?",
        "field": "Field(?: of study)?",
        "funding_type": "Funding(?: type)?",
        "currency": "Currency",
        "description": "Description",
        "application_process": "Application process",
    }
    for key, label in labels.items():
        match = re.search(rf"^{label}\s*:\s*(.+)$", text, re.I | re.M)
        if match:
            data[key] = match.group(1).strip()
    match = re.search(r"^(?:Application )?Deadline\s*:\s*(\d{4}-\d{2}-\d{2})", text, re.I | re.M)
    if match:
        try:
            data["deadline"] = date.fromisoformat(match.group(1)).isoformat()
        except ValueError:
            pass
    stipend = re.search(r"^Stipend\s*:\s*(\d+(?:\.\d+)?)", text, re.I | re.M)
    if stipend:
        data["stipend"] = float(stipend.group(1))
    for kind in ["tuition", "housing", "flight", "insurance"]:
        match = re.search(rf"^{kind}\s*(?:covered)?\s*:\s*(yes|no|true|false)\b", text, re.I | re.M)
        if match:
            data[f"{kind}_covered"] = match.group(1).lower() in {"yes", "true"}
    return data


MONTHS = [
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
]  # fmt: skip
MONTH_RE = "|".join(MONTHS)
DATE_PATTERNS = [
    rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\.?\s+(?P<m>{MONTH_RE})\s+(?P<y>20\d{{2}})",
    rf"(?P<m>{MONTH_RE})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>20\d{{2}})",
    r"(?P<y>20\d{2})-(?P<mm>\d{2})-(?P<d>\d{2})",
]
HOST_COUNTRIES = [
    "Germany", "Hungary", "United Kingdom", "UK", "France", "Italy", "Netherlands", "Sweden",
    "Norway", "Turkey", "Türkiye", "Japan", "Korea", "China", "United States", "USA", "Canada",
    "Australia", "Spain", "Austria", "Switzerland", "Belgium", "Ireland", "Finland", "Denmark",
    "Poland", "Czech Republic", "Portugal", "New Zealand", "Taiwan", "Singapore",
]  # fmt: skip
COUNTRY_NAMES = {"UK": "United Kingdom", "USA": "United States", "Türkiye": "Turkey"}


def find_dates(text):
    found = []
    for pattern in DATE_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            parts = match.groupdict()
            month = int(parts["mm"]) if parts.get("mm") else MONTHS.index(parts["m"].lower()) + 1
            try:
                found.append((match.start(), date(int(parts["y"]), month, int(parts["d"]))))
            except ValueError:
                continue
    return [d for _, d in sorted(found)]


def find_deadline(text):
    """The application deadline stated in the source, with the sentence it came from."""
    for raw in text.splitlines():
        for sentence in re.split(r"(?<=[.!?])\s+", raw):
            low = sentence.lower()
            if not re.search(
                r"deadline|closing date|apply by|applications? (?:close|must be)", low
            ):
                continue
            if re.search(r"recommendation letter|supervisor|visa|deadlines? \d{4}/", low):
                continue
            stated = re.search(
                r"(?:deadline|closing date)[^.]{0,50}?(?:\bis\b|\bwas\b|:|\bon\b|\bby\b|\bfor\b[^.]{0,40}?\b(?:is|was)\b)"
                r"(.{0,60})|apply by(.{0,40})",
                sentence,
                re.I,
            )
            if not stated or re.search(r"\buntil\b|\bbefore the\b", low):
                continue
            dates = find_dates(stated.group(1) or stated.group(2) or "")
            if dates:
                return dates[0], sentence.strip()[:300]
    match = re.search(
        rf"((?:\d{{1,2}}\s+(?:{MONTH_RE})\s+20\d{{2}}|20\d{{2}}-\d{{2}}-\d{{2}})[^\n]{{0,25}}?)\s*\n?"
        r"\s*submitting (?:the )?application",
        text,
        re.I,
    )
    if match:
        dates = find_dates(match.group(1))
        if dates:
            return dates[0], match.group(0).strip()[:300]
    return None, ""


TLD_COUNTRIES = {
    "de": "Germany", "hu": "Hungary", "uk": "United Kingdom", "fr": "France", "it": "Italy",
    "nl": "Netherlands", "se": "Sweden", "no": "Norway", "tr": "Turkey", "jp": "Japan",
    "kr": "Korea", "cn": "China", "ca": "Canada", "au": "Australia", "es": "Spain", "at": "Austria",
    "ch": "Switzerland", "be": "Belgium", "ie": "Ireland", "fi": "Finland", "dk": "Denmark",
    "pl": "Poland", "cz": "Czech Republic", "pt": "Portugal", "nz": "New Zealand", "tw": "Taiwan",
}  # fmt: skip


def find_country(text, url=""):
    counts = {}
    for name in HOST_COUNTRIES:
        hits = len(re.findall(rf"\b(?:in|to|of) (?:the )?{re.escape(name)}\b", text))
        if hits:
            key = COUNTRY_NAMES.get(name, name)
            counts[key] = counts.get(key, 0) + hits
    if not counts:
        return ""
    if len(counts) >= 3:
        return ""  # several host countries (e.g. a consortium); do not pick one
    best = max(counts, key=counts.get)
    ranked = sorted(counts.values(), reverse=True)
    if counts[best] < 2 or (len(ranked) > 1 and ranked[1] * 2 > counts[best]):
        return ""
    host = re.sub(r"^https?://", "", url or "").split("/")[0].split(":")[0]
    domain_country = TLD_COUNTRIES.get(host.rsplit(".", 1)[-1].lower()) if host else None
    if domain_country and domain_country != best:
        return ""  # the text and the official site disagree; leave it for the user
    return best


def find_funding(text):
    data = {}
    amount = None
    for candidate in re.finditer(
        r"(\d{1,2}[,.]?\d{3}|\d{3,4})\s*(euros?|EUR|€|HUF|GBP|£|USD|\$)\s*(?:a|per|/)\s*month|"
        r"monthly (?:payments?|allowance|stipend|living allowance)[^.\n]{0,40}?"
        r"(\d{1,2}[,.]?\d{3}|\d{3,4})\s*(euros?|EUR|€|HUF|GBP|£|USD)",
        text,
        re.I,
    ):
        context = text[max(0, candidate.start() - 120) : candidate.end() + 40].lower()
        if not re.search(
            r"reduced|fail|cost of living|living costs|estimated|rent|charged", context
        ):
            amount = candidate
            break
    if amount:
        value = (amount.group(1) or amount.group(3)).replace(",", "").replace(".", "")
        currency = (amount.group(2) or amount.group(4)).upper().replace("EUROS", "EUR")
        data["stipend"] = float(value)
        data["currency"] = {"€": "EUR", "EURO": "EUR", "£": "GBP", "$": "USD"}.get(
            currency, currency
        )
        start = max(text.rfind("\n", 0, amount.start()), text.rfind(". ", 0, amount.start()) + 1, 0)
        end = min(
            [i for i in (text.find("\n", amount.end()), text.find(". ", amount.end())) if i >= 0]
            or [len(text)]
        )
        data["funding_summary"] = text[start:end].strip(" -.\n")[:240]
    if re.search(r"fully[- ]funded|full scholarship|tuition[- ]free|tuition fee (?:waiver|exemption)|"
                 r"exempt(?:ion)? from (?:the )?tuition", text, re.I):  # fmt: skip
        data["funding_type"] = "Fully funded"
    elif amount:
        data["funding_type"] = "Monthly stipend"
    if re.search(r"does not cover tuition|tuition fees are not covered", text, re.I):
        data["tuition_covered"] = False
    return data


def extract_page_metadata(text, url=""):
    """Details stated in an official page or PDF. Every value is read from the text; missing
    details stay missing."""
    data = extract_metadata(text)
    if "deadline" not in data:
        deadline, quote = find_deadline(text)
        if deadline:
            data["deadline"] = deadline.isoformat()
            data["deadline_source"] = quote
    if not data.get("country"):
        country = find_country(text, url)
        if country:
            data["country"] = country
    for key, value in find_funding(text).items():
        data.setdefault(key, value)
    return data


def merge_source_metadata(sources):
    """Details read from each official source on its own, then merged: the first source that
    states a detail wins. Reading each page separately keeps, for example, a long list of eligible
    countries in a call PDF from hiding the host country named on the programme page."""
    merged = {}
    for source in sources:
        for key, value in extract_page_metadata(source["text"], source.get("url") or "").items():
            if value not in (None, "", [], {}) and key not in merged:
                merged[key] = value
    return merged
