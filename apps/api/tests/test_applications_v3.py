"""3.0: one light list for Home and My Applications, and programme/scholarship separation."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.db.session import SessionLocal
from app.discovery import store
from app.models.discovery import DiscoveryScholarship
from app.models.entities import Analysis, RoadmapTask, Scholarship, User

SOON = date.today() + timedelta(days=20)


def catalog(db, slug, source="official", funding="full", deadline=SOON, declared="Open"):
    row = DiscoveryScholarship(
        slug=slug,
        dedupe_key=slug,
        source_key=source,
        name=slug.replace("-", " ").title(),
        deadline=deadline,
        last_verified=date.today(),
        data={
            "countries": ["DE"],
            "universities": ["Test University"],
            "degree_levels": ["master"],
            "fields": [],
            "duration_months": [],
            "funding_type": funding,
            "provider": "Provider",
            "official_url": "https://example.org/x",
            "declared_status": declared,
            "eligibility": [],
        },
    )
    db.add(row)
    db.commit()
    store.clear_cache()
    return row.id


def own(db, user_id, name="Own Award", **data):
    item = Scholarship(
        user_id=user_id, name=name, source_text="x", status="Ready", data={"country": "DE", **data}
    )
    db.add(item)
    db.commit()
    return item.id


def analysis(db, user_id, scholarship_id, version=1, value=71.0, at=None):
    item = Analysis(
        user_id=user_id,
        scholarship_id=scholarship_id,
        status="Completed",
        version=version,
        snapshot={"scholarship": {"name": "x"}, "profile": {"full_name": "PRIVATE"}},
        result={
            "eligibility": "Potentially eligible",
            "eligibility_status": "missing_evidence",
            "critical_gaps": 0,
            "documents_complete": 1,
            "documents_required": 3,
            "fit": {
                "status": "provisional",
                "value": value,
                "range": {"min": 40, "max": 90},
                "coverage": 60,
                "decided": 3,
                "applicable": 5,
            },
            "evaluations": [{"big": "x" * 50}],
        },
        created_at=at or datetime.now(timezone.utc),
    )
    db.add(item)
    db.commit()
    return item.id


def me(db):
    return db.scalar(select(User).where(User.email == "student@example.com")).id


def test_saved_and_analysed_scholarship_is_one_row(signed_in):
    with SessionLocal() as db:
        catalog(db, "funded-award")
        uid = me(db)
        sid = own(db, uid, "Funded Award", discovery_slug="funded-award", deadline=SOON.isoformat())
        analysis(db, uid, sid, 1, 50.0, datetime.now(timezone.utc) - timedelta(days=2))
        latest = analysis(db, uid, sid, 2, 71.0)
        db.add(
            RoadmapTask(
                user_id=uid,
                analysis_id=latest,
                data={"title": "Get a letter", "priority": "High", "priority_score": 80},
            )
        )
        db.commit()
    assert (
        signed_in.put("/api/discovery/funded-award/track", json={"status": "Preparing"}).status_code
        == 200
    )
    body = signed_in.get("/api/applications").json()
    assert len(body["items"]) == 1
    row = body["items"][0]
    assert row["href"] == "/discover/funded-award"
    assert row["stage"] == "Preparing"
    assert row["days_left"] == 20
    assert row["analysis"]["id"] == latest and [
        h["version"] for h in row["analysis"]["history"]
    ] == [2, 1]
    assert row["analysis"]["fit"]["value"] == 71.0
    assert row["open_tasks"] == 1
    assert [t["title"] for t in body["tasks"]] == ["Get a letter"]
    # The list must stay light and must not carry the stored personal snapshot.
    assert "evaluations" not in str(body) and "PRIVATE" not in str(body)


def test_tasks_of_older_versions_are_not_repeated(signed_in):
    with SessionLocal() as db:
        uid = me(db)
        sid = own(db, uid)
        old = analysis(db, uid, sid, 1, at=datetime.now(timezone.utc) - timedelta(days=1))
        new = analysis(db, uid, sid, 2)
        for a in (old, new):
            db.add(
                RoadmapTask(user_id=uid, analysis_id=a, data={"title": "Same", "priority": "High"})
            )
        db.commit()
    assert len(signed_in.get("/api/applications").json()["tasks"]) == 1


def test_imported_scholarship_keeps_a_stage(signed_in):
    with SessionLocal() as db:
        sid = own(db, me(db), deadline="2020-01-01")
    row = signed_in.get("/api/applications").json()["items"][0]
    assert row["stage"] is None and row["href"] == f"/scholarships/{sid}"
    assert row["status"] == "Closed", "a past deadline is never shown as open"
    before = signed_in.get(f"/api/scholarships/{sid}").json()["version"]
    assert signed_in.put(f"/api/scholarships/{sid}", json={"stage": "Submitted"}).status_code == 200
    assert signed_in.get("/api/applications").json()["items"][0]["stage"] == "Submitted"
    after = signed_in.get(f"/api/scholarships/{sid}").json()
    assert after["version"] == before and after["data"]["country"] == "DE"
    assert signed_in.put(f"/api/scholarships/{sid}", json={"stage": "Won"}).status_code == 422


def test_list_is_private(signed_in, client):
    with SessionLocal() as db:
        other = User(name="Other", email="other@example.com", password_hash="x")
        db.add(other)
        db.commit()
        own(db, other.id, "Not mine")
    assert signed_in.get("/api/applications").json()["items"] == []


def test_programmes_are_separated_from_scholarships(signed_in):
    with SessionLocal() as db:
        catalog(db, "joint-master", source="erasmus_mundus", funding="unknown")
        catalog(db, "real-award", funding="full")
        catalog(db, "unclear-award", funding="unknown", deadline=SOON - timedelta(days=5))
    both = signed_in.get("/api/discovery").json()
    kinds = {i["slug"]: i["kind"] for i in both["items"]}
    assert kinds == {
        "joint-master": "programme",
        "real-award": "scholarship",
        "unclear-award": "scholarship",
    }
    only = signed_in.get("/api/discovery?kind=scholarship").json()
    # Confirmed funding comes first among equally available calls.
    assert [i["slug"] for i in only["items"]] == ["real-award", "unclear-award"]
    assert {f["value"]: f["count"] for f in only["facets"]["kind"]} == {
        "scholarship": 2,
        "programme": 1,
    }
