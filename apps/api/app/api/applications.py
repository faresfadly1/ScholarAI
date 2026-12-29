"""Everything a student is applying to, as one light list for Home and My Applications.

A scholarship can be saved from the catalogue, copied for an eligibility check, or imported from a
link or file. The student sees one application, so these records are joined here. Stored analysis
snapshots and results are large; only the few fields the list shows are read from the database.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.discovery import tracking_rows
from app.auth.security import current_user
from app.db.session import get_db
from app.discovery import store
from app.genai import catalog as catalog_service
from app.models.entities import Analysis, Document, RoadmapTask, Scholarship
from app.models.knowledge import CatalogScholarship, SavedScholarship

router = APIRouter(prefix="/api/applications", tags=["My applications"])
STAGES = ("Interested", "Preparing", "Submitted", "Interview", "Result", "Not applying")


def _own_status(deadline: str | None) -> dict:
    """Status of an imported scholarship: only its deadline is known, never that it is open."""
    try:
        day = date.fromisoformat((deadline or "")[:10])
    except ValueError:
        return {"status": "Unknown", "label": "Deadline not stated", "days_left": None}
    left = (day - date.today()).days
    if left < 0:
        return {"status": "Closed", "label": f"Closed {day:%-d %b %Y}", "days_left": None}
    return {"status": "Unknown", "label": f"Deadline {day:%-d %b %Y}", "days_left": left}


def _analyses(db, user_id: str) -> dict[str, dict]:
    """Newest check of each scholarship, with the list of its earlier versions."""
    r = Analysis.result
    rows = db.execute(
        select(
            Analysis.id,
            Analysis.scholarship_id,
            Analysis.status,
            Analysis.version,
            Analysis.created_at,
            r["fit"].label("fit"),
            r["overall_score"].label("overall_score"),
            r["eligibility"].label("eligibility"),
            r["eligibility_status"].label("eligibility_status"),
            r["critical_gaps"].label("critical_gaps"),
            r["documents_complete"].label("documents_complete"),
            r["documents_required"].label("documents_required"),
        )
        .where(Analysis.user_id == user_id)
        .order_by(Analysis.created_at.desc())
    )
    newest: dict[str, dict] = {}
    for row in rows:
        entry = dict(row._mapping)
        key = entry.pop("scholarship_id")
        version = {k: entry[k] for k in ("id", "version", "created_at", "status")}
        if key in newest:
            newest[key]["history"].append(version)
            continue
        if entry["fit"]:
            entry["fit"] = {
                k: entry["fit"].get(k) for k in ("status", "value", "range", "coverage")
            }
        newest[key] = {**entry, "history": [version]}
    return newest


@router.get("")
def applications(user=Depends(current_user), db: Session = Depends(get_db)):
    analyses = _analyses(db, user.id)
    own = {
        s.id: s
        for s in db.scalars(
            select(Scholarship).where(Scholarship.user_id == user.id, Scholarship.active.is_(True))
        )
    }
    items = []

    for tracked in tracking_rows(db, user.id):
        mine = own.pop(tracked["scholarship_id"], None) if tracked["scholarship_id"] else None
        items.append(
            {
                "key": f"discovery:{tracked['slug']}",
                "kind": "discovery",
                "slug": tracked["slug"],
                "name": tracked["name"],
                "provider": tracked["provider"],
                "deadline": tracked["application_deadline"],
                "status": tracked["status"],
                "label": tracked["label"],
                "days_left": tracked["days_left"],
                "official_url": tracked["official_url"],
                "href": f"/discover/{tracked['slug']}",
                "stage": tracked["tracking"]["status"],
                "notes": tracked["tracking"]["notes"],
                "checklist": tracked["tracking"]["checklist"],
                "scholarship": mine,
            }
        )

    for saved, s in db.execute(
        select(SavedScholarship, CatalogScholarship)
        .join(CatalogScholarship, CatalogScholarship.id == SavedScholarship.scholarship_id)
        .where(SavedScholarship.user_id == user.id)
    ):
        state = catalog_service.cycle_status(s)
        items.append(
            {
                "key": f"catalog:{s.slug}",
                "kind": "catalog",
                "slug": s.slug,
                "name": s.name,
                "provider": s.provider,
                "deadline": s.application_deadline.isoformat() if s.application_deadline else None,
                "status": state["status"],
                "label": state["label"],
                "days_left": state.get("days_left"),
                "official_url": s.official_url,
                "href": f"/discover/{s.slug}",
                "stage": saved.status,
                "notes": saved.notes,
                "checklist": saved.checklist or {},
                "scholarship": None,
            }
        )

    for s in own.values():
        data = s.data or {}
        slug = data.get("discovery_slug")
        row = store.by_slug(db, slug) if slug else None
        if row:
            state = store.public(store.record_of(row))
            deadline = state["deadline"]
        else:
            deadline = data.get("deadline")
            state = _own_status(deadline)
        items.append(
            {
                "key": f"own:{s.id}",
                "kind": "own",
                "slug": slug if row else None,
                "name": s.name,
                "provider": data.get("university") or None,
                "deadline": deadline,
                "status": state["status"],
                "label": state["label"],
                "days_left": state["days_left"],
                "official_url": data.get("official_url") or s.source_url,
                "href": f"/discover/{slug}" if row else f"/scholarships/{s.id}",
                "stage": data.get("stage"),
                "notes": "",
                "checklist": {},
                "scholarship": s,
            }
        )

    # Tasks belong to one version of a check; only those of the newest version are current.
    current = {a["id"]: sid for sid, a in analyses.items()}
    open_tasks: dict[str, int] = {}
    tasks = []
    for task in db.scalars(
        select(RoadmapTask).where(RoadmapTask.user_id == user.id, RoadmapTask.status != "Completed")
    ):
        if task.analysis_id not in current:
            continue
        open_tasks[task.analysis_id] = open_tasks.get(task.analysis_id, 0) + 1
        tasks.append(task)

    names = {}
    for item in items:
        mine = item.pop("scholarship")
        check = analyses.get(mine.id) if mine else None
        item["scholarship_id"] = mine.id if mine else None
        item["reading"] = mine.status if mine else None
        item["analysis"] = check
        item["open_tasks"] = open_tasks.get(check["id"], 0) if check else 0
        if check and item["stage"] != "Not applying":
            names[check["id"]] = item["name"]

    def by_deadline(item):
        upcoming = item["days_left"] is not None and item["status"] != "Closed"
        rank = 0 if upcoming else 1 if item["status"] != "Closed" else 2
        return (rank, item["deadline"] or "9999", item["name"])

    items.sort(key=by_deadline)
    tasks = sorted(
        (t for t in tasks if t.analysis_id in names),
        key=lambda t: -(t.data.get("priority_score") or 0),
    )
    documents = db.execute(
        select(Document.document_type, Document.status).where(Document.user_id == user.id)
    ).all()
    return {
        "items": items,
        "stages": STAGES,
        "tasks": [
            {
                "id": t.id,
                "analysis_id": t.analysis_id,
                "title": t.data.get("title"),
                "priority": t.data.get("priority"),
                "scholarship": names[t.analysis_id],
            }
            for t in tasks[:5]
        ],
        "documents": {
            "total": len(documents),
            "cv": next(
                (
                    state
                    for state in ("Processed", "Processing", "Failed")
                    if ("CV", state) in {(d.document_type, d.status) for d in documents}
                ),
                None,
            ),
        },
    }
