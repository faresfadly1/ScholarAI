"""Scholarship discovery endpoints: search the real, sourced catalog, add an entry to the student's
own scholarships (which starts the normal extraction and analysis workflow) and track it."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import current_user
from app.core.limits import limit
from app.db.session import SessionLocal, get_db
from app.discovery import refresh, store
from app.discovery.records import status
from app.models.discovery import DiscoveryScholarship, DiscoveryTracking
from app.models.entities import Scholarship, User
from app.schemas.contracts import StrictModel
from app.services.repository import serialize
from app.tasks.queue import enqueue

router = APIRouter(prefix="/api/discovery", tags=["Scholarship discovery"])
Multi = Annotated[list[str], Query(max_length=40)]


def _row(db, slug: str) -> DiscoveryScholarship:
    row = store.by_slug(db, slug)
    if not row:
        raise HTTPException(404, "Scholarship not found")
    return row


def _mine(db, user_id: str) -> dict[str, str]:
    """catalog slug → id of the student's own copy"""
    return {
        slug: s.id
        for s in db.scalars(select(Scholarship).where(Scholarship.user_id == user_id))
        if (slug := (s.data or {}).get("discovery_slug"))
    }


def _one_at_a_time(db, user_id: str) -> None:
    """Serialise writes of one student, so a double click never creates two copies."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def _tracked(db, user_id: str) -> dict[str, str]:
    return {
        slug: state
        for slug, state in db.execute(
            select(DiscoveryScholarship.slug, DiscoveryTracking.status)
            .join(DiscoveryTracking, DiscoveryTracking.discovery_id == DiscoveryScholarship.id)
            .where(DiscoveryTracking.user_id == user_id)
        )
    }


@router.get("")
def search(
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
    q: str = Query("", max_length=200),
    country: Multi = [],
    university: Multi = [],
    field: Multi = [],
    level: Multi = [],
    duration: Multi = [],
    funding: Multi = [],
    year: Multi = [],
    status: Multi = [],
    source: Multi = [],
    kind: Multi = [],
    deadline_from: date | None = None,
    deadline_to: date | None = None,
    sort: Literal["relevance", "deadline", "name", "verified"] = "relevance",
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(12, ge=1, le=48),
):
    limit(request, "discovery", 120, user.id)
    if deadline_from and deadline_to and deadline_from > deadline_to:
        raise HTTPException(422, "The first deadline date must not be after the second one")
    result = store.search(
        db,
        q=q,
        filters={
            "country": country,
            "university": university,
            "field": field,
            "level": level,
            "duration": duration,
            "funding": funding,
            "year": year,
            "status": status,
            "source": source,
            "kind": kind,
        },
        deadline_from=deadline_from,
        deadline_to=deadline_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    mine, tracked = _mine(db, user.id), _tracked(db, user.id)
    for item in result["items"]:
        item["scholarship_id"] = mine.get(item["slug"])
        item["tracking"] = tracked.get(item["slug"])
    return result


@router.get("/sources")
def sources(user=Depends(current_user), db: Session = Depends(get_db)):
    return {"items": store.sources(db)}


@router.post("/refresh", status_code=202)
def start_refresh(request: Request, db: Session = Depends(get_db)):
    """Start the bounded refresh when one is due.

    Called once a day by the scheduled GitHub workflow. It needs no secret because it accepts no
    input and cannot be used to cause extra work: at most one run starts every 20 hours."""
    limit(request, "discovery-refresh", 6)
    if not refresh.due(db) or not refresh.claim(db):
        return {"started": False, "reason": "not due"}
    refresh.start(SessionLocal)
    return {"started": True}


@router.get("/{slug}")
def detail(slug: str, user=Depends(current_user), db: Session = Depends(get_db)):
    row = _row(db, slug)
    return {
        **store.public(store.record_of(row)),
        "active": row.active,
        "scholarship_id": _mine(db, user.id).get(slug),
        "tracking": _tracked(db, user.id).get(slug),
    }


LEVEL_NAMES = {"bachelor": "Bachelor's", "master": "Master's", "doctoral": "PhD"}
FUNDING_NAMES = {"full": "Fully funded", "partial": "Partial funding"}


@router.post("/{slug}/add", status_code=202)
def add(slug: str, request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    """Copy the entry into the student's scholarships and read its official requirements."""
    limit(request, "scholarship", 10, user.id)
    row = _row(db, slug)
    _one_at_a_time(db, user.id)
    existing = _mine(db, user.id).get(slug)
    if existing:
        return {**serialize(db.get(Scholarship, existing)), "already_added": True}
    record = store.public(store.record_of(row))
    levels = [LEVEL_NAMES[level] for level in record.get("degree_levels", [])]
    data = {
        "discovery_slug": slug,
        "university": ", ".join(record.get("universities", [])[:3]) or record["provider"],
        "country": ", ".join(record["country_names"][:4]),
        "degree_level": " / ".join(levels),
        "field": ", ".join(record["field_names"][:4]),
        "deadline": record.get("deadline"),
        "funding_type": FUNDING_NAMES.get(record.get("funding_type"), "Not specified"),
        "funding_summary": record.get("funding_summary"),
        "official_url": record["official_url"],
        "last_verified": record["last_verified"],
        # Quotes from the official pages, used when a page cannot be read or lists nothing.
        "verified_requirements": [
            {"text": e["text"], "url": e["url"]} for e in record.get("eligibility", [])
        ],
        "extra_sources": [
            {"url": url, "label": "Official requirements"}
            for url in record.get("extra_requirement_urls", [])[:3]
        ],
    }
    item = Scholarship(
        user_id=user.id,
        name=record["name"][:250],
        source_url=record.get("requirements_url") or record["official_url"],
        source_text="",
        source_type="Official source (ScholarAI catalog)",
        data={k: v for k, v in data.items() if v},
    )
    db.add(item)
    db.commit()
    enqueue("scholarship", item.id)
    db.refresh(item)
    return serialize(item)


# ------------------------------------------------------------------------------------------ tracker
class TrackInput(StrictModel):
    status: Literal[
        "Interested", "Preparing", "Submitted", "Interview", "Result", "Not applying"
    ] = "Interested"
    notes: str = Field(default="", max_length=4000)
    checklist: dict[str, bool] = Field(default_factory=dict, max_length=40)


def tracking_rows(db, user_id: str) -> list[dict]:
    """Tracked discovery entries in the shape the tracker page uses."""
    mine = _mine(db, user_id)
    out = []
    for saved, row in db.execute(
        select(DiscoveryTracking, DiscoveryScholarship)
        .join(DiscoveryScholarship, DiscoveryScholarship.id == DiscoveryTracking.discovery_id)
        .where(DiscoveryTracking.user_id == user_id)
    ):
        record = store.record_of(row)
        out.append(
            {
                "kind": "discovery",
                "slug": row.slug,
                "name": row.name,
                "provider": record.get("provider"),
                "official_url": record["official_url"],
                "application_deadline": record["deadline"],
                "scholarship_id": mine.get(row.slug),
                **status(record),
                "tracking": {
                    "status": saved.status,
                    "notes": saved.notes,
                    "checklist": saved.checklist or {},
                    "updated_at": saved.updated_at.isoformat(),
                },
            }
        )
    return out


@router.put("/{slug}/track")
def track(
    slug: str,
    body: TrackInput,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    limit(request, "tracker", 60, user.id)
    row = _row(db, slug)
    _one_at_a_time(db, user.id)
    saved = db.scalar(
        select(DiscoveryTracking).where(
            DiscoveryTracking.user_id == user.id, DiscoveryTracking.discovery_id == row.id
        )
    )
    if not saved:
        saved = DiscoveryTracking(user_id=user.id, discovery_id=row.id)
        db.add(saved)
    saved.status, saved.notes, saved.checklist = body.status, body.notes, body.checklist
    saved.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": saved.status, "notes": saved.notes, "checklist": saved.checklist}


@router.delete("/{slug}/track", status_code=204)
def untrack(slug: str, user=Depends(current_user), db: Session = Depends(get_db)):
    row = _row(db, slug)
    saved = db.scalar(
        select(DiscoveryTracking).where(
            DiscoveryTracking.user_id == user.id, DiscoveryTracking.discovery_id == row.id
        )
    )
    if saved:
        db.delete(saved)
        db.commit()


__all__ = ["router", "tracking_rows"]
