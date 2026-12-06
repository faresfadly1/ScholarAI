"""Break the committed E7-family results down by training overlap and leakage category.

    cd apps/api && uv run python eval/e7_subsets.py > eval/results/e7_subsets.md

Inputs (all committed): results/e7_base_vs_finetuned.json, results/e7d_independent_test.json,
results/e7b_context_mismatch_semantic.json, results/e7c_overfitting_train_probe.json and
results/leakage_analysis.json. No model is run here; rows are joined to the leakage analysis by their
position in the split (both follow the order of <split>.jsonl).

Also reports a paired comparison of task_success (base vs fine-tuned on the same example) with an
exact two-sided McNemar (binomial) test, so improvements are not read from means alone.
"""

import json
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.genai.evaluation import _summarize_sft  # noqa: E402

RES = Path(__file__).resolve().parent / "results"
METRICS = ["task_success", "fact_exact", "citation_f1", "abstain_correct", "json_valid",
           "schema_valid", "answers_with_unsupported_numbers", "latency_ms", "n"]


def load(name):
    path = RES / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def by_variant(cases):
    out = {}
    for row in cases:
        out.setdefault(row["variant"], []).append(row)
    return out


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.0f}" if abs(v) >= 10 else f"{v:.3f}"
    return str(v)


def table(groups: dict[str, list[dict]]):
    print("| subset | " + " | ".join(METRICS) + " |")
    print("|---" * (len(METRICS) + 1) + "|")
    for label, rows in groups.items():
        if not rows:
            continue
        s = _summarize_sft(rows)
        print(f"| {label} | " + " | ".join(fmt(s.get(m)) for m in METRICS) + " |")
    print()


def mcnemar(base, ft, key="task_success"):
    b = sum(1 for x, y in zip(base, ft, strict=True) if x[key] and not y[key])  # base only
    c = sum(1 for x, y in zip(base, ft, strict=True) if y[key] and not x[key])  # fine-tuned only
    n = b + c
    p = min(1.0, 2 * sum(comb(n, i) for i in range(0, min(b, c) + 1)) / 2**n) if n else 1.0
    return b, c, p


def report(title, data, leakage_rows=None):
    print(f"## {title}\n")
    if data is None:
        print("_not run_\n")
        return
    print(f"ran_at {data['ran_at']} · config: {json.dumps(data['config'], default=str)[:300]}\n")
    variants = by_variant(data["cases"])
    groups = {}
    for v, rows in variants.items():
        groups[f"{v} | all"] = rows
        if any("overlaps_training" in r for r in rows):
            groups[f"{v} | no exact overlap with train"] = [r for r in rows if not r.get("overlaps_training")]
        if leakage_rows is not None:
            cats = [lr["category"] for lr in leakage_rows]
            for cat in ["clean", "shared_template", "shared_fact", "near_duplicate"]:
                groups[f"{v} | leakage={cat}"] = [r for i, r in enumerate(rows) if i < len(cats) and cats[i] == cat]
    table(groups)
    fams = sorted({r["family"] for r in data["cases"]})
    fam_groups = {f"{v} | {f}": [r for r in rows if r["family"] == f] for v, rows in variants.items() for f in fams}
    print("By family:\n")
    table(fam_groups)
    if "base" in variants and "finetuned" in variants:
        for label, sel in [("all", None), ("clean (leakage analysis)", "clean")]:
            idx = range(len(variants["base"]))
            if sel and leakage_rows is not None:
                idx = [i for i in idx if leakage_rows[i]["category"] == sel]
            elif sel:
                continue
            base = [variants["base"][i] for i in idx]
            ft = [variants["finetuned"][i] for i in idx]
            b, c, p = mcnemar(base, ft)
            print(f"* Paired task_success, {label} (n={len(base)}): base-only successes {b}, "
                  f"fine-tuned-only successes {c}, exact McNemar p = {p:.4f}")
        print()


def main():
    leak = load("leakage_analysis")
    sets = leak["sets"] if leak else {}
    test_rows = sets.get("test", {}).get("rows")
    indep_rows = sets.get("independent_e7d", {}).get("rows")
    print("# E7 subsets (generated from committed results)\n")
    report("E7 — held-out test split (101, section contexts)", load("e7_base_vs_finetuned"), test_rows)
    report("E7d — frozen independent test set (37)", load("e7d_independent_test"), indep_rows)
    report("E7b — test split with semantic-chunk contexts", load("e7b_context_mismatch_semantic"))
    report("E7c — fine-tuned model on 60 training prompts (memorisation probe)",
           load("e7c_overfitting_train_probe"))


if __name__ == "__main__":
    main()
