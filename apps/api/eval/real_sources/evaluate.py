"""Extraction precision and recall on real official scholarship sources.

Fetches every source through the production fetcher (SSRF-safe, same reflow as the pipeline),
combines multi-page scholarships exactly like the pipeline does, runs the rule-based extractor and
compares the result with the hand-made labels in ground_truth.json.

    python -m eval.real_sources.evaluate                     # live fetch
    python -m eval.real_sources.evaluate --cache DIR         # reuse / store fetched text in DIR
    python -m eval.real_sources.evaluate --offline --cache DIR

Fetched text is not committed (third-party content); only the labels and the metrics are.

Counting rules
- Requirement precision: mandatory extracted rules (documents and preferences excluded) that match a
  labelled requirement / all mandatory extracted rules. Recall: labelled requirements matched / all
  labelled requirements. Matching is one-to-one.
- Document precision/recall: same, on mandatory document names.
- Citation accuracy: extracted items whose source_text is an exact excerpt of the fetched text.
- Metadata accuracy: labelled fields (country, deadline, stipend, funding_type) equal to the
  extracted value; a null label means the field must be left empty.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.parsers.metadata import merge_source_metadata  # noqa: E402
from app.parsers.requirements import extract_source  # noqa: E402
from app.tasks.pipeline import combine_sources, source_from_url  # noqa: E402


def load_source(url, cache, offline):
    path = cache / (hashlib.sha256(url.encode()).hexdigest()[:20] + ".json") if cache else None
    if path and path.exists():
        return json.loads(path.read_text())
    if offline:
        return {"label": "cache", "url": url, "status": "failed", "error": "not cached", "text": ""}
    source = source_from_url(url)
    if path and source["status"] == "ok":
        path.write_text(json.dumps(source))
    return source


def matches(label, item):
    conditions = item["conditions"]
    key = label.get("key")
    if key == "exclusion":
        if not conditions.get("exclusion") or item["key"] not in {"", "exclusion"}:
            return False
    elif key is not None and key != "" and item["key"] != key:
        return False
    elif key == "" and item["key"] != "":
        return False
    if "category" in label and item["category"] != label["category"]:
        return False
    if "type" in label and item["criterion_type"] != label["type"]:
        return False
    if "exclusion" in label and bool(conditions.get("exclusion")) != label["exclusion"]:
        return False
    if "pattern" in label and not re.search(
        label["pattern"], item["source_text"] + " " + item["title"], re.I
    ):
        return False
    return True


def one_to_one(labels, items, predicate):
    used, hits, misses = set(), [], []
    for label in labels:
        found = next(
            (i for i, item in enumerate(items) if i not in used and predicate(label, item)), None
        )
        if found is None:
            misses.append(label)
        else:
            used.add(found)
            hits.append((label, items[found]))
    extra = [item for i, item in enumerate(items) if i not in used]
    return hits, misses, extra


def ratio(a, b):
    return round(100 * a / b, 1) if b else None


def evaluate_source(spec, cache, offline):
    fetched = [load_source(url, cache, offline) for url in spec["urls"]]
    text, usable = combine_sources(fetched)
    result = {
        "id": spec["id"],
        "name": spec["name"],
        "scenario": spec["scenario"],
        "fetch": [
            {
                "url": s.get("requested_url") or s["url"],
                "status": s["status"],
                "error": s.get("error"),
            }
            for s in fetched
        ],
    }
    if not usable:
        result.update(
            page_type=None, requirements=[], documents=[], items=[], metadata={}, citations=(0, 0)
        )
        return result
    title = next((s.get("title") for s in usable if s.get("title")), "")
    extraction = extract_source(text, title=title)
    items = [
        {
            "key": c.key,
            "title": c.title,
            "category": c.category,
            "criterion_type": c.criterion_type,
            "mandatory": c.mandatory,
            "conditions": c.conditions or {},
            "source_text": c.source_text or "",
        }
        for c in extraction["criteria"]
    ]
    result["page_type"] = extraction["report"]["page_type"]
    result["status"] = extraction["report"]["status"]
    result["items"] = items
    result["citations"] = (
        sum(1 for i in items if i["source_text"] and i["source_text"] in text),
        len(items),
    )
    result["metadata"] = merge_source_metadata(usable)
    return result


def score(spec, result):
    items = result.get("items", [])
    rules = [
        i for i in items
        if i["mandatory"] and i["category"] != "documents" and not i["conditions"].get("preference")
    ]  # fmt: skip
    docs = [i for i in items if i["mandatory"] and i["category"] == "documents"]
    r_hits, r_miss, r_extra = one_to_one(spec["requirements"], rules, matches)
    d_hits, d_miss, d_extra = one_to_one(
        spec["documents"], docs, lambda label, item: item["key"] == label
    )
    meta = []
    for field, expected in spec["metadata"].items():
        got = result["metadata"].get(field)
        if isinstance(expected, (int, float)) and got not in (None, ""):
            ok = abs(float(re.sub(r"[^\d.]", "", str(got)) or 0) - expected) < 0.5
        else:
            ok = (got or None) == expected
        meta.append({"field": field, "expected": expected, "got": got, "ok": ok})
    return {
        "page_type_ok": spec["page_type"] is None or result.get("page_type") == spec["page_type"],
        "req": {"tp": len(r_hits), "fp": len(r_extra), "fn": len(r_miss)},
        "doc": {"tp": len(d_hits), "fp": len(d_extra), "fn": len(d_miss)},
        "missed_requirements": [m["label"] for m in r_miss],
        "extra_requirements": [e["title"] for e in r_extra],
        "missed_documents": d_miss,
        "extra_documents": [e["key"] for e in d_extra],
        "citations": result.get("citations", (0, 0)),
        "metadata": meta,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--out", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    if args.cache:
        args.cache.mkdir(parents=True, exist_ok=True)
    truth = json.loads((HERE / "ground_truth.json").read_text())
    rows, totals = (
        [],
        {"req": [0, 0, 0], "doc": [0, 0, 0], "cit": [0, 0], "meta": [0, 0], "pt": [0, 0]},
    )
    for spec in truth["sources"]:
        result = evaluate_source(spec, args.cache, args.offline)
        s = score(spec, result)
        for kind in ("req", "doc"):
            for i, k in enumerate(("tp", "fp", "fn")):
                totals[kind][i] += s[kind][k]
        totals["cit"][0] += s["citations"][0]
        totals["cit"][1] += s["citations"][1]
        totals["meta"][0] += sum(m["ok"] for m in s["metadata"])
        totals["meta"][1] += len(s["metadata"])
        totals["pt"][0] += s["page_type_ok"]
        totals["pt"][1] += 1
        rows.append({"id": spec["id"], "name": spec["name"], "fetch": result["fetch"],
                     "page_type": result.get("page_type"), **s})  # fmt: skip
        req, doc = s["req"], s["doc"]
        print(
            f"{spec['id']}: requirements tp={req['tp']} fp={req['fp']} fn={req['fn']} | "
            f"documents tp={doc['tp']} fp={doc['fp']} fn={doc['fn']} | "
            f"citations {s['citations'][0]}/{s['citations'][1]} | page_type "
            f"{result.get('page_type')} ({'ok' if s['page_type_ok'] else 'WRONG'})"
        )
        for label in s["missed_requirements"]:
            print(f"   missed requirement: {label}")
        for title in s["extra_requirements"]:
            print(f"   unlabelled extra:   {title}")
        for d in s["missed_documents"]:
            print(f"   missed document:    {d}")
        for d in s["extra_documents"]:
            print(f"   extra document:     {d}")
        for m in s["metadata"]:
            if not m["ok"]:
                print(f"   metadata {m['field']}: expected {m['expected']!r}, got {m['got']!r}")
        for f in result["fetch"]:
            if f["status"] != "ok":
                print(f"   fetch failed: {f['url']}: {f['error']}")
    tp, fp, fn = totals["req"]
    dtp, dfp, dfn = totals["doc"]
    summary = {
        "requirement_precision": ratio(tp, tp + fp),
        "requirement_recall": ratio(tp, tp + fn),
        "document_precision": ratio(dtp, dtp + dfp),
        "document_recall": ratio(dtp, dtp + dfn),
        "citation_accuracy": ratio(*totals["cit"]),
        "metadata_accuracy": ratio(*totals["meta"]),
        "page_type_accuracy": ratio(*totals["pt"]),
        "counts": totals,
    }
    print(json.dumps(summary, indent=1))
    args.out.write_text(
        json.dumps({"as_of": truth["as_of"], "summary": summary, "sources": rows}, indent=1)
    )


if __name__ == "__main__":
    main()
