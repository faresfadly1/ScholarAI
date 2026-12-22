"""The shape and rules of one discovered scholarship.

Every record must say where it came from. A value the official source does not state is ``None``
and is shown as "Not available": nothing is filled in from memory. "Open" is never typed in by
hand: it follows from verified dates, or from a quoted official "applications are open" sentence
that expires unless it keeps being re-verified.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

LEVELS = ("bachelor", "master", "doctoral")
FUNDING = ("full", "partial", "unknown")
FIELDS = {
    "agriculture": "Agriculture, food and water",
    "architecture": "Architecture and design",
    "arts": "Arts and culture",
    "business": "Business and economics",
    "computing": "Computer science and AI",
    "education": "Education",
    "engineering": "Engineering and materials",
    "environment": "Environment and geosciences",
    "health": "Medicine and health",
    "humanities": "Humanities and languages",
    "law": "Law",
    "life_sciences": "Life sciences",
    "maths": "Mathematics and statistics",
    "physics_chemistry": "Physics and chemistry",
    "social": "Social and political sciences",
}
SOURCES = {
    "erasmus_mundus": {
        "name": "Erasmus Mundus Catalogue (European Commission, EACEA)",
        "url": "https://www.eacea.ec.europa.eu/scholarships/erasmus-mundus-catalogue_en",
    },
    "euraxess": {
        "name": "EURAXESS Funding (European Commission)",
        "url": "https://euraxess.ec.europa.eu/funding/search",
    },
    "official": {
        "name": "Official government and university scholarship pages",
        "url": "",
    },
}
DECLARABLE = {"Open", "Upcoming", "Closed", "Unknown"}
#: A quoted "applications are open" sentence without a deadline is trusted for this long.
DECLARED_OPEN_DAYS = 21
STALE_AFTER_DAYS = 45


def fold(text: str) -> str:
    """Lower-case, accent-free text for matching (Türkiye → turkiye)."""
    text = unicodedata.normalize("NFKD", (text or "").replace("ı", "i").replace("ß", "ss"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")[:140].rstrip("-")


def host(url: str) -> str:
    return (urlsplit(url or "").hostname or "").lower().removeprefix("www.")


NOISE = re.compile(
    r"\b(erasmus|mundus|joint|master'?s?|degree|programme|program|european|international|in|of|"
    r"the|and|for|scholarships?)\b"
)


def dedupe_key(name: str, official_url: str) -> str:
    """The same scholarship listed twice (other capitalisation, "Erasmus Mundus" prefix, http or
    www variants) gives the same key; two scholarships of one university do not."""
    words = re.sub(r"[^a-z0-9 ]+", " ", NOISE.sub(" ", fold(name))).split()
    return f"{host(official_url)}|{' '.join(sorted(set(words)))}"[:300]


def as_date(value) -> date | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def validate(record: dict) -> dict:
    """Reject a record that breaks the rules above. Used by the snapshot builder, the loader, the
    refresher and the tests."""
    name = record.get("slug") or record.get("name")
    for key in ("name", "provider", "official_url", "source_key", "last_verified"):
        if not record.get(key):
            raise ValueError(f"{name}: missing {key}")
    if record["source_key"] not in SOURCES:
        raise ValueError(f"{name}: unknown source {record['source_key']}")
    for url in (record["official_url"], *(e.get("url") for e in record.get("evidence", []))):
        if urlsplit(url or "").scheme not in {"http", "https"}:
            raise ValueError(f"{name}: invalid URL {url!r}")
    if set(record.get("degree_levels", [])) - set(LEVELS):
        raise ValueError(f"{name}: unknown degree level")
    if set(record.get("fields", [])) - set(FIELDS):
        raise ValueError(f"{name}: unknown field")
    if record.get("funding_type", "unknown") not in FUNDING:
        raise ValueError(f"{name}: unknown funding type")
    declared = record.get("declared_status", "Unknown")
    if declared not in DECLARABLE:
        raise ValueError(f"{name}: unknown status {declared}")
    opens, deadline = as_date(record.get("opens")), as_date(record.get("deadline"))
    if opens and deadline and opens > deadline:
        raise ValueError(f"{name}: opens after its deadline")
    quoted = {e["supports"] for e in record.get("evidence", []) if e.get("quote")}
    if deadline and "deadline" not in quoted:
        raise ValueError(f"{name}: a deadline needs a quoted source")
    if opens and "opens" not in quoted:
        raise ValueError(f"{name}: an opening date needs a quoted source")
    if declared != "Unknown" and "status" not in quoted:
        raise ValueError(f"{name}: a declared status needs a quoted source")
    if record.get("funding_type", "unknown") != "unknown" and "funding" not in quoted:
        raise ValueError(f"{name}: a funding type needs a quoted source")
    return record


def status(record: dict, today: date | None = None) -> dict:
    """Current application status, computed on every request."""
    today = today or date.today()
    opens, deadline = as_date(record.get("opens")), as_date(record.get("deadline"))
    declared = record.get("declared_status", "Unknown")
    age = (today - as_date(record["last_verified"])).days
    out = {"verification_age_days": age, "stale": age > STALE_AFTER_DAYS, "days_left": None}
    if deadline and today > deadline:
        # A past date always wins: an expired scholarship is never shown as open.
        return out | {"status": "Closed", "label": f"Closed {deadline:%-d %b %Y}"}
    if declared == "Closed":
        return out | {"status": "Closed", "label": "Closed for this cycle"}
    if opens and today < opens:
        return out | {"status": "Upcoming", "label": f"Opens {opens:%-d %b %Y}"}
    if deadline:
        left = (deadline - today).days
        if opens or declared == "Open":
            return out | {
                "status": "Open",
                "label": f"Open until {deadline:%-d %b %Y}",
                "days_left": left,
            }
        # The deadline is official, but the source does not say whether applications have started.
        return out | {
            "status": "Unknown",
            "label": f"Deadline {deadline:%-d %b %Y}; opening date not stated",
            "days_left": left,
        }
    if declared == "Open":
        if age <= DECLARED_OPEN_DAYS:
            return out | {"status": "Open", "label": "Open; deadline on the official page"}
        return out | {"status": "Unknown", "label": "Was open when last checked"}
    if declared == "Upcoming":
        return out | {"status": "Upcoming", "label": "Announced; dates not published yet"}
    return out | {"status": "Unknown", "label": "Not available; check the official page"}
