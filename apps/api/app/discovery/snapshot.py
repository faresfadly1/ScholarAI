"""Load the bundled, reviewed snapshot (``knowledge/discovery.json``) into the database.

Runs on every start of the API, so it first compares one version string and stops there when
nothing changed. A row that a live refresh verified more recently than the snapshot is kept.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

PATH = Path(__file__).resolve().parents[2] / "knowledge" / "discovery.json"
SNAPSHOT_KEY = "snapshot"
EXCLUDED = PATH.with_name("discovery_excluded.json")
COLUMNS = {"slug", "name", "source_key", "opens", "deadline", "last_verified"}


def bundled_version() -> str:
    # The version is the first key of the file; reading 200 bytes avoids parsing ~1 MB on start.
    with PATH.open(encoding="utf-8") as f:
        head = f.read(200)
    return head.split('"version": "', 1)[1].split('"', 1)[0]


def excluded_keys() -> set[str]:
    """Programmes on a public list whose own page says that no scholarship is offered."""
    from app.discovery.records import dedupe_key

    if not EXCLUDED.exists():
        return set()
    listed = json.loads(EXCLUDED.read_text(encoding="utf-8"))
    return {dedupe_key(e["name"], e["url"]) for e in listed}


def load_if_changed(db) -> int:
    """Return the number of rows written (0 when the snapshot is already loaded)."""
    version = bundled_version()
    current = db.execute(
        text("SELECT version FROM discovery_sources WHERE key = :key"), {"key": SNAPSHOT_KEY}
    ).scalar()
    if current == version:
        return 0
    return load(db, json.loads(PATH.read_text(encoding="utf-8")))


def apply(row, record: dict) -> None:
    """Copy a validated record onto a database row."""
    from app.discovery.records import as_date, dedupe_key

    row.slug, row.name = record["slug"], record["name"][:300]
    row.source_key = record["source_key"]
    row.dedupe_key = dedupe_key(record["name"], record["official_url"])
    row.opens, row.deadline = as_date(record.get("opens")), as_date(record.get("deadline"))
    row.last_verified = as_date(record["last_verified"])
    row.data = {k: v for k, v in record.items() if k not in COLUMNS}
    row.active = True


def load(db, snapshot: dict) -> int:
    from sqlalchemy import select

    from app.discovery.records import as_date, validate
    from app.models.discovery import DiscoveryScholarship, DiscoverySource

    existing = {r.slug: r for r in db.scalars(select(DiscoveryScholarship))}
    now = datetime.now(timezone.utc)
    written, bundled = 0, set()
    for record in snapshot["items"]:
        validate(record)
        bundled.add(record["slug"])
        row = existing.get(record["slug"])
        if row and row.active and row.last_verified > as_date(record["last_verified"]):
            continue
        if not row:
            row = DiscoveryScholarship(last_checked_at=now)
            db.add(row)
        apply(row, record)
        written += 1
    without_scholarship = excluded_keys()
    for slug, row in existing.items():
        # Rows dropped from the snapshot are hidden, not deleted: students may be tracking them.
        # Rows that a live refresh added on its own are not the snapshot's to remove.
        if slug not in bundled and (
            not (row.data or {}).get("added_by_refresh") or row.dedupe_key in without_scholarship
        ):
            row.active = False
    source = db.scalar(select(DiscoverySource).where(DiscoverySource.key == SNAPSHOT_KEY))
    if not source:
        source = DiscoverySource(key=SNAPSHOT_KEY)
        db.add(source)
    source.version, source.item_count = snapshot["version"], len(snapshot["items"])
    source.last_run_at = source.last_success_at = now
    db.commit()
    return written
