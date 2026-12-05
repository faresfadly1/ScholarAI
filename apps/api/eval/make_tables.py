"""Print Markdown tables for every committed evaluation result.

    cd apps/api && uv run python eval/make_tables.py > eval/results/tables.md

The reports copy numbers from this output only, so every reported number can be traced to a file in
eval/results/.
"""

import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"

COLUMNS = {
    "e1_chunking_embeddings": [
        "precision",
        "recall",
        "hit",
        "mrr",
        "ndcg",
        "latency_ms_mean",
        "indexing_seconds",
        "chunks",
        "avg_tokens",
    ],
    "e1_chunking_embeddings_bge_reranker": [
        "precision",
        "recall",
        "hit",
        "mrr",
        "ndcg",
        "latency_ms_mean",
        "chunks",
    ],
    "e2_reranking": ["precision", "recall", "hit", "mrr", "ndcg", "latency_ms_mean"],
    "e2_reranking_section_strategy": [
        "precision",
        "recall",
        "hit",
        "mrr",
        "ndcg",
        "latency_ms_mean",
    ],
    "final_retrieval_test": ["precision", "recall", "hit", "mrr", "ndcg", "latency_ms_mean"],
    "e3_advanced_rag_retrieval": ["precision", "recall", "hit", "mrr", "ndcg", "latency_ms_mean"],
    "e3b_crag_calibration": None,
    "e4_prompt_engineering": [
        "answer_correct",
        "answer_completeness",
        "behavior_accuracy",
        "json_valid",
        "citation_presence",
        "citation_precision",
        "answers_with_unsupported_numbers",
        "latency_ms_mean",
    ],
    "e5_e6_basic_vs_advanced_rag_end_to_end": [
        "answer_correct",
        "answer_completeness",
        "behavior_accuracy",
        "citation_presence",
        "citation_precision",
        "abstention_accuracy_unanswerable",
        "hallucination_rate_unanswerable",
        "false_abstention_rate_answerable",
        "answers_with_unsupported_numbers",
        "latency_ms_mean",
    ],
    "e7_base_vs_finetuned_rescored": None,
    "e7b_context_mismatch_semantic_rescored": None,
    "e7c_overfitting_train_probe_rescored": None,
    "e7d_independent_test_rescored": None,
}


def fmt(value):
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        return f"{value:.3f}" if abs(value) < 10 else f"{value:.0f}"
    return "—" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def table(rows: dict, columns: list[str] | None) -> str:
    rows = {k: v for k, v in rows.items() if isinstance(v, dict)}
    if not rows:
        return "_no rows_\n"
    if columns is None:
        columns = []
        for v in rows.values():
            for key, val in v.items():
                if key not in columns and not isinstance(val, (dict, list)):
                    columns.append(key)
    columns = [c for c in columns if any(c in v for v in rows.values())]
    out = ["| config | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for label, v in rows.items():
        if "skipped" in v:
            out.append(
                f"| {fmt(label)} | skipped: {fmt(v['skipped'])} |" + " |" * (len(columns) - 1)
            )
            continue
        out.append(f"| {fmt(label)} | " + " | ".join(fmt(v.get(c)) for c in columns) + " |")
    return "\n".join(out) + "\n"


def main():
    corrected_ndcg = json.loads((RESULTS / "rescored_ndcg.json").read_text())["summary"]
    for name, columns in COLUMNS.items():
        path = RESULTS / f"{name}.json"
        if not path.exists():
            print(f"## {name}\n\n_not run_\n")
            continue
        data = json.loads(path.read_text())
        print(
            f"## {name}\n\nran_at: {data.get('ran_at')} · n = {data.get('n') or data.get('n_cases')}\n"
        )
        summary = data.get("summary", {})
        if name in corrected_ndcg:
            for arm, score in corrected_ndcg[name].items():
                summary[arm]["ndcg"] = score
            print(
                "The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.\n"
            )
        nested = {
            k: v
            for k, v in summary.items()
            if isinstance(v, dict) and v and all(isinstance(x, dict) for x in v.values())
        }
        flat = {k: v for k, v in summary.items() if k not in nested}
        if flat:
            print(table(flat, columns))
        for key, sub in nested.items():
            print(f"### {key}\n")
            print(table(sub, None))
        scalars = {k: v for k, v in summary.items() if not isinstance(v, dict)}
        if scalars:
            print("\n".join(f"* {k}: {fmt(v)}" for k, v in scalars.items()) + "\n")


if __name__ == "__main__":
    sys.exit(main())
