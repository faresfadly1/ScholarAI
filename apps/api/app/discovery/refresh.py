"""Lightweight automatic refresh, safe on the free tier.

One run does a bounded amount of polite work, one request at a time with a pause between them:

1. re-read the official page of the records checked longest ago and confirm that every quote behind
   their dates and status is still there;
2. when due, re-read the two public lists (Erasmus Mundus Catalogue, EURAXESS Funding) and add new
   entries or hide the ones that were withdrawn.

It never guesses. If a page can no longer be read, the record keeps its old "last verified" date.
If a quote disappeared, the values it supported are dropped and the record says so.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.discovery import store
from app.discovery.records import dedupe_key, slugify, validate
from app.discovery.snapshot import apply, excluded_keys
from app.models.discovery import DiscoveryScholarship, DiscoverySource

logger = logging.getLogger("scholarai")
RUN_KEY = "refresh"
MIN_INTERVAL = timedelta(hours=20)
LIST_INTERVAL = {"erasmus_mundus": timedelta(days=7), "euraxess": timedelta(days=2)}
BATCH = 20
PAUSE = 2.5
#: EURAXESS answers "too many requests" when its detail pages are read faster than this.
DETAIL_PAUSE = 25
EMJM_URL = "https://www.eacea.ec.europa.eu/scholarships/erasmus-mundus-catalogue_en"
EURAXESS = "https://euraxess.ec.europa.eu"
_running = threading.Lock()


def squash(text: str) -> str:
    """Whitespace- and punctuation-tolerant form, so a re-flowed page still matches its quote."""
    return re.sub(r"[\W_]+", " ", text or "").strip().lower()


def recheck(record: dict, read, today: date) -> tuple[dict, str]:
    """Re-verify one record. ``read(url)`` returns page text or raises ValueError.

    Returns the updated record and one of ``verified``, ``changed`` or ``unreadable``."""
    # ``listing`` quotes come from a list page that moves on (e.g. "Posted on: …").
    evidence = [e for e in record.get("evidence", []) if e.get("quote") and not e.get("listing")]
    if not evidence:
        return record, "unreadable"
    pages: dict[str, str] = {}
    for url in dict.fromkeys(e["url"] for e in evidence):
        try:
            pages[url] = squash(read(url))
        except ValueError:
            return record, "unreadable"
    gone = {e["supports"] for e in evidence if squash(e["quote"]) not in pages[e["url"]]}
    if not gone:
        return {**record, "last_verified": today.isoformat(), "change_note": None}, "verified"
    out = {
        **record,
        "last_verified": today.isoformat(),
        "evidence": [e for e in record["evidence"] if e["supports"] not in gone],
        "change_note": "The official page changed since our last check. Confirm the details there.",
    }
    if gone & {"opens", "deadline", "status"}:
        # The dates describe one cycle together, so none of them survives alone.
        out.update(opens=None, deadline=None, deadline_note=None, declared_status="Unknown")
        out["evidence"] = [
            e for e in out["evidence"] if e["supports"] not in {"opens", "deadline", "status"}
        ]
    if "funding" in gone:
        out.update(funding_type="unknown", funding_summary=None)
    if "eligibility" in gone:
        out["eligibility"] = []
    return out, "changed"


# ------------------------------------------------------------------------------------ public lists
def parse_emjm_list(html: str) -> list[dict]:
    from bs4 import BeautifulSoup

    out = []
    for card in BeautifulSoup(html, "html.parser").select("article.ecl-card"):
        link = card.select_one("[data-ecl-title-link]")
        project = card.find("a", href=re.compile(r"projects/search/details/\d+"))
        if link and link.get("href", "").startswith("http"):
            out.append(
                {
                    "name": re.sub(r"\s+", " ", link.get_text(" ", strip=True)),
                    "url": link["href"],
                    "project": project["href"].rsplit("/", 1)[1] if project else None,
                }
            )
    return out


def parse_euraxess_list(html: str) -> list[dict]:
    from bs4 import BeautifulSoup

    out = []
    for card in BeautifulSoup(html, "html.parser").select("article"):
        link = card.find("a", href=re.compile(r"^/jobs/funding/"))
        if link:
            text = card.get_text(" | ", strip=True)
            posted = re.search(r"Posted on:?\s*([^|\n]+20\d\d)", text)
            out.append(
                {
                    "href": link["href"],
                    "name": link.get_text(" ", strip=True),
                    "posted": one_date(posted.group(1)) if posted else None,
                    "organisation": text[: posted.start()].strip(" |") if posted else "",
                }
            )
    return out


MONTHS = (
    "january february march april may june july august september october november december".split()
)
FULL_DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(MONTHS)})\s+(20\d\d)\b", re.I)
STARTS_LATER = re.compile(
    r"(applications?|call|submissions?|portal)\b[^.\n]{0,60}\b(open|opens|opening|start|starts)\b"
    r"[^.\n]{0,40}\b(on|from)\b",
    re.I,
)
STUDENT_LEVEL = re.compile(
    r"\b(studentships?|scholarships?|(ph\.?\s?d|doctoral|master'?s)\b.{0,60}\b(fund(ed|ing)|prize|grant|"
    r"fellowships?|award))\b",
    re.I,
)
#: Companies that copy other organisations' calls into EURAXESS. Their entries are not official.
REPOSTED = re.compile(r"scientify", re.I)
NOT_STUDENT = re.compile(
    r"post-?doc|visiting (professor|lecturer|scientist)|professorship|sabbatical|erratum|travel",
    re.I,
)
EURAXESS_FIELDS = {
    "engineering": "engineering", "computer science": "computing", "mathematics": "maths",
    "physics": "physics_chemistry", "chemistry": "physics_chemistry", "biological sciences":
    "life_sciences", "medical sciences": "health", "economics": "business", "juridical sciences":
    "law", "history": "humanities", "language sciences": "humanities", "humanities": "humanities",
    "political sciences": "social", "sociology": "social", "psychological sciences": "social",
    "social sciences": "social", "environmental science": "environment", "geosciences":
    "environment", "agricultural sciences": "agriculture", "educational sciences": "education",
    "arts": "arts", "cultural studies": "arts", "architecture": "architecture",
    "natural sciences": "life_sciences", "technology": "engineering",
}  # fmt: skip


def one_date(text: str) -> date | None:
    """The date in a "Deadline" field, only when it holds exactly one complete date."""
    found = {m.groups() for m in FULL_DATE.finditer(text or "")}
    if len(found) != 1:
        return None
    day, month, year = found.pop()
    try:
        return date(int(year), MONTHS.index(month.lower()) + 1, int(day))
    except ValueError:
        return None


def euraxess_record(
    href: str, name: str, text: str, posted: date | None, today: date, organisation: str = ""
):
    """A record from one EURAXESS page, or ``None`` when it is not a dated scholarship for
    students. ``text`` is the page's readable text, one block per line."""
    if not STUDENT_LEVEL.search(name) or NOT_STUDENT.search(name):
        return None
    lines = [line.strip("- #").strip() for line in text.splitlines() if line.strip("- #").strip()]

    def field(label):
        for i, line in enumerate(lines[:-1]):
            if line.lower() == label.lower():
                return lines[i + 1]
        return ""

    if "R1" not in field("Career Stage"):
        return None
    raw = field("Deadline")
    deadline = one_date(raw)
    if not deadline or deadline < today:
        return None
    later = next((line for line in lines if STARTS_LATER.search(line)), None)
    url = EURAXESS + href
    evidence = [{"supports": "deadline", "quote": raw, "url": url}]
    opens = None
    if posted and not later:
        opens = posted
        evidence.append(
            {
                "supports": "opens",
                "quote": f"Posted on: {posted:%-d %B %Y}",
                "url": f"{EURAXESS}/funding/search",
                "listing": True,
            }
        )
    levels = ["doctoral"] if re.search(r"ph\.?\s?d|doctora", name, re.I) else []
    if re.search(r"master'?s", name, re.I):
        levels.insert(0, "master")
    if re.search(r"undergraduate", name, re.I):
        levels.insert(0, "bachelor")
    record = {
        "slug": "euraxess-" + slugify(href.rsplit("/", 1)[1])[:120],
        "source_key": "euraxess",
        "name": name,
        "provider": organisation or "See the official call",
        "official_url": url,
        "requirements_url": url,
        "source_url": url,
        "countries": [],
        "universities": [],
        "degree_levels": levels,
        "fields": sorted(
            {v for k, v in EURAXESS_FIELDS.items() if k in field("Research Field").lower()}
        ),
        "duration_months": [],
        "cycle": None,
        "opens": opens.isoformat() if opens else None,
        "deadline": deadline.isoformat(),
        "deadline_note": later,
        "declared_status": "Unknown",
        "funding_type": "unknown",
        "funding_summary": None,
        "eligibility": [],
        "evidence": evidence,
        "last_verified": today.isoformat(),
        "added_by_refresh": True,
    }
    return validate(record)


# ------------------------------------------------------------------------------------------ the run
def _source(db, key: str) -> DiscoverySource:
    row = db.scalar(select(DiscoverySource).where(DiscoverySource.key == key))
    if not row:
        row = DiscoverySource(key=key)
        db.add(row)
        db.flush()
    return row


def aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def due(db, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    row = db.scalar(select(DiscoverySource).where(DiscoverySource.key == RUN_KEY))
    last = aware(row.last_run_at) if row else None
    return last is None or now - last >= MIN_INTERVAL


def claim(db) -> bool:
    """Record the start of a run. False when another request already took this slot."""
    row = db.scalar(select(DiscoverySource).where(DiscoverySource.key == RUN_KEY).with_for_update())
    now = datetime.now(timezone.utc)
    if row and row.last_run_at and now - aware(row.last_run_at) < MIN_INTERVAL:
        db.rollback()
        return False
    if not row:
        row = DiscoverySource(key=RUN_KEY)
        db.add(row)
    row.last_run_at, row.status, row.message = now, "running", ""
    db.commit()
    return True


def _read(url: str) -> str:
    from app.services.url_fetcher import fetch_public_source

    time.sleep(PAUSE)
    return fetch_public_source(url)["text"]


def _html(url: str) -> str:
    from app.services.url_fetcher import _get

    time.sleep(PAUSE)
    return _get(url)[2].decode("utf-8", "replace")


def recheck_batch(db, today: date, read=_read, size: int = BATCH) -> dict:
    counts = {"verified": 0, "changed": 0, "unreadable": 0, "skipped": 0}
    batch = db.scalars(
        select(DiscoveryScholarship)
        .where(DiscoveryScholarship.active.is_(True))
        .order_by(DiscoveryScholarship.last_checked_at)
        .limit(size)
    ).all()
    for row in batch:
        record = {**store.record_of(row)}
        record.pop("id", None)
        row.last_checked_at = datetime.now(timezone.utc)
        if not any(e.get("quote") for e in record.get("evidence", [])):
            counts["skipped"] += 1
            db.commit()
            continue
        updated, outcome = recheck(record, read, today)
        counts[outcome] += 1
        if outcome != "unreadable":
            apply(row, validate(updated))
        db.commit()
    return counts


def refresh_emjm(db, today: date, html=_html) -> str:
    """Confirm which programmes are still listed; add newly listed ones."""
    listed: dict[str, dict] = {}
    for page in range(0, 15):
        items = parse_emjm_list(html(f"{EMJM_URL}?page={page}"))
        fresh = [i for i in items if (i["project"] or i["url"]) not in listed]
        if not fresh:
            break
        listed.update({(i["project"] or i["url"]): i for i in fresh})
    rows = {
        (r.data or {}).get("project_id") or r.data["official_url"]: r
        for r in db.scalars(
            select(DiscoveryScholarship).where(DiscoveryScholarship.source_key == "erasmus_mundus")
        )
    }
    if len(listed) < 0.6 * max(1, sum(r.active for r in rows.values())):
        # A half-read list must never hide programmes.
        raise ValueError(f"The catalogue returned only {len(listed)} programmes; nothing changed.")
    without_scholarship = excluded_keys()
    keys = {r.dedupe_key for r in db.scalars(select(DiscoveryScholarship))} | without_scholarship
    added = 0
    for key, item in listed.items():
        if key in rows:
            rows[key].active = rows[key].dedupe_key not in without_scholarship
            continue
        if dedupe_key(item["name"], item["url"]) in keys:
            continue
        row = DiscoveryScholarship()
        apply(
            row,
            validate(
                {
                    "slug": "emjm-" + slugify(item["name"])[:120],
                    "source_key": "erasmus_mundus",
                    "name": item["name"],
                    "provider": "Erasmus Mundus consortium",
                    "project_id": item["project"],
                    "official_url": item["url"],
                    "requirements_url": item["url"],
                    "degree_levels": ["master"],
                    "funding_type": "unknown",
                    "evidence": [],
                    "last_verified": today.isoformat(),
                    "added_by_refresh": True,
                }
            ),
        )
        db.add(row)
        added += 1
    hidden = 0
    for key, row in rows.items():
        if key not in listed and row.active:
            row.active, hidden = False, hidden + 1
    db.commit()
    return f"{len(listed)} listed, {added} added, {hidden} no longer listed"


def refresh_euraxess(db, today: date, html=_html, limit: int = 12) -> str:
    known = {
        (r.data or {}).get("official_url")
        for r in db.scalars(
            select(DiscoveryScholarship).where(DiscoveryScholarship.source_key == "euraxess")
        )
    }
    listed: dict[str, dict] = {}
    for page in range(0, 14):
        items = parse_euraxess_list(html(f"{EURAXESS}/funding/search?page={page}"))
        fresh = [i for i in items if i["href"] not in listed]
        if not fresh:
            break
        listed.update({i["href"]: i for i in fresh})
    if not listed:
        raise ValueError("The EURAXESS list could not be read; nothing changed.")
    added = 0
    candidates = [
        h
        for h, item in listed.items()
        if EURAXESS + h not in known
        and STUDENT_LEVEL.search(item["name"])
        and not NOT_STUDENT.search(item["name"])
        and not REPOSTED.search(item["organisation"])
    ]
    from app.services.url_fetcher import html_to_text

    for href in candidates[:limit]:
        time.sleep(DETAIL_PAUSE)
        text = html_to_text(html(EURAXESS + href))["text"]
        item = listed[href]
        record = euraxess_record(
            href, item["name"], text, item["posted"], today, item["organisation"]
        )
        if record and not store.by_slug(db, record["slug"]):
            row = DiscoveryScholarship()
            apply(row, record)
            db.add(row)
            added += 1
            db.commit()
    return f"{len(listed)} listed, {added} added"


def start(session_factory) -> None:
    """Run in a thread of its own: it takes minutes, and the job threads belong to the students."""
    threading.Thread(target=run, args=(session_factory,), name="discovery", daemon=True).start()


def run(session_factory) -> dict:
    """Do one refresh. The caller has already claimed the slot."""
    if not _running.acquire(blocking=False):
        return {"skipped": True}
    try:
        today, report = date.today(), {}
        with session_factory() as db:
            report["recheck"] = recheck_batch(db, today)
            for key, job in (("erasmus_mundus", refresh_emjm), ("euraxess", refresh_euraxess)):
                source = _source(db, key)
                now = datetime.now(timezone.utc)
                last = aware(source.last_run_at)
                if last and now - last < LIST_INTERVAL[key]:
                    continue
                source.last_run_at = now
                db.commit()
                try:
                    source.message, source.status = job(db, today), "ok"
                    source.last_success_at = datetime.now(timezone.utc)
                except Exception as exc:  # one source failing must not stop the others
                    db.rollback()
                    source = _source(db, key)
                    source.status = "unavailable"
                    source.message = (
                        str(exc)[:300] if isinstance(exc, ValueError) else type(exc).__name__
                    )
                report[key] = source.message
                db.commit()
            row = _source(db, RUN_KEY)
            row.status, row.message = "ok", str(report)[:1000]
            row.last_success_at = datetime.now(timezone.utc)
            db.commit()
        store.clear_cache()
        logger.info('{"event": "discovery_refresh", "report": "%s"}', report)
        return report
    finally:
        _running.release()


__all__ = ["claim", "due", "recheck", "run", "start"]
