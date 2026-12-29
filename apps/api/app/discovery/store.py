"""Search over the discovery catalog.

The catalog is a few hundred rows, so it is read once, kept in memory and filtered in Python; the
cache is dropped whenever a row changes. Statuses are computed from today's date on every search.
"""

from __future__ import annotations

import threading
from collections import Counter
from datetime import date

from sqlalchemy import func, select

from app.discovery.countries import COUNTRIES
from app.discovery.records import FIELDS, SOURCES, as_date, fold, status
from app.models.discovery import DiscoveryScholarship, DiscoverySource

PAGE_SIZES = (12, 24, 48)
SORTS = ("relevance", "deadline", "name", "verified")
STATUS_ORDER = {"Open": 0, "Upcoming": 1, "Unknown": 2, "Closed": 3}
_cache: dict = {"stamp": None, "rows": []}
_lock = threading.Lock()


def record_of(row: DiscoveryScholarship) -> dict:
    return {
        **(row.data or {}),
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "source_key": row.source_key,
        "opens": row.opens.isoformat() if row.opens else None,
        "deadline": row.deadline.isoformat() if row.deadline else None,
        "last_verified": row.last_verified.isoformat(),
    }


def _index(record: dict) -> dict:
    names = [COUNTRIES.get(c, c) for c in record.get("countries", [])]
    record["_text"] = fold(
        " ".join(
            [
                record["name"],
                record.get("provider", ""),
                record.get("summary") or "",
                record.get("cycle") or "",
                *record.get("universities", []),
                *names,
                *(FIELDS[f] for f in record.get("fields", [])),
                *record.get("subjects", []),
                *(e.get("text", "") for e in record.get("eligibility", [])),
            ]
        )
    )
    record["_name"] = fold(record["name"] + " " + record.get("provider", ""))
    record["_universities"] = [fold(u) for u in record.get("universities", [])]
    return record


def rows(db) -> list[dict]:
    stamp = db.execute(
        select(func.count(), func.max(DiscoveryScholarship.updated_at)).where(
            DiscoveryScholarship.active.is_(True)
        )
    ).one()
    stamp = tuple(str(v) for v in stamp)
    with _lock:
        if _cache["stamp"] != stamp:
            _cache["rows"] = [
                _index(record_of(r))
                for r in db.scalars(
                    select(DiscoveryScholarship).where(DiscoveryScholarship.active.is_(True))
                )
            ]
            _cache["stamp"] = stamp
        return _cache["rows"]


def clear_cache():
    with _lock:
        _cache.update(stamp=None, rows=[])


def public(record: dict, today: date | None = None) -> dict:
    out = {k: v for k, v in record.items() if not k.startswith("_") and k != "id"}
    source = SOURCES[record["source_key"]]
    return {
        **out,
        **status(record, today),
        "kind": kind(record),
        "country_names": [COUNTRIES.get(c, c) for c in record.get("countries", [])],
        "field_names": [FIELDS[f] for f in record.get("fields", [])],
        "source": {
            "key": record["source_key"],
            "name": record.get("source_name") or source["name"],
            "url": record.get("source_url") or source["url"] or record["official_url"],
        },
    }


def kind(record: dict) -> str:
    """An Erasmus Mundus entry is a study programme that may award scholarships; every other entry
    is a named scholarship or a funded position."""
    return "programme" if record["source_key"] == "erasmus_mundus" else "scholarship"


#: facet name → values of a record
FACETS = {
    "kind": lambda r: [kind(r)],
    "country": lambda r: r.get("countries", []),
    "university": lambda r: r.get("universities", []),
    "field": lambda r: r.get("fields", []),
    "level": lambda r: r.get("degree_levels", []),
    "duration": lambda r: [str(m) for m in r.get("duration_months", [])],
    "funding": lambda r: [r.get("funding_type", "unknown")],
    "year": lambda r: [r["cycle"]] if r.get("cycle") else [],
    "status": lambda r: [r["status"]],
    "source": lambda r: [r["source_key"]],
}


def search(
    db,
    *,
    q: str = "",
    filters: dict[str, list[str]] | None = None,
    deadline_from: date | None = None,
    deadline_to: date | None = None,
    sort: str = "relevance",
    page: int = 1,
    page_size: int = 12,
    today: date | None = None,
) -> dict:
    today = today or date.today()
    filters = {k: set(v) for k, v in (filters or {}).items() if v}
    terms = fold(q).split()
    found = []
    for base in rows(db):
        if terms and not all(t in base["_text"] for t in terms):
            continue
        record = {**base, **status(base, today)}
        deadline = as_date(record.get("deadline"))
        if deadline_from and (not deadline or deadline < deadline_from):
            continue
        if deadline_to and (not deadline or deadline > deadline_to):
            continue
        found.append(record)

    def matches(record, skip=None):
        return all(
            name == skip or wanted & set(FACETS[name](record)) for name, wanted in filters.items()
        )

    selected = [r for r in found if matches(r)]
    far = date.max.isoformat()

    def deadline_key(r):
        # Dates still ahead first (nearest first), then no date, then dates already past.
        d = r.get("deadline")
        past = bool(d and d < today.isoformat())
        return (past, d or far) if not past else (True, far)

    keys = {
        "name": lambda r: r["_name"],
        "deadline": lambda r: (STATUS_ORDER[r["status"]] == 3, *deadline_key(r), r["_name"]),
        "verified": lambda r: (-as_date(r["last_verified"]).toordinal(), r["_name"]),
        "relevance": lambda r: (
            -sum(t in r["_name"] for t in terms),
            STATUS_ORDER[r["status"]],
            # Within the same availability: scholarships before study programmes, and funding
            # confirmed by the official page before funding that is not stated.
            kind(r) != "scholarship",
            r.get("funding_type", "unknown") == "unknown",
            *deadline_key(r),
            r["_name"],
        ),
    }
    selected.sort(key=keys.get(sort, keys["relevance"]))
    total = len(selected)
    pages = max(1, -(-total // page_size))
    page = min(max(1, page), pages)
    window = selected[(page - 1) * page_size : page * page_size]

    # Each facet is counted with every other filter applied, so its numbers say what choosing
    # another value would return.
    facets = {}
    for name, values in FACETS.items():
        counts = Counter(v for r in found if matches(r, skip=name) for v in values(r))
        for chosen in filters.get(name, ()):
            counts.setdefault(chosen, 0)
        facets[name] = [
            {"value": v, "label": label_of(name, v), "count": n} for v, n in counts.items()
        ]
        facets[name].sort(key=lambda f: facet_order(name, f))
    return {
        "items": [public(r, today) for r in window],
        "total": total,
        "page": page,
        "pages": pages,
        "page_size": page_size,
        "facets": facets,
        "catalog_total": len(rows(db)),
    }


def label_of(facet: str, value: str) -> str:
    if facet == "country":
        return COUNTRIES.get(value, value)
    if facet == "field":
        return FIELDS.get(value, value)
    if facet == "level":
        return {"bachelor": "Bachelor's", "master": "Master's", "doctoral": "PhD"}.get(value, value)
    if facet == "duration":
        months = int(value) if value.isdigit() else 0
        ects = {12: 60, 18: 90, 24: 120}.get(months)
        return f"{value} months" + (f" / {ects} ECTS" if ects else "")
    if facet == "funding":
        return {
            "full": "Fully funded",
            "partial": "Partially funded",
            "unknown": "Funding not stated",
        }.get(value, value)
    if facet == "kind":
        return {"scholarship": "Scholarships", "programme": "Study programmes"}.get(value, value)
    if facet == "source":
        return SOURCES[value]["name"] if value in SOURCES else value
    return value


def facet_order(facet: str, item: dict):
    if facet == "status":
        return (STATUS_ORDER.get(item["value"], 9), "")
    if facet == "level":
        return (("bachelor", "master", "doctoral").index(item["value"]), "")
    if facet == "duration":
        return (int(item["value"]) if item["value"].isdigit() else 999, "")
    if facet == "funding":
        return (("full", "partial", "unknown").index(item["value"]), "")
    if facet == "kind":
        return (("scholarship", "programme").index(item["value"]), "")
    return (0, fold(item["label"]))


def by_slug(db, slug: str) -> DiscoveryScholarship | None:
    return db.scalar(select(DiscoveryScholarship).where(DiscoveryScholarship.slug == slug))


def sources(db) -> list[dict]:
    state = {s.key: s for s in db.scalars(select(DiscoverySource))}
    counts = Counter(r["source_key"] for r in rows(db))
    newest: dict[str, str] = {}
    for r in rows(db):
        newest[r["source_key"]] = max(newest.get(r["source_key"], ""), r["last_verified"])
    return [
        {
            "key": key,
            **meta,
            "count": counts.get(key, 0),
            "last_verified": newest.get(key),
            "status": state[key].status if key in state else "ok",
            "message": state[key].message if key in state else "",
            "last_refresh": (
                state[key].last_success_at.isoformat()
                if key in state and state[key].last_success_at
                else None
            ),
        }
        for key, meta in SOURCES.items()
    ]
