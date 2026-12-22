"""Build ``apps/api/knowledge/discovery.json``, the reviewed snapshot behind scholarship search.

    apps/api/.venv/bin/python scripts/build_discovery.py [--cache DIR]

Inputs (all committed, all reviewed by hand):

* ``knowledge/discovery_curated.yaml``: government and university programmes. Every quote is
  checked against the live official page, and the build stops if one is missing. ``--cache`` keeps
  the fetched pages in a folder so that a second run does not load the sites again.
* ``knowledge/discovery_lists/*.json``: records from the Erasmus Mundus Catalogue and EURAXESS, each
  with the sentence and address that support its dates.

Every record passes ``app.discovery.records.validate``; duplicates stop the build.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps" / "api"
sys.path.insert(0, str(API))

import yaml  # noqa: E402

from app.discovery.records import dedupe_key, validate  # noqa: E402
from app.discovery.refresh import squash  # noqa: E402
from app.services.url_fetcher import fetch_public_source  # noqa: E402

KNOWLEDGE = API / "knowledge"


def page_text(key: str, url: str, cache: Path | None) -> str:
    if cache and (cache / f"{key}.json").exists():
        return json.loads((cache / f"{key}.json").read_text())["text"]
    time.sleep(1)
    result = fetch_public_source(url)
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / f"{key}.json").write_text(json.dumps(result, ensure_ascii=False))
    return result["text"]


def curated(cache: Path | None, today: str) -> list[dict]:
    source = yaml.safe_load((KNOWLEDGE / "discovery_curated.yaml").read_text())
    urls, texts, out, missing = source["pages"], {}, [], []
    for item in source["items"]:
        evidence, eligibility = [], []
        for supports, page, quote in item.pop("quotes"):
            if page not in texts:
                texts[page] = squash(page_text(page, urls[page], cache))
            if squash(quote) not in texts[page]:
                missing.append(f"{item['slug']}: not on {urls[page]}: {quote!r}")
            evidence.append({"supports": supports, "quote": quote, "url": urls[page]})
            if supports == "eligibility":
                eligibility.append({"text": quote, "url": urls[page]})
        for key in ("opens", "deadline"):
            if item.get(key):
                item[key] = item[key].isoformat()
        out.append(
            {
                "source_key": "official",
                "source_name": item["provider"],
                "source_url": item["official_url"],
                "requirements_url": item["official_url"],
                "universities": [],
                "fields": [],
                "duration_months": [],
                "cycle": None,
                "opens": None,
                "deadline": None,
                "deadline_note": None,
                "declared_status": "Unknown",
                "funding_type": "unknown",
                "funding_summary": None,
                "last_verified": today,
                **item,
                "eligibility": eligibility,
                "evidence": evidence,
            }
        )
    if missing:
        sys.exit("Quotes not found on their official page:\n  " + "\n  ".join(missing))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--date", default=date.today().isoformat())
    args = ap.parse_args()
    items = curated(args.cache, args.date)
    excluded = []
    for path in sorted((KNOWLEDGE / "discovery_lists").glob("*.json")):
        listed = json.loads(path.read_text())
        items += listed["items"]
        excluded += [
            {k: e[k] for k in ("name", "url", "quote", "quote_url")}
            for e in listed.get("excluded", [])
        ]
    # Listed programmes whose own page says there is no scholarship; the refresh skips them.
    (KNOWLEDGE / "discovery_excluded.json").write_text(
        json.dumps(excluded, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    for item in items:
        validate(item)
    for field, values in (
        ("slug", Counter(i["slug"] for i in items)),
        (
            "scholarship",
            Counter(
                i.get("dedupe_hint", "") + dedupe_key(i["name"], i["official_url"]) for i in items
            ),
        ),
    ):
        repeated = [v for v, n in values.items() if n > 1]
        if repeated:
            sys.exit(f"Duplicate {field}: {repeated}")
    items.sort(key=lambda i: i["slug"])
    body = json.dumps(items, ensure_ascii=False, sort_keys=True)
    version = f"{args.date}.{hashlib.sha256(body.encode()).hexdigest()[:10]}"
    target = KNOWLEDGE / "discovery.json"
    rows = ",\n".join(json.dumps(i, ensure_ascii=False, sort_keys=True) for i in items)
    target.write_text(f'{{"version": "{version}", "items": [\n{rows}\n]}}\n', encoding="utf-8")
    print(f"{target.relative_to(ROOT)}: {len(items)} scholarships, version {version}")
    print("  by source:", dict(Counter(i["source_key"] for i in items)))


if __name__ == "__main__":
    main()
