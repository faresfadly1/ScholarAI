"""Evaluate ScholarAI on 56 hand-labelled (CV, scholarship) cases.

    python -m eval.labelled_cases.evaluate

Labels live in cases.json and were written by hand before this script was run. The script reports:

- CV extraction accuracy (expected facts found with the right value)
- requirement precision / recall per scholarship text
- requirement status accuracy (exact, and at decision level: Met / Not met / open)
- mandatory eligibility accuracy
- Fit Score accuracy against the hand-computed value
- scoring maths: an independent re-implementation of the published formula, applied to the
  engine's own decisions, must reproduce the engine's Fit Score and range exactly
- citation accuracy (every extracted citation is an exact excerpt of the source)
- missing-evidence handling (open requirements wrongly decided as Not met)
- false critical gaps and false eligibility warnings
"""

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.parsers.documents import extract_facts  # noqa: E402
from app.parsers.requirements import extract_source  # noqa: E402
from app.scoring.engine import analyze  # noqa: E402

WEIGHTS = {"academic": 25, "research": 20, "technical": 20, "language": 15, "experience": 10,
           "documents": 10}  # fmt: skip
OPEN = {"MISSING_EVIDENCE", "UNCERTAIN", "MANUAL_REVIEW"}


def ratio(a, b):
    return round(100 * a / b, 1) if b else None


def cv_facts(text, today):
    facts = {}
    for f in extract_facts([{"page": 1, "text": text}], "CV", today=today).facts:
        facts.setdefault(f.key, []).append(
            {"value": f.value, "confidence": f.confidence, "snippet": f.snippet, "source": "cv.pdf"}
        )
    return facts


def same(expected, got):
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return abs(float(got) - float(expected)) < 0.01
        except (TypeError, ValueError):
            return False
    return str(got).strip().lower() == str(expected).strip().lower()


def matches(label, criterion):
    c = criterion
    if c["key"] != label["key"]:
        return False
    if "category" in label and c["category"] != label["category"]:
        return False
    if (
        label.get("exclusion") is not None
        and bool(c["conditions"].get("exclusion")) != label["exclusion"]
    ):
        return False
    if label.get("document") and c["category"] != "documents":
        return False
    return True


def link(labels, criteria):
    """One-to-one link from labelled requirement ids to extracted criteria."""
    used, linked = set(), {}
    for rid, label in labels.items():
        for i, c in enumerate(criteria):
            if i not in used and matches(label, c):
                used.add(i)
                linked[rid] = i
                break
    return linked


def reference_fit(evaluations, weights):
    """Independent implementation of the published Fit Score formula."""

    def counted(e):
        cond = e["criterion"].get("conditions") or {}
        return e.get("fit_category") and not (
            cond.get("preference") or cond.get("selection") or cond.get("conditional")
            or cond.get("exemption")
        ) and e["status"] != "NOT_APPLICABLE" and not (
            e.get("fit_category") == "documents" and not e["criterion"]["mandatory"]
        )  # fmt: skip

    def mean(fill):
        total = weight_sum = 0.0
        for category, weight in weights.items():
            rows = []
            for e in evaluations:
                if e.get("fit_category") != category or not counted(e):
                    continue
                if e["counted_in_score"]:
                    rows.append((e["score"], e["criterion"]["weight"]))
                elif fill is not None and e["status"] in OPEN:
                    rows.append((fill, e["criterion"]["weight"]))
            w = sum(x for _, x in rows)
            if w:
                total += weight * sum(s * x for s, x in rows) / w
                weight_sum += weight
        return round(total / weight_sum, 1) if weight_sum else None

    decided = [e for e in evaluations if counted(e) and e["fit_category"] != "documents"
               and e["counted_in_score"]]  # fmt: skip
    value = mean(None) if decided else None
    return value, mean(0), mean(100)


def run(write=True):
    data = json.loads((HERE / "cases.json").read_text())
    as_of = data["as_of"]
    today = date.fromisoformat(as_of)
    out = {"cv": {}, "requirements": {}, "cases": []}

    # 1. CV extraction
    cv_hits = cv_total = 0
    parsed = {}
    for cid, cv in data["cvs"].items():
        facts = cv_facts(cv["text"], today)
        parsed[cid] = facts
        wrong = []
        for key, expected in cv["facts"].items():
            cv_total += 1
            values = [e["value"] for e in facts.get(key, [])]
            if any(same(expected, v) for v in values):
                cv_hits += 1
            else:
                wrong.append(f"{key}: expected {expected!r}, got {values!r}")
        out["cv"][cid] = wrong

    # 2. requirement extraction
    extracted, req_tp, req_fp, req_fn, cit_ok, cit_total = {}, 0, 0, 0, 0, 0
    for sid, s in data["scholarships"].items():
        criteria = [
            {**c.model_dump(mode="json"), "id": f"{sid}-{i}"}
            for i, c in enumerate(extract_source(s["text"])["criteria"])
        ]
        for c in criteria:
            c["conditions"] = c.get("conditions") or {}
            cit_total += 1
            cit_ok += bool(c["source_text"]) and c["source_text"] in s["text"]
        linked = link(s["requirements"], criteria)
        relevant = [i for i, c in enumerate(criteria)
                    if c["mandatory"] and not c["conditions"].get("preference")]  # fmt: skip
        tp = len(linked)
        fp = len([i for i in relevant if i not in linked.values()])
        fn = len(s["requirements"]) - tp
        req_tp, req_fp, req_fn = req_tp + tp, req_fp + fp, req_fn + fn
        extracted[sid] = (criteria, linked)
        out["requirements"][sid] = {
            "missed": [r for r in s["requirements"] if r not in linked],
            "extra": [criteria[i]["title"] for i in relevant if i not in linked.values()],
        }

    # 3. per case
    totals = dict(status=0, status_ok=0, decision_ok=0, elig_ok=0, fit_ok=0, maths_ok=0,
                  open_total=0, open_failed=0, false_critical=0, false_not_eligible=0,
                  missed_not_eligible=0)  # fmt: skip
    for case in data["cases"]:
        s = data["scholarships"][case["scholarship"]]
        criteria, linked = extracted[case["scholarship"]]
        facts = dict(parsed[case["cv"]])
        for doc in data["uploaded_documents"]:
            facts[doc] = [{"value": f"{doc}.pdf", "source": f"{doc}.pdf", "confidence": 1,
                           "snippet": f"Processed {doc}"}]  # fmt: skip
        result = analyze({"requirements": criteria, "facts": facts, "weights": WEIGHTS,
                          "as_of": as_of, "scholarship": {"deadline": s.get("deadline")}})  # fmt: skip
        by_id = {e["criterion"]["id"]: e for e in result["evaluations"]}
        mismatches = []
        for rid, expected in case["statuses"].items():
            totals["status"] += 1
            got = by_id[criteria[linked[rid]]["id"]]["status"] if rid in linked else "NOT_EXTRACTED"
            exact = got == expected
            decision = exact or (expected in OPEN and got in OPEN)
            totals["status_ok"] += exact
            totals["decision_ok"] += decision
            if expected in OPEN:
                totals["open_total"] += 1
                totals["open_failed"] += got == "NOT_SATISFIED"
            if got == "NOT_SATISFIED" and expected != "NOT_SATISFIED":
                totals["false_critical"] += by_id[criteria[linked[rid]]["id"]]["criterion"][
                    "mandatory"
                ]
            if not exact:
                mismatches.append(f"{rid}: expected {expected}, got {got}")
        elig = result["eligibility_status"]
        totals["elig_ok"] += elig == case["eligibility"]
        totals["false_not_eligible"] += (
            elig == "not_eligible" and case["eligibility"] != "not_eligible"
        )
        totals["missed_not_eligible"] += (
            case["eligibility"] == "not_eligible" and elig != "not_eligible"
        )
        fit = result["fit"]
        fit_ok = (fit["value"] is None and case["fit_value"] is None) or (
            fit["value"] is not None and case["fit_value"] is not None
            and abs(fit["value"] - case["fit_value"]) <= 0.05
        )  # fmt: skip
        totals["fit_ok"] += fit_ok
        ref_value, ref_min, ref_max = reference_fit(result["evaluations"], WEIGHTS)
        maths_ok = ref_value == fit["value"] and (
            fit["range"] is None or (ref_min, ref_max) == (fit["range"]["min"], fit["range"]["max"])
        )
        totals["maths_ok"] += maths_ok
        out["cases"].append({
            "id": case["id"], "status_mismatches": mismatches,
            "eligibility": {"expected": case["eligibility"], "got": elig},
            "fit": {"expected": case["fit_value"], "got": fit["value"], "status": fit["status"]},
            "maths_reproduced": maths_ok,
        })  # fmt: skip

    n = len(data["cases"])
    summary = {
        "cases": n,
        "cv_extraction_accuracy": ratio(cv_hits, cv_total),
        "requirement_precision": ratio(req_tp, req_tp + req_fp),
        "requirement_recall": ratio(req_tp, req_tp + req_fn),
        "status_accuracy_exact": ratio(totals["status_ok"], totals["status"]),
        "status_accuracy_decision_level": ratio(totals["decision_ok"], totals["status"]),
        "eligibility_accuracy": ratio(totals["elig_ok"], n),
        "fit_score_accuracy": ratio(totals["fit_ok"], n),
        "scoring_maths_reproduced": ratio(totals["maths_ok"], n),
        "citation_accuracy": ratio(cit_ok, cit_total),
        "open_requirements_decided_as_not_met": f"{totals['open_failed']}/{totals['open_total']}",
        "false_critical_gaps": totals["false_critical"],
        "false_not_eligible": totals["false_not_eligible"],
        "missed_not_eligible": totals["missed_not_eligible"],
        "labels": {"requirement_statuses": totals["status"], "cv_facts": cv_total},
    }
    print(json.dumps(summary, indent=1))
    for cid, wrong in out["cv"].items():
        for w in wrong:
            print(f"CV {cid}: {w}")
    for sid, r in out["requirements"].items():
        for m in r["missed"]:
            print(f"{sid}: requirement {m} not extracted")
        for e in r["extra"]:
            print(f"{sid}: unlabelled extra requirement: {e}")
    for c in out["cases"]:
        problems = c["status_mismatches"][:]
        if c["eligibility"]["expected"] != c["eligibility"]["got"]:
            problems.append(f"eligibility {c['eligibility']}")
        if c["fit"]["expected"] != c["fit"]["got"]:
            problems.append(f"fit {c['fit']}")
        if not c["maths_reproduced"]:
            problems.append("maths NOT reproduced")
        if problems:
            print(f"{c['id']}: " + "; ".join(problems))
    if write:
        (HERE / "results.json").write_text(json.dumps({"summary": summary, **out}, indent=1))
    return summary


def main():
    run()


if __name__ == "__main__":
    main()
