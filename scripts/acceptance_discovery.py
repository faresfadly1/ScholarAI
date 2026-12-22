"""Discovery and analysis acceptance: search, filters, honest status, add, extraction, CV analysis,
What-If, comparison, tracking, duplicates and refused sources, through the public web origin.

Imported by ``acceptance_2_0.py`` (which owns the synthetic account and deletes it afterwards), or
run alone:  apps/api/.venv/bin/python scripts/acceptance_discovery.py http://127.0.0.1:3300
"""

from __future__ import annotations

import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "apps/api/tests/fixtures"
STATUSES = {"Open", "Upcoming", "Closed", "Unknown"}
OUTCOMES = {
    "eligible",
    "not_eligible",
    "manual_review",
    "missing_evidence",
    "insufficient",
}


def wait_for(run, path, done, seconds=240):
    """Poll a background job; returns the last body."""
    end = time.monotonic() + seconds
    while True:
        r, body, _ = run.call("GET", path)
        if (r.status_code == 200 and done(body)) or time.monotonic() > end:
            return body
        time.sleep(2)


def search_checks(run) -> list[dict]:
    r, body, ms = run.call("GET", "/discovery")
    total = (body or {}).get("total", 0)
    run.check(
        "discovery search lists real scholarships",
        r.status_code == 200 and total >= 200,
        total,
        ms,
    )
    items, page = [], 1
    while page <= (body or {}).get("pages", 0) and page <= 30:
        r, chunk, _ = run.call(
            "GET", "/discovery", params={"page": page, "page_size": 48, "sort": "name"}
        )
        items += chunk["items"]
        if page >= chunk["pages"]:
            break
        page += 1
    slugs = [i["slug"] for i in items]
    run.check(
        "pagination returns every scholarship exactly once",
        len(slugs) == len(set(slugs)) == total,
        [len(slugs), len(set(slugs)), total],
    )
    today = datetime.now(UTC).date().isoformat()
    wrong = [
        i["slug"]
        for i in items
        if i["status"] not in STATUSES
        or (i["status"] == "Open" and i.get("deadline") and i["deadline"] < today)
        or (i.get("deadline") and i["deadline"] < today and i["status"] != "Closed")
        or (
            i["status"] == "Upcoming"
            and i.get("opens")
            and i["opens"] <= today
            and i.get("deadline")
        )
    ]
    run.check("no expired scholarship is shown as open", not wrong, wrong[:5])

    def claims(i):
        """Statements that need a quotation from the official page."""
        return {
            name
            for name, stated in (
                ("deadline", i.get("deadline")),
                ("opens", i.get("opens")),
                ("funding", i["funding_type"] != "unknown"),
            )
            if stated
        }

    unsourced = [
        i["slug"]
        for i in items
        if not i["official_url"].startswith(("https://", "http://"))
        or not i.get("last_verified")
        or not i["source"]["name"]
        or not i["source"]["url"]
        or claims(i) - {e["supports"] for e in i.get("evidence", [])}
        or any(not e.get("quote") or not e.get("url") for e in i.get("evidence", []))
    ]
    run.check(
        "every scholarship has a link, source and date, and a quote for each claim",
        not unsourced,
        unsourced[:5],
    )

    facets = body["facets"]
    readers = {
        "country": lambda i: i["countries"],
        "university": lambda i: i["universities"],
        "field": lambda i: i["fields"],
        "level": lambda i: i["degree_levels"],
        "duration": lambda i: [str(m) for m in i["duration_months"]],
        "funding": lambda i: [i["funding_type"]],
        "year": lambda i: [i["cycle"]],
        "status": lambda i: [i["status"]],
        "source": lambda i: [i["source"]["key"]],
    }
    for name, read in readers.items():
        values = facets.get(name) or []
        if not values:
            run.check(f"filter: {name}", False, "no values offered")
            continue
        chosen = max(values, key=lambda v: v["count"])
        r, got, ms = run.call(
            "GET", "/discovery", params={name: chosen["value"], "page_size": 48}
        )
        ok = (
            r.status_code == 200
            and got["total"] == chosen["count"]
            and all(chosen["value"] in read(i) for i in got["items"])
        )
        run.check(
            f"filter: {name}", ok, {"value": chosen["label"], "total": got["total"]}, ms
        )
    r, got, ms = run.call(
        "GET",
        "/discovery",
        params={
            "level": "master",
            "funding": "full",
            "status": "Open",
            "deadline_from": today,
            "sort": "deadline",
            "page_size": 48,
        },
    )
    dates = [i["deadline"] for i in got["items"]]
    run.check(
        "combined filters sorted by nearest deadline",
        r.status_code == 200
        and got["total"] > 0
        and dates == sorted(dates)
        and all(
            i["funding_type"] == "full" and "master" in i["degree_levels"]
            for i in got["items"]
        ),
        got["total"],
        ms,
    )
    r, got, ms = run.call("GET", "/discovery", params={"q": "chevening"})
    run.check(
        "keyword search",
        got["total"] >= 1 and "chevening" in got["items"][0]["name"].lower(),
        got["total"],
        ms,
    )
    r, got, _ = run.call("GET", "/discovery", params={"q": "zzqx-no-such-scholarship"})
    run.check(
        "empty result", r.status_code == 200 and got["total"] == 0, got["total"]
    )
    bad = [
        run.call("GET", "/discovery", params=p)[0].status_code
        for p in (
            {"page": 0},
            {"sort": "x"},
            {"page_size": 5000},
            {"deadline_from": "31/12/2026"},
            {"deadline_from": "2027-05-01", "deadline_to": "2027-01-01"},
            {"q": "a" * 500},
        )
    ]
    run.check("invalid search input is refused", all(c == 422 for c in bad), bad)
    r, got, _ = run.call(
        "GET",
        "/discovery",
        params={"q": "'; DROP TABLE users; --", "country": "' OR 1=1"},
    )
    run.check(
        "hostile search input is harmless",
        # The hosting edge may refuse SQL-looking text (403) before it reaches the application.
        r.status_code == 403 or (r.status_code == 200 and got["total"] == 0),
        r.status_code,
    )
    r, got, ms = run.call("GET", "/discovery/sources")
    run.check(
        "sources with dates are listed",
        r.status_code == 200 and len(got["items"]) >= 3,
        len(got["items"]),
        ms,
    )
    return items


def pick(items: list[dict]) -> list[dict]:
    """Four different scholarships with published requirements, not closed, from every source."""
    ready = [i for i in items if i["status"] != "Closed" and i.get("eligibility")]
    chosen: list[dict] = []
    for source, level in (
        ("official", "master"),
        ("official", "doctoral"),
        ("erasmus_mundus", "master"),
        ("euraxess", "doctoral"),
    ):
        options = [
            i
            for i in ready
            if i["source"]["key"] == source
            and level in i["degree_levels"]
            and i not in chosen
        ]
        options.sort(key=lambda i: -len(i["eligibility"]))
        chosen += options[:1]
    return chosen


def workflow_checks(run, items) -> None:
    chosen = pick(items)
    run.check("scholarships chosen for the workflow", len(chosen) >= 3, [c["slug"] for c in chosen])

    # Two simultaneous clicks must create one copy.
    first = chosen[0]["slug"]
    with ThreadPoolExecutor(2) as pool:
        pair = list(
            pool.map(lambda _: run.call("POST", f"/discovery/{first}/add"), range(2))
        )
    ids = {b["id"] for r, b, _ in pair if r.status_code == 202}
    run.check(
        "double click on Add creates one copy",
        len(ids) == 1 and all(r.status_code == 202 for r, _, _ in pair),
        [[r.status_code for r, _, _ in pair], len(ids)],
    )
    added = {first: next(iter(ids), None)}
    for item in chosen[1:]:
        r, body, _ = run.call("POST", f"/discovery/{item['slug']}/add")
        if r.status_code == 202:
            added[item["slug"]] = body["id"]
    run.check("add to my scholarships", len(added) == len(chosen), len(added))
    r, _, _ = run.call("POST", "/discovery/no-such-scholarship/add")
    run.check("unknown scholarship is refused", r.status_code == 404, r.status_code)

    # CV upload: the synthetic fixture, never a real person's CV.
    up = run.client.post(
        "/api/documents",
        data={"document_type": "CV"},
        files={
            "file": (
                "acceptance-cv.pdf",
                (FIXTURES / "alex-cv.pdf").read_bytes(),
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": run.csrf},
    )
    doc = up.json() if up.status_code == 202 else {}
    body = wait_for(
        run,
        f"/documents/{doc.get('id')}",
        lambda b: b["status"] not in {"Uploaded", "Processing"},
    )
    run.check("CV processed", body.get("status") == "Processed", body.get("status"))

    analyses = []
    for slug, sid in added.items():
        s = wait_for(
            run,
            f"/scholarships/{sid}",
            lambda b: b["status"] not in {"Processing", "Uploaded", "Queued"},
        )
        requirements = s.get("requirements") or []
        source = s.get("source_text") or ""
        quotes = [
            (q.get("data") or q).get("source_text", "") for q in requirements
        ]
        loose = [q[:60] for q in quotes if not q or q not in source]
        run.check(
            f"requirements extracted with exact citations: {slug}",
            s["status"] == "Ready" and bool(requirements) and not loose,
            {"status": s["status"], "requirements": len(requirements), "loose": loose[:2]},
        )
        r, a, _ = run.call("POST", "/analyses", json={"scholarship_id": sid})
        if r.status_code != 202:
            run.check(f"analysis: {slug}", False, [r.status_code, a])
            continue
        a = wait_for(
            run, f"/analyses/{a['id']}", lambda b: b["status"] in {"Completed", "Failed"}
        )
        result = a.get("result") or {}
        rows = result.get("evaluations") or []
        fit = result.get("fit") or {}
        shown = fit.get("value") if fit.get("value") is not None else fit.get("provisional_value")
        ok = (
            a["status"] == "Completed"
            and bool(rows)
            and result.get("eligibility_status") in OUTCOMES
            and (shown is None or 0 <= shown <= 100)
            and all(e["reason"] and e["criterion"]["source_text"] for e in rows)
            # missing or unknown evidence is never counted as a failure
            and not any(
                e["status"] in {"MISSING_EVIDENCE", "UNCERTAIN", "MANUAL_REVIEW"}
                and e["counted_in_score"]
                and e["criterion"]["category"] not in {"documents", "technical", "research", "experience"}
                for e in rows
            )
            and "not an admission probability" in str(result)
        )
        run.check(
            f"analysis explained and bounded: {slug}",
            ok,
            {
                "status": a["status"],
                "eligibility": result.get("eligibility_status"),
                "fit": shown,
                "requirements": len(rows),
            },
        )
        if a["status"] == "Completed":
            analyses.append(a)
    if not analyses:
        return
    a = analyses[0]
    r, again, _ = run.call("POST", f"/analyses/{a['id']}/rerun")
    again = wait_for(
        run, f"/analyses/{(again or {}).get('id')}", lambda b: b["status"] in {"Completed", "Failed"}
    )
    run.check(
        "the same inputs give the same result",
        (again.get("result") or {}).get("fit") == a["result"]["fit"]
        and again["result"]["eligibility_status"] == a["result"]["eligibility_status"],
        again.get("status"),
    )
    r, sim, ms = run.call(
        "POST", f"/analyses/{a['id']}/simulate", json={"ielts": 8.5, "gpa": 3.9}
    )
    run.check("What-If simulation", r.status_code == 200 and bool(sim), r.status_code, ms)
    r, tasks, ms = run.call("GET", f"/analyses/{a['id']}/roadmap")
    run.check("recommendations (roadmap)", r.status_code == 200, len(tasks or []), ms)
    r, compared, ms = run.call("POST", "/compare", json=[x["id"] for x in analyses[:4]])
    run.check(
        "comparison", r.status_code == 200 and len(compared) == len(analyses[:4]), r.status_code, ms
    )


def tracker_checks(run, items) -> None:
    slug = next(i["slug"] for i in items if i["status"] == "Open")
    r, _, ms = run.call("PUT", f"/discovery/{slug}/track", json={"status": "Interested"})
    r2, _, _ = run.call("PUT", f"/discovery/{slug}/track", json={"status": "Preparing"})
    _, listed, _ = run.call("GET", "/tracker")
    mine = [i for i in listed["items"] if i.get("slug") == slug]
    run.check(
        "save to tracker and change its stage",
        [r.status_code, r2.status_code] == [200, 200]
        and len(mine) == 1
        and mine[0]["tracking"]["status"] == "Preparing",
        len(mine),
        ms,
    )
    bad, _, _ = run.call("PUT", f"/discovery/{slug}/track", json={"status": "Won"})
    gone, _, _ = run.call("DELETE", f"/discovery/{slug}/track")
    _, listed, _ = run.call("GET", "/tracker")
    run.check(
        "invalid stage refused, removal works",
        bad.status_code == 422
        and gone.status_code == 204
        and not [i for i in listed["items"] if i.get("slug") == slug],
        [bad.status_code, gone.status_code],
    )


def import_checks(run) -> None:
    """Manual import stays: pasted text works, private addresses are refused."""
    refused = {}
    for url in (
        "http://127.0.0.1:8300/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "file:///etc/passwd",
        "https://localhost/",
    ):
        r, body, _ = run.call("POST", "/scholarships/from-url", json={"url": url})
        if r.status_code == 429:  # the import limit answered first; ask again in the next window
            time.sleep(62)
            r, body, _ = run.call("POST", "/scholarships/from-url", json={"url": url})
        if r.status_code == 202:  # accepted for background work: it must fail there
            done = wait_for(
                run, f"/scholarships/{body['id']}", lambda b: b["status"] != "Processing", 60
            )
            refused[url] = done["status"]
        else:
            refused[url] = r.status_code
    run.check(
        "private and local addresses are refused",
        all(v in {400, 422, "Failed"} for v in refused.values()),
        refused,
    )


def discovery_checks(run) -> None:
    items = search_checks(run)
    workflow_checks(run, items)
    tracker_checks(run, items)
    import_checks(run)


def main() -> int:
    from acceptance_2_0 import Run

    run = Run(sys.argv[1], 290)
    anonymous = [
        run.call("GET", "/discovery")[0].status_code,
        run.call("GET", "/discovery/sources")[0].status_code,
    ]
    run.check("search needs an account", anonymous == [401, 401], anonymous)
    r, _, _ = run.call(
        "POST",
        "/auth/register",
        json={
            "name": "Discovery Check",
            "email": f"acceptance-disc-{datetime.now(UTC):%Y%m%d%H%M%S}@example.com",
            "password": secrets.token_urlsafe(18),
        },
    )
    run.check("register synthetic account", r.status_code == 201, r.status_code)
    try:
        discovery_checks(run)
    finally:
        r, _, _ = run.call("DELETE", "/account")
        run.check("delete synthetic account", r.status_code == 200, r.status_code)
    failed = [c for c in run.results if c["required"] and not c["pass"]]
    print(f"\n{len(run.results) - len(failed)}/{len(run.results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
