"""Production opportunity watch: upcoming / current application cycles from official sources.

Kept apart from the frozen academic corpus and the verified catalog (see knowledge/opportunities.yaml):
it is read from YAML at request time and never ingested, so evaluation results stay reproducible.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import yaml

PATH = Path(__file__).resolve().parents[2] / "knowledge" / "opportunities.yaml"
REQUIRED = [
    "id",
    "programme",
    "cycle",
    "provider",
    "host_country",
    "official_url",
    "evidence_url",
    "evidence_quote",
    "declared_status",
    "last_verified",
]
DECLARABLE = {"Upcoming", "Closed", "Unknown"}  # "Open" may only be computed from verified dates
STALE_AFTER_DAYS = 30


def _host(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.")


def validate(data: dict) -> list[dict]:
    items = data.get("opportunities") or []
    seen = set()
    for o in items:
        missing = [k for k in REQUIRED if not o.get(k)]
        if missing:
            raise ValueError(f"{o.get('id')}: missing {missing}")
        if o["id"] in seen:
            raise ValueError(f"duplicate id {o['id']}")
        seen.add(o["id"])
        if o["declared_status"] not in DECLARABLE:
            raise ValueError(f"{o['id']}: declared_status must be one of {sorted(DECLARABLE)}")
        if _host(o["evidence_url"]) != _host(o["official_url"]):
            raise ValueError(f"{o['id']}: evidence must come from the official domain")
        if o.get("opens") and o.get("deadline") and o["opens"] > o["deadline"]:
            raise ValueError(f"{o['id']}: opens after deadline")
    return items


@lru_cache(maxsize=1)
def _load() -> tuple[str, tuple[dict, ...]]:
    data = yaml.safe_load(PATH.read_text())
    return data.get("version", ""), tuple(validate(data))


def status(o: dict, today: date | None = None) -> dict:
    today = today or date.today()
    opens, deadline = o.get("opens"), o.get("deadline")
    if deadline and today > deadline:
        out = {"status": "Closed", "label": f"Closed — deadline was {deadline:%d %b %Y}"}
    elif opens and deadline and opens <= today:
        out = {
            "status": "Open",
            "label": f"Open until {deadline:%d %b %Y}",
            "days_left": (deadline - today).days,
        }
    elif opens and today < opens:
        out = {"status": "Upcoming", "label": f"Opens {opens:%d %b %Y}"}
    else:
        declared = o["declared_status"]
        label = {
            "Upcoming": "Officially announced — dates not yet published",
            "Closed": "Application stage closed",
            "Unknown": "Cycle not yet announced",
        }[declared]
        out = {"status": declared, "label": label}
    age = (today - o["last_verified"]).days
    out["verification_age_days"] = age
    out["stale"] = age > STALE_AFTER_DAYS
    return out


def list_opportunities(today: date | None = None) -> dict:
    version, items = _load()
    rows = []
    for o in items:
        row = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in o.items()}
        row.update(status(o, today))
        rows.append(row)
    return {"version": version, "items": rows, "count": len(rows)}
