"""Scholarship discovery: catalog rules, status by date, search and filters, add, track, refresh."""

import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.discovery import refresh, snapshot, store
from app.discovery.countries import COUNTRIES
from app.discovery.records import dedupe_key, status, validate
from app.models.discovery import DiscoveryScholarship, DiscoverySource
from app.models.entities import Scholarship

TODAY = date(2026, 12, 22)


def record(**changes):
    base = {
        "slug": "example",
        "source_key": "official",
        "name": "Example Scholarship",
        "provider": "Example University",
        "official_url": "https://example.edu/scholarship",
        "countries": ["DE"],
        "universities": ["Example University"],
        "degree_levels": ["master"],
        "fields": ["computing"],
        "duration_months": [24],
        "cycle": "2027/28",
        "funding_type": "unknown",
        "opens": None,
        "deadline": None,
        "declared_status": "Unknown",
        "eligibility": [],
        "evidence": [],
        "last_verified": TODAY.isoformat(),
    }
    dates = {
        k: [{"supports": k, "quote": f"{k} {changes[k]}", "url": base["official_url"]}]
        for k in ("opens", "deadline")
        if changes.get(k)
    }
    quotes = [e for v in dates.values() for e in v]
    if changes.get("declared_status", "Unknown") != "Unknown":
        quotes.append({"supports": "status", "quote": "status", "url": base["official_url"]})
    if changes.get("funding_type", "unknown") != "unknown":
        quotes.append({"supports": "funding", "quote": "funding", "url": base["official_url"]})
    return {**base, "evidence": quotes, **changes}


def fill(*records):
    with SessionLocal() as db:
        snapshot.load(db, {"version": "test", "items": list(records)})
    store.clear_cache()


@pytest.fixture
def catalog():
    fill(
        record(
            slug="open-master",
            name="Open Master Grant",
            opens="2026-11-01",
            deadline="2027-03-01",
            funding_type="full",
        ),
        record(
            slug="closed-phd",
            name="Closed Doctoral Award",
            official_url="https://closed.example.org/phd",
            countries=["TR"],
            universities=["Boğaziçi University"],
            degree_levels=["doctoral"],
            fields=["law"],
            duration_months=[36],
            deadline="2026-12-01",
            funding_type="partial",
        ),
        record(
            slug="upcoming",
            name="Upcoming Bachelor Scholarship",
            official_url="https://up.example.com/",
            countries=["KR", "DE"],
            universities=[],
            degree_levels=["bachelor"],
            fields=["arts"],
            duration_months=[],
            cycle="2028/29",
            opens="2027-02-01",
            deadline="2027-02-20",
        ),
        record(
            slug="unknown",
            name="Unknown Dates Scholarship",
            official_url="https://unknown.example.net/",
            countries=[],
            fields=[],
        ),
    )


def search(**kw):
    with SessionLocal() as db:
        return store.search(db, today=TODAY, **kw)


def slugs(**kw):
    return {i["slug"] for i in search(**kw)["items"]}


# ------------------------------------------------------------------------------- the real snapshot
@pytest.fixture(scope="module")
def bundled():
    return json.loads(snapshot.PATH.read_text(encoding="utf-8"))


def test_bundled_snapshot_is_valid_sourced_and_free_of_duplicates(bundled):
    items = bundled["items"]
    assert len(items) >= 200
    for item in items:
        validate(item)
        assert set(item.get("countries", [])) <= set(COUNTRIES), item["slug"]
        for proof in item.get("evidence", []):
            assert proof["quote"].strip() and proof["url"].startswith("http")
        for rule in item.get("eligibility", []):
            assert rule["text"].strip() and rule["url"].startswith("http")
    assert max(Counter(i["slug"] for i in items).values()) == 1
    keys = Counter(
        i.get("dedupe_hint", "") + dedupe_key(i["name"], i["official_url"]) for i in items
    )
    assert max(keys.values()) == 1
    assert snapshot.bundled_version() == bundled["version"]


def test_no_bundled_scholarship_is_ever_shown_open_after_its_deadline(bundled):
    for item in bundled["items"]:
        for day in range(0, 500, 7):
            today = TODAY + timedelta(days=day)
            state = status(item, today)
            if item.get("deadline") and today.isoformat() > item["deadline"]:
                assert state["status"] == "Closed", item["slug"]
            if state["status"] == "Open" and not item.get("deadline"):
                assert day <= 21, f"{item['slug']} stays open without a deadline or a new check"


def test_discovery_data_is_separate_from_the_frozen_academic_data(bundled):
    from app.genai import catalog as academic

    slugs_in_catalog = {
        s["slug"]
        for s in __import__("yaml").safe_load(
            (academic.API_ROOT / "knowledge" / "catalog.yaml").read_text()
        )["scholarships"]
    }
    assert not slugs_in_catalog & {i["slug"] for i in bundled["items"]}


# ------------------------------------------------------------------------------------------ status
@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"opens": "2026-11-01", "deadline": "2027-01-15"}, "Open"),
        ({"opens": "2026-12-22", "deadline": "2026-12-22"}, "Open"),
        ({"opens": "2026-11-01", "deadline": "2026-12-21"}, "Closed"),
        ({"opens": "2027-01-10", "deadline": "2027-02-20"}, "Upcoming"),
        ({"opens": "2027-01-10"}, "Upcoming"),
        ({"deadline": "2027-01-15"}, "Unknown"),
        ({"deadline": "2027-01-15", "declared_status": "Open"}, "Open"),
        ({"deadline": "2026-12-01", "declared_status": "Open"}, "Closed"),
        ({"declared_status": "Open"}, "Open"),
        ({"declared_status": "Open", "last_verified": "2026-11-01"}, "Unknown"),
        ({"declared_status": "Closed"}, "Closed"),
        ({"declared_status": "Upcoming"}, "Upcoming"),
        ({}, "Unknown"),
    ],
)
def test_status_follows_dates_and_never_guesses(changes, expected):
    assert status(record(**changes), TODAY)["status"] == expected


@pytest.mark.parametrize(
    "broken",
    [
        {"deadline": "2027-01-15", "evidence": []},
        {"opens": "2027-01-15", "evidence": []},
        {"declared_status": "Open", "evidence": []},
        {"funding_type": "full", "evidence": []},
        {"opens": "2027-02-01", "deadline": "2027-01-01"},
        {"official_url": "javascript:alert(1)"},
        {"provider": ""},
        {"degree_levels": ["diploma"]},
        {"fields": ["astrology"]},
        {"source_key": "somewhere"},
    ],
)
def test_records_without_a_source_or_with_impossible_values_are_rejected(broken):
    with pytest.raises(ValueError):
        validate(record(**broken))


def test_the_same_scholarship_written_differently_is_one_scholarship():
    a = dedupe_key("Erasmus Mundus Joint Master in Data Science", "https://www.ds.eu/")
    assert a == dedupe_key("Data science - European Master", "http://ds.eu/apply")
    assert a != dedupe_key("Joint Master in Marine Biology", "https://www.ds.eu/")


# ------------------------------------------------------------------------------ search and filters
def test_keyword_search_ignores_case_accents_and_word_order(catalog):
    assert slugs(q="GRANT master") == {"open-master"}
    assert slugs(q="bogazici") == {"closed-phd"}
    assert slugs(q="türkiye") == slugs(q="turkiye") == {"closed-phd"}
    assert slugs(q="korea arts") == {"upcoming"}
    assert slugs(q="nothing like this") == set()


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"country": ["TR"]}, {"closed-phd"}),
        ({"country": ["TR", "KR"]}, {"closed-phd", "upcoming"}),
        ({"university": ["Boğaziçi University"]}, {"closed-phd"}),
        ({"field": ["law", "arts"]}, {"closed-phd", "upcoming"}),
        ({"level": ["bachelor"]}, {"upcoming"}),
        ({"level": ["doctoral"], "country": ["DE"]}, set()),
        ({"duration": ["36"]}, {"closed-phd"}),
        ({"funding": ["full"]}, {"open-master"}),
        ({"funding": ["unknown"]}, {"upcoming", "unknown"}),
        ({"year": ["2028/29"]}, {"upcoming"}),
        ({"status": ["Open"]}, {"open-master"}),
        ({"status": ["Upcoming"]}, {"upcoming"}),
        ({"status": ["Closed"]}, {"closed-phd"}),
        ({"status": ["Unknown"]}, {"unknown"}),
        ({"status": ["Nonsense"]}, set()),
    ],
)
def test_filters(catalog, filters, expected):
    assert slugs(filters=filters) == expected


def test_deadline_range_leaves_out_scholarships_without_a_deadline(catalog):
    assert slugs(deadline_from=TODAY) == {"open-master", "upcoming"}
    assert slugs(deadline_from=TODAY, deadline_to=date(2027, 2, 25)) == {"upcoming"}


def test_facet_counts_match_what_choosing_the_value_returns(catalog):
    first = search(filters={"country": ["DE"]})
    for name, options in first["facets"].items():
        for option in options:
            chosen = {"country": ["DE"], name: [option["value"]]}
            assert search(filters=chosen)["total"] == option["count"], (name, option)


def test_sorting_and_pagination(catalog):
    by_deadline = [i["slug"] for i in search(sort="deadline")["items"]]
    assert by_deadline == ["upcoming", "open-master", "unknown", "closed-phd"]
    assert [i["name"] for i in search(sort="name")["items"]] == sorted(
        i["name"] for i in search()["items"]
    )
    assert [i["status"] for i in search()["items"]][0] == "Open"
    pages = [search(page=n, page_size=3) for n in (1, 2, 99)]
    assert [len(p["items"]) for p in pages] == [3, 1, 1]
    assert pages[2]["page"] == 2 and pages[0]["pages"] == 2


def test_missing_values_stay_visible_as_missing(catalog):
    item = next(i for i in search()["items"] if i["slug"] == "unknown")
    assert item["deadline"] is None and item["funding_type"] == "unknown"
    assert item["label"].startswith("Not available")


# --------------------------------------------------------------------------------------------- API
def test_search_needs_an_account_and_validates_input(client, catalog):
    assert client.get("/api/discovery").status_code == 401
    client.post(
        "/api/auth/register",
        json={"name": "A", "email": "a@example.com", "password": "StrongPassword!2027"},
    )
    assert client.get("/api/discovery?sort=random").status_code == 422
    assert client.get("/api/discovery?page=0").status_code == 422
    assert client.get("/api/discovery?page_size=5000").status_code == 422
    assert client.get("/api/discovery?deadline_from=tomorrow").status_code == 422
    swapped = "/api/discovery?deadline_from=2027-02-01&deadline_to=2027-01-01"
    assert client.get(swapped).status_code == 422
    body = client.get("/api/discovery?country=TR&country=KR&q=e").json()
    assert body["total"] == 2 and body["catalog_total"] == 4
    assert client.get("/api/discovery?q='; DROP TABLE users;--").json()["total"] == 0
    assert client.get("/api/discovery/nope").status_code == 404
    assert client.get("/api/discovery/open-master").json()["source"]["url"].startswith("https://")


def test_add_creates_one_private_copy_and_uses_quotes_when_the_page_is_unavailable(
    signed_in, monkeypatch
):
    from app.services.url_fetcher import FetchError
    from app.tasks import pipeline

    def offline(url):
        raise FetchError("The website did not answer in time.")

    monkeypatch.setattr(pipeline, "fetch_public_source", offline)
    fill(
        record(
            deadline="2027-03-01",
            eligibility=[
                {
                    "text": "Applicants must hold a Bachelor's degree in Computer Science.",
                    "url": "https://example.edu/rules",
                },
                {
                    "text": "IELTS score of at least 6.5 is required.",
                    "url": "https://example.edu/rules",
                },
            ],
        )
    )
    first = signed_in.post("/api/discovery/example/add")
    assert first.status_code == 202, first.text
    again = signed_in.post("/api/discovery/example/add").json()
    assert again["already_added"] and again["id"] == first.json()["id"]
    detail = signed_in.get(f"/api/scholarships/{first.json()['id']}").json()
    assert detail["status"] == "Ready", detail["error"]
    assert detail["data"]["deadline"] == "2027-03-01"
    quoted = [r["data"] for r in detail["requirements"]]
    assert {"language", "degree"} <= {r["category"] for r in quoted}
    assert all(r["source_url"] == "https://example.edu/rules" for r in quoted)
    failed = [s for s in detail["data"]["extraction"]["sources"] if s["status"] != "ok"]
    assert failed, "the unreachable official page must stay visible"
    assert signed_in.get("/api/discovery").json()["items"][0]["scholarship_id"] == detail["id"]
    # Another student sees neither the copy nor its id.
    signed_in.post("/api/auth/logout")
    other = signed_in.post(
        "/api/auth/register",
        json={"name": "B", "email": "b@example.com", "password": "StrongPassword!2027"},
    )
    signed_in.headers["x-csrf-token"] = other.json()["csrf_token"]
    assert signed_in.get("/api/discovery").json()["items"][0]["scholarship_id"] is None
    assert signed_in.get(f"/api/scholarships/{detail['id']}").status_code == 404


def test_the_live_page_wins_over_stored_quotes(signed_in, monkeypatch):
    from app.tasks import pipeline

    page = (
        "## Eligibility requirements\n- Applicants must hold a Bachelor's degree.\n"
        "- A TOEFL score of at least 90 is required."
    )
    monkeypatch.setattr(
        pipeline,
        "fetch_public_source",
        lambda url: {"text": page, "title": "Live", "final_url": url, "links": [], "kind": "html"},
    )
    fill(record(eligibility=[{"text": "Old quote: IELTS 9.0 required.", "url": "https://e.edu/"}]))
    item = signed_in.post("/api/discovery/example/add").json()
    detail = signed_in.get(f"/api/scholarships/{item['id']}").json()
    assert detail["status"] == "Ready"
    assert "Old quote" not in json.dumps(detail["requirements"])
    assert detail["requirements"]


def test_a_quote_the_page_still_contains_is_added_when_the_rules_missed_it(signed_in, monkeypatch):
    from app.tasks import pipeline

    quote = "Be a national of a World Bank member developing country;"
    page = (
        f"## Who we are\n{quote}\n## Eligibility requirements\n"
        "- Applicants must hold a Bachelor's degree.\n- lastname-firstname-letter.pdf\n"
        "- What is your main motivation to apply for this programme?"
    )
    monkeypatch.setattr(
        pipeline,
        "fetch_public_source",
        lambda url: {"text": page, "title": "Live", "final_url": url, "links": [], "kind": "html"},
    )
    quotes = [quote, "Applicants must hold a Bachelor's degree.", "Be under 30 (old rule)."]
    fill(record(eligibility=[{"text": q, "url": "https://example.edu/rules"} for q in quotes]))
    item = signed_in.post("/api/discovery/example/add").json()
    detail = signed_in.get(f"/api/scholarships/{item['id']}").json()
    found = [r["data"]["source_text"] for r in detail["requirements"]]
    assert any(quote.rstrip(";") in text for text in found)
    assert sum("Bachelor" in text for text in found) == 1, "nothing is listed twice"
    listed = json.dumps(found)
    assert "old rule" not in listed and ".pdf" not in listed and "motivation" not in listed


def test_tracker_saves_moves_exports_and_removes_a_found_scholarship(signed_in, catalog):
    assert signed_in.put("/api/discovery/open-master/track", json={}).status_code == 200
    moved = signed_in.put("/api/discovery/open-master/track", json={"status": "Preparing"})
    assert moved.json()["status"] == "Preparing"
    assert (
        signed_in.put("/api/discovery/open-master/track", json={"status": "Winning"}).status_code
        == 422
    )
    items = signed_in.get("/api/tracker").json()["items"]
    assert [(i["slug"], i["kind"], i["tracking"]["status"]) for i in items] == [
        ("open-master", "discovery", "Preparing")
    ]
    assert len(signed_in.get("/api/account/export").json()["discovery_tracking"]) == 1
    assert signed_in.delete("/api/discovery/open-master/track").status_code == 204
    assert signed_in.get("/api/tracker").json()["items"] == []


def test_deleting_the_account_removes_its_tracking(signed_in, catalog):
    from app.models.discovery import DiscoveryTracking

    signed_in.put("/api/discovery/open-master/track", json={})
    assert signed_in.delete("/api/account").status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(DiscoveryTracking.id)) is None
        assert db.scalar(select(DiscoveryScholarship.id)) is not None


# ---------------------------------------------------------------------------- snapshot and refresh
def test_snapshot_reload_keeps_newer_checks_and_hides_dropped_rows():
    fill(record(slug="a", deadline="2027-01-15"), record(slug="b", official_url="https://b.org/"))
    with SessionLocal() as db:
        a = store.by_slug(db, "a")
        a.last_verified = date(2027, 1, 2)
        db.commit()
        snapshot.load(db, {"version": "2", "items": [record(slug="a", deadline="2027-02-01")]})
        assert store.by_slug(db, "a").deadline == date(2027, 1, 15)
        assert store.by_slug(db, "b").active is False
        assert (
            db.scalar(select(DiscoverySource.version).where(DiscoverySource.key == "snapshot"))
            == "2"
        )


def test_recheck_confirms_drops_or_leaves_alone():
    item = record(opens="2026-11-01", deadline="2027-03-01", funding_type="full")
    page = "Welcome. opens 2026-11-01 – deadline 2027-03-01. funding"
    later = date(2027, 1, 5)
    same, outcome = refresh.recheck(item, lambda url: page, later)
    assert outcome == "verified" and same["last_verified"] == "2027-01-05"
    changed, outcome = refresh.recheck(item, lambda url: "New dates soon. funding", later)
    assert outcome == "changed"
    assert changed["deadline"] is None and changed["opens"] is None
    assert changed["funding_type"] == "full" and changed["change_note"]
    assert status(validate(changed), later)["status"] == "Unknown"

    def unreachable(url):
        raise ValueError("no answer")

    kept, outcome = refresh.recheck(item, unreachable, later)
    assert outcome == "unreadable" and kept == item


def test_erasmus_list_refresh_adds_and_hides_but_never_on_a_half_read_list(monkeypatch):
    from app.discovery.records import dedupe_key

    # Its own page says that it offers no scholarship, so being listed is not enough.
    monkeypatch.setattr(
        refresh, "excluded_keys", lambda: {dedupe_key("Self Funded", "https://self.eu/")}
    )

    def card(name, url, project):
        return (
            f'<article class="ecl-card"><a data-ecl-title-link href="{url}">{name}</a>'
            f'<a href="https://erasmus-plus.ec.europa.eu/projects/search/details/{project}">p</a>'
            "</article>"
        )

    both = card("Alpha", "https://alpha.eu/", 1) + card("Beta", "https://beta.eu/", 2)
    pages = {0: both + card("Gamma", "https://gamma.eu/", 3)}
    pages[0] += card("Self Funded", "https://self.eu/", 5)

    def html(url):
        return pages.get(int(url.rsplit("=", 1)[1]), "")

    rows = [("alpha", "1"), ("beta", "2"), ("delta", "4")]
    fill(
        *(
            record(
                slug=slug,
                name=slug.title(),
                source_key="erasmus_mundus",
                official_url=f"https://{slug}.eu/",
                project_id=project,
            )
            for slug, project in rows
        )
    )
    with SessionLocal() as db:
        assert refresh.refresh_emjm(db, TODAY, html) == "4 listed, 1 added, 1 no longer listed"
        assert store.by_slug(db, "delta").active is False
        assert store.by_slug(db, "emjm-self-funded") is None
        new = store.by_slug(db, "emjm-gamma")
        assert new.active and new.deadline is None and new.data["funding_type"] == "unknown"
        pages[0] = card("Alpha", "https://alpha.eu/", 1)
        with pytest.raises(ValueError, match="only 1 programmes"):
            refresh.refresh_emjm(db, TODAY, html)
        db.rollback()
        assert store.by_slug(db, "beta").active


EURAXESS_PAGE = """## Details
Deadline
28 February 2027
Research Field
Computer science
Career Stage
First Stage Researcher (R1) (Up to the point of PhD)
## About
We offer a studentship."""


def test_euraxess_entry_is_not_called_open_when_applications_start_later():
    href, name = "/jobs/funding/phd-x", "PhD Studentship in X"
    posted = date(2026, 12, 18)
    ready = refresh.euraxess_record(href, name, EURAXESS_PAGE, posted, TODAY)
    assert status(ready, TODAY)["status"] == "Open"
    assert ready["deadline"] == "2027-02-28" and ready["fields"] == ["computing"]
    later = (
        EURAXESS_PAGE + "\nApplications open on January 4, 2027, and close on February 28, 2027."
    )
    waiting = refresh.euraxess_record(href, name, later, posted, TODAY)
    assert status(waiting, TODAY)["status"] == "Unknown"
    assert "January 4" in waiting["deadline_note"]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Postdoctoral Fellowship in X", EURAXESS_PAGE),
        ("PhD Studentship", EURAXESS_PAGE.replace("28 February 2027", "Rolling submissions")),
        ("PhD Studentship", EURAXESS_PAGE.replace("28 February 2027", "7 February 2025")),
        ("PhD Studentship", EURAXESS_PAGE.replace("(R1)", "(R4)")),
    ],
)
def test_euraxess_skips_what_is_not_a_current_dated_student_scholarship(name, text):
    assert refresh.euraxess_record("/jobs/funding/x", name, text, None, TODAY) is None


def test_euraxess_list_reads_the_organisation_and_ignores_reposting_companies(monkeypatch):
    def card(org, name, href):
        return (
            f"<article><span>{org}</span><span>Posted on: 18 December 2026</span>"
            f'<h3><a href="/jobs/funding/{href}">{name}</a></h3></article>'
        )

    listing = card("University of X", "PhD Scholarship in X", "x") + card(
        "Scientify Research Solutions AB", "PhD Scholarship in Y", "y"
    )
    item = refresh.parse_euraxess_list(listing)[0]
    assert item["organisation"] == "University of X" and item["posted"] == date(2026, 12, 18)
    monkeypatch.setattr(refresh, "DETAIL_PAUSE", 0)
    detail = "".join(f"<p>{line}</p>" for line in EURAXESS_PAGE.splitlines())

    def html(url):
        if "search?page=" in url:
            return listing if url.endswith("=0") else ""
        assert url.endswith("/x"), "only the official posting may be opened"
        return f"<main>{detail}</main>"

    with SessionLocal() as db:
        assert refresh.refresh_euraxess(db, TODAY, html) == "2 listed, 1 added"
        row = store.by_slug(db, "euraxess-x")
        assert row.data["provider"] == "University of X" and row.deadline == date(2027, 2, 28)


def test_refresh_starts_once_and_then_waits(client, monkeypatch):
    from app.api import discovery

    started = []
    monkeypatch.setattr(discovery.refresh, "start", lambda *a: started.append(a))
    assert client.post("/api/discovery/refresh").json() == {"started": True}
    assert client.post("/api/discovery/refresh").json()["started"] is False
    assert len(started) == 1
    with SessionLocal() as db:
        row = db.scalar(select(DiscoverySource).where(DiscoverySource.key == refresh.RUN_KEY))
        row.last_run_at = datetime.now(timezone.utc) - timedelta(hours=21)
        db.commit()
    assert client.post("/api/discovery/refresh").json() == {"started": True}


def test_one_unavailable_source_does_not_stop_the_refresh(monkeypatch):
    fill(record(deadline="2027-03-01"))
    monkeypatch.setattr(refresh, "_read", lambda url: "deadline 2027-03-01")
    monkeypatch.setattr(refresh, "PAUSE", 0)

    def fails(db, today):
        raise ValueError("The website refused automated access (HTTP 429).")

    monkeypatch.setattr(refresh, "refresh_emjm", fails)
    monkeypatch.setattr(refresh, "refresh_euraxess", lambda db, today: "0 listed, 0 added")
    report = refresh.run(SessionLocal)
    assert "429" in report["erasmus_mundus"] and report["euraxess"] == "0 listed, 0 added"
    with SessionLocal() as db:
        state = {s["key"]: s["status"] for s in store.sources(db)}
        assert state["erasmus_mundus"] == "unavailable" and state["euraxess"] == "ok"


def test_adding_does_not_touch_the_catalog_row(signed_in, catalog, monkeypatch):
    from app.tasks import pipeline

    monkeypatch.setattr(
        pipeline,
        "fetch_public_source",
        lambda url: {"text": "GPA of at least 3.0 required.", "final_url": url, "links": []},
    )
    with SessionLocal() as db:
        before = store.record_of(store.by_slug(db, "open-master"))
    signed_in.post("/api/discovery/open-master/add")
    with SessionLocal() as db:
        assert store.record_of(store.by_slug(db, "open-master")) == before
        assert db.scalar(select(Scholarship.name)) == "Open Master Grant"


def test_dual_stack_site_is_read_over_ipv4_first_and_every_address_is_tried(monkeypatch):
    """The free API host has no IPv6 route. A site with both kinds of address must still be read,
    and an unreachable address must never surface as an unexplained failure."""

    from app.services import url_fetcher

    def resolve(*_a, **_k):
        ips = ("2001:41d0:301:8::28", "51.255.135.35", "51.255.135.36")
        return [(0, 0, 0, "", (ip, 443)) for ip in ips]

    tried = []

    def connect(address, timeout=None):
        tried.append(address[0])
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(url_fetcher.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(url_fetcher.socket, "create_connection", connect)
    with pytest.raises(url_fetcher.FetchError):
        url_fetcher.fetch_public_source("https://dual-stack.example.org/")
    assert tried == ["51.255.135.35", "51.255.135.36", "2001:41d0:301:8::28"]


def test_one_private_address_still_blocks_the_whole_site(monkeypatch):
    from app.services import url_fetcher

    monkeypatch.setattr(
        url_fetcher.socket,
        "getaddrinfo",
        lambda *_a, **_k: [(0, 0, 0, "", (ip, 443)) for ip in ("51.255.135.35", "10.0.0.5")],
    )
    with pytest.raises(url_fetcher.FetchError, match="Private"):
        url_fetcher.validate_url("https://mixed.example.org/")
