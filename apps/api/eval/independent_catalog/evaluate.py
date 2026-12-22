"""Independent accuracy test on eight official pages and six CVs the engine had never seen.

    python -m eval.independent_catalog.evaluate            # print and write results.json
    python -m eval.independent_catalog.evaluate --cases cases_2.json --name set_2_first_run

``cases.json`` and ``cases_2.json`` were labelled by hand and committed before their first run.
Every (scholarship, CV) pair is analysed with the production extractor and engine. Reported:

* CV facts found with the right value;
* requirements found in the text, and exact citations;
* requirement decisions (met / not met / open) that agree with the hand label;
* eligibility outcomes that agree with the hand label;
* the dangerous errors on their own: an open question decided as "not met", a false "not eligible",
  a false "eligible";
* Fit Score arithmetic: an independent implementation of the published formula must give the same
  score, minimum and maximum from the engine's own decisions;
* Fit Score against the value computed from the hand labels alone.
"""

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.parsers.requirements import extract_source  # noqa: E402
from app.scoring.engine import analyze  # noqa: E402
from eval.labelled_cases.evaluate import (  # noqa: E402
    WEIGHTS,
    cv_facts,
    ratio,
    reference_fit,
    same,
)

DECISION = {"SATISFIED": "met", "NOT_SATISFIED": "not_met"}
ASPECTS = {
    "degree": {"degree", "graduation"},
    "field": {"field_of_study"},
    "gpa": {"academic"},
    "language": {"language"},
    "age": {"age"},
    "nationality": {"nationality"},
    "experience": {"experience"},
    "research": {"research", "experience", "technical"},
}


def decision(evaluation):
    return DECISION.get(evaluation["status"], "open")


def linked(spec, evaluations):
    """The engine's requirements for one hand label: same sentence and, where the sentence holds
    several requirements, the same aspect. A label without a match was not found by the engine."""
    rows = [
        e
        for e in evaluations
        if e["criterion"]["mandatory"]
        and re.search(spec["pattern"], e["criterion"]["source_text"], re.I)
    ]
    wanted = ASPECTS.get(spec["aspect"])
    if wanted and (exact := [e for e in rows if e["criterion"]["category"] in wanted]):
        return exact
    # One combined requirement may cover both a degree and its field.
    return rows if spec["aspect"] in {"degree", "field", "other"} or not wanted else []


def combine(rows, alternatives=False):
    found = [decision(r) for r in rows]
    order = ("met", "open", "not_met") if alternatives else ("not_met", "open", "met")
    return next(d for d in order if d in found)


def label_fit(labels, requirements):
    """Fit Score from the hand labels: the published formula, equal weights inside a category."""
    total = weight = 0.0
    for category, w in WEIGHTS.items():
        decided = [
            labels[r] == "met"
            for r, spec in requirements.items()
            if spec["fit"] == category and labels[r] != "open"
        ]
        if decided:
            total += w * 100 * sum(decided) / len(decided)
            weight += w
    return round(total / weight, 1) if weight else None


def run(cases="cases.json"):
    data = json.loads((HERE / cases).read_text())
    today = date.fromisoformat(data["as_of"])
    n = dict.fromkeys(
        "facts facts_ok reqs reqs_found reqs_shown cites cites_ok decisions decisions_ok open open_failed "
        "pairs elig_ok false_not_eligible false_eligible maths_ok fit_ok".split(),
        0,
    )
    errors, confusion = [], {}
    facts = {}
    for cid, cv in data["cvs"].items():
        facts[cid] = cv_facts(cv["text"], today)
        for key, expected in cv["facts"].items():
            n["facts"] += 1
            values = [e["value"] for e in facts[cid].get(key, [])]
            ok = any(same(expected, v) for v in values)
            n["facts_ok"] += ok
            if not ok:
                errors.append(f"CV {cid} {key}: expected {expected!r}, got {values!r}")
    for sid, s in data["scholarships"].items():
        criteria = [
            {**c.model_dump(mode="json"), "id": f"{sid}-{i}"}
            for i, c in enumerate(extract_source(s["text"])["criteria"])
        ]
        for c in criteria:
            n["cites"] += 1
            n["cites_ok"] += bool(c["source_text"].strip()) and c["source_text"] in s["text"]
        for cid in data["cvs"]:
            labels = data["labels"][sid][cid]
            result = analyze(
                {
                    "requirements": criteria,
                    "facts": facts[cid],
                    "weights": WEIGHTS,
                    "as_of": data["as_of"],
                    "scholarship": {"deadline": s.get("deadline")},
                }
            )
            n["pairs"] += 1
            for rid, spec in s["requirements"].items():
                rows = linked(spec, result["evaluations"])
                if cid == next(iter(data["cvs"])):  # once per scholarship
                    n["reqs"] += 1
                    n["reqs_found"] += bool(rows)
                    n["reqs_shown"] += bool(rows) or any(
                        re.search(spec["pattern"], c["source_text"], re.I) for c in criteria
                    )
                    if not rows:
                        errors.append(f"{sid}: requirement {rid} was not found")
                got = combine(rows, spec.get("alternatives")) if rows else "not_found"
                expected = labels[rid]
                n["decisions"] += 1
                n["decisions_ok"] += got == expected
                confusion[f"{expected} -> {got}"] = confusion.get(f"{expected} -> {got}", 0) + 1
                if expected == "open":
                    n["open"] += 1
                    n["open_failed"] += got == "not_met"
                if got != expected:
                    errors.append(f"{sid}/{cid} {rid}: expected {expected}, got {got}")
            status = result["eligibility_status"]
            got = {"eligible": "eligible", "not_eligible": "not_eligible"}.get(status, "open")
            expected = labels["eligibility"]
            n["elig_ok"] += got == expected
            n["false_not_eligible"] += got == "not_eligible" and expected != "not_eligible"
            n["false_eligible"] += got == "eligible" and expected != "eligible"
            if got != expected:
                errors.append(f"{sid}/{cid} eligibility: expected {expected}, got {got}")
            fit = result["fit"]
            shown = fit["value"] if fit["value"] is not None else fit["provisional_value"]
            value, low, high = reference_fit(result["evaluations"], WEIGHTS)
            spread = fit["range"] or {"min": shown, "max": shown}
            n["maths_ok"] += (
                value is None
                and shown is None
                or (
                    None not in (value, shown)
                    and abs(value - shown) <= 0.1
                    and abs(spread["min"] - low) <= 0.1
                    and abs(spread["max"] - high) <= 0.1
                )
            )
            hand = label_fit(labels, s["requirements"])
            close = (
                hand is None
                and shown is None
                or (None not in (hand, shown) and abs(hand - shown) <= 0.1)
            )
            n["fit_ok"] += close
            if not close:
                errors.append(f"{sid}/{cid} fit: from hand labels {hand}, engine {shown}")
    share = lambda ok, total: {"correct": n[ok], "of": n[total], "percent": ratio(n[ok], n[total])}  # noqa: E731
    return {
        "scholarships": len(data["scholarships"]),
        "cvs": len(data["cvs"]),
        "pairs": n["pairs"],
        "cv_facts": share("facts_ok", "facts"),
        "requirements_found": share("reqs_found", "reqs"),
        "requirements_found_or_shown_for_manual_reading": share("reqs_shown", "reqs"),
        "exact_citations": share("cites_ok", "cites"),
        "requirement_decisions": share("decisions_ok", "decisions"),
        "eligibility": share("elig_ok", "pairs"),
        "open_decided_as_not_met": {"count": n["open_failed"], "of": n["open"]},
        "false_not_eligible": n["false_not_eligible"],
        "false_eligible": n["false_eligible"],
        "fit_arithmetic": share("maths_ok", "pairs"),
        "fit_equals_hand_labels": share("fit_ok", "pairs"),
        "confusion": dict(sorted(confusion.items())),
        "errors": errors,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="current")
    ap.add_argument("--cases", default="cases.json")
    args = ap.parse_args()
    results = run(args.cases)
    path = HERE / "results.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    saved[args.name] = results
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
