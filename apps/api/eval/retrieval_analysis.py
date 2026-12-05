"""Analyse the committed retrieval results — no retrieval is re-run and nothing is tuned.

    cd apps/api && uv run python eval/retrieval_analysis.py > eval/results/retrieval_analysis.md

Reads only eval/results/{e2_reranking,final_retrieval_test,e3b_crag_calibration}.json and the label
files, and reports for the dev set (questions.yaml, 50 answerable) and the frozen held-out set
(retrieval_test.yaml, 30):
  1. cases where reranking removed / added relevant evidence (recall per case, rerank vs no rerank);
  2. superseded-document share of the top-5 when the question does not ask about 2025;
  3. the version-label effect (post-hoc "current version" labels) — analysis only, not a selection;
  4. latency distribution;
  5. the CRAG threshold trade-off on the calibration and evaluation sets.
"""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"


def load(name):
    return json.loads((RES / f"{name}.json").read_text())


def by(cases, config):
    return {c["id"]: c for c in cases if c["config"] == config}


def superseded_share(cases):
    tops = [cit for c in cases for cit in c.get("top_citations", [])]
    old = sum("2025" in cit for cit in tops)
    return old, len(tops)


def rerank_diff(title, cases, questions, base_cfg, rr_cfg):
    base, rr = by(cases, base_cfg), by(cases, rr_cfg)
    lost, gained, same = [], [], 0
    for cid in base:
        if cid not in rr:
            continue
        d = rr[cid]["recall"] - base[cid]["recall"]
        if d < -1e-9:
            lost.append((cid, d))
        elif d > 1e-9:
            gained.append((cid, d))
        else:
            same += 1
    print(f"### {title}: `{base_cfg}` → `{rr_cfg}`\n")
    print(f"* cases where reranking **lost** relevant pages from the top-5: {len(lost)}")
    print(f"* cases where reranking **gained** relevant pages: {len(gained)}")
    print(f"* unchanged recall: {same}\n")
    if lost:
        print("| case | Δ recall | question | top-5 after rerank |\n|---|---|---|---|")
        for cid, d in sorted(lost, key=lambda x: x[1]):
            q = questions.get(cid, "")[:90].replace("|", "/")
            tops = "; ".join(t.split("—")[-1].strip() if "—" in t else t
                             for t in rr[cid]["top_citations"][:5])[:160]
            print(f"| {cid} | {d:+.2f} | {q} | {tops} |")
        print()
    if gained:
        print("Gains: " + ", ".join(f"{cid} ({d:+.2f})" for cid, d in gained) + "\n")


def main():
    dev_q = {c["id"]: c["question"] for c in yaml.safe_load((ROOT / "questions.yaml").read_text())["cases"]}
    test_q = {c["id"]: c["question"] for c in yaml.safe_load((ROOT / "retrieval_test.yaml").read_text())["cases"]}
    e2, final, crag = load("e2_reranking"), load("final_retrieval_test"), load("e3b_crag_calibration")

    print("# Retrieval analysis (generated from committed results)\n")
    print(f"Sources: e2_reranking ran_at {e2['ran_at']}; final_retrieval_test ran_at {final['ran_at']}; "
          f"e3b_crag_calibration ran_at {crag['ran_at']}.\n")

    print("## 1. Pages removed or added by reranking\n")
    rerank_diff("Dev set (semantic chunks)", e2["cases"], dev_q, "hybrid|no_rerank",
                "hybrid|ms-marco-MiniLM-L-6-v2")
    rerank_diff("Held-out set (full selected pipeline: rules rewrite + adaptive version filter + rerank)",
                final["cases"], test_q, "reference_hybrid_no_rerank", "selected_default")
    print("Note: on the held-out set the two configurations differ in the adaptive version filter as well "
          "as the reranker, so a loss can come from either. Cases t06/t13/t16/t19 lose a labelled "
          "relevant page of the superseded 2025 document that the filter excludes (section 3).\n")

    print("## 2. Superseded (2025) evidence in the top-5\n")
    print("| set | config | 2025 citations / all top-5 citations | share |\n|---|---|---|---|")
    for label, data, cfgs, qs in [
        ("dev", e2, ["hybrid|no_rerank", "hybrid|ms-marco-MiniLM-L-6-v2"], dev_q),
        ("held-out", final, ["reference_hybrid_no_rerank", "selected_default"], test_q),
    ]:
        for cfg in cfgs:
            cases = [c for c in data["cases"] if c["config"] == cfg and "2025" not in qs.get(c["id"], "")]
            old, n = superseded_share(cases)
            print(f"| {label} (questions not naming 2025) | {cfg} | {old} / {n} | {old / max(n, 1):.2f} |")
    print()

    print("## 3. Version labels (post-hoc analysis on the held-out set; not used for selection)\n")
    print("| config | recall | nDCG | recall with current-version labels | nDCG with current-version labels |")
    print("|---|---|---|---|---|")
    s = final["summary"]
    for cfg in ["selected_default", "reference_hybrid_no_rerank", "reference_dense"]:
        a, b = s[cfg], s.get(f"{cfg}|post_hoc_current_labels", {})
        print(f"| {cfg} | {a['recall']:.3f} | {a['ndcg']:.3f} | {b.get('recall', 0):.3f} | {b.get('ndcg', 0):.3f} |")
    print()

    print("## 4. Latency (ms per query, retrieval only)\n")
    print("| set | config | mean | p50 | p95 |\n|---|---|---|---|---|")
    for cfg, v in final["summary"].items():
        if "|" not in cfg:
            print(f"| held-out | {cfg} | {v['latency_ms_mean']:.0f} | {v.get('latency_ms_p50', 0):.0f} | "
                  f"{v.get('latency_ms_p95', 0):.0f} |")
    for cfg, v in e2["summary"].items():
        print(f"| dev | {cfg} | {v['latency_ms_mean']:.0f} | — | — |")
    print()

    print("## 5. CRAG threshold trade-off\n")
    sweep = crag["summary"].get("calibration_sweep", {})
    ev = crag["summary"].get("evaluation_check", {})
    keys = list(sweep) or list(ev)
    print(f"Calibration n = {crag['summary']['calibration_n']} (SFT validation split); evaluation n = {crag['summary']['evaluation_n']} (questions.yaml).\n")
    print("| threshold | calib: abstain on OOS | calib: false abstain | eval: abstain on OOS | "
          "eval: false abstain | eval: balanced acc. |\n|---|---|---|---|---|---|")
    for t in keys:
        a, b = sweep.get(t, {}), ev.get(t, {})
        print(f"| {t} | {a.get('abstain_on_out_of_scope', '—')} | {a.get('false_abstain_on_answerable', '—')} | "
              f"{b.get('abstain_on_out_of_scope', '—')} | {b.get('false_abstain_on_answerable', '—')} | "
              f"{b.get('balanced_accuracy', '—')} |")
    print()
    for k, v in crag["summary"].items():
        if not isinstance(v, dict):
            print(f"* {k}: {v}")


if __name__ == "__main__":
    main()
