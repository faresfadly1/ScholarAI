"""Render report figures from the committed evaluation results and training logs.

    cd ml && uv run python plot_results.py

Reads ../apps/api/eval/results/e*.json and runs/<latest>/metrics.json; writes PNGs to
../apps/api/eval/results/charts/. Only plots numbers that exist in those files.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT.parent / "apps" / "api" / "eval" / "results"
OUT = RESULTS / "charts"
COLORS = ["#227557", "#5c7580", "#a77523", "#7b6c8b", "#b3564a", "#6b7759"]
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def load(name):
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def grouped_bars(title, rows: dict, metrics: list[str], filename: str, horizontal=True):
    labels = [k for k, v in rows.items() if isinstance(v, dict) and "skipped" not in v]
    if not labels:
        return
    fig, ax = plt.subplots(figsize=(8, 0.45 * len(labels) * len(metrics) / 2 + 1.8))
    height = 0.8 / len(metrics)
    for i, metric in enumerate(metrics):
        observed = [
            (j + i * height, rows[label][metric])
            for j, label in enumerate(labels)
            if rows[label].get(metric) is not None
        ]
        if not observed:
            continue
        positions, values = zip(*observed, strict=True)
        bars = ax.barh(positions, values, height=height, color=COLORS[i % len(COLORS)], label=metric)
        for bar, value in zip(bars, values, strict=True):
            ax.text(value + 0.005, bar.get_y() + bar.get_height() / 2, f"{value:.2f}", va="center",
                    fontsize=7)
    ax.set_yticks([j + height * (len(metrics) - 1) / 2 for j in range(len(labels))], labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.set_title(title)
    ax.legend(loc="lower right", fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / filename, dpi=160)
    plt.close(fig)
    print("wrote", filename)


def loss_curve():
    runs = sorted((p for p in (ROOT / "runs").glob("*") if (p / "metrics.json").exists()), reverse=True)
    if not runs:
        return
    metrics = json.loads((runs[0] / "metrics.json").read_text())
    fig, ax = plt.subplots(figsize=(7, 3.4))
    if metrics["train"]:
        ax.plot([p["iter"] for p in metrics["train"]], [p["loss"] for p in metrics["train"]],
                color=COLORS[0], alpha=0.55, linewidth=1, label="train loss (per report window)")
    if metrics["valid"]:
        ax.plot([p["iter"] for p in metrics["valid"]], [p["loss"] for p in metrics["valid"]],
                color=COLORS[2], marker="o", label="validation loss (50 examples)")
    ax.set_xlabel("iteration")
    ax.set_ylabel("cross-entropy (completion tokens only)")
    ax.set_title(f"QLoRA training — run {runs[0].name}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "finetune_loss.png", dpi=160)
    plt.close(fig)
    print("wrote finetune_loss.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if e1 := load("e1_chunking_embeddings"):
        grouped_bars("E1 — chunking strategy × embedding model (k = 5)", e1["summary"],
                     ["recall", "mrr"], "e1_chunking.png")
    if e2 := load("e2_reranking"):
        grouped_bars("E2 — before vs after cross-encoder reranking (k = 5)", e2["summary"],
                     ["precision", "recall", "mrr"], "e2_reranking.png")
    if e3 := load("e3_advanced_rag_retrieval"):
        grouped_bars("E3 — advanced RAG techniques, retrieval quality (k = 5)", e3["summary"],
                     ["recall", "mrr", "ndcg"], "e3_advanced_rag.png")
    if e4 := load("e4_prompt_engineering"):
        grouped_bars("E4 — basic vs advanced prompt (identical context)", e4["summary"],
                     ["answer_correct", "behavior_accuracy", "json_valid", "citation_precision"],
                     "e4_prompts.png")
    if e56 := load("e5_e6_basic_vs_advanced_rag_end_to_end"):
        grouped_bars("E5/E6 — basic vs advanced RAG, end to end", e56["summary"],
                     ["answer_correct", "behavior_accuracy", "citation_precision",
                      "abstention_accuracy_unanswerable"], "e5_e6_end_to_end.png")
    if e7 := load("e7_base_vs_finetuned_rescored"):
        rows = {k: v for k, v in e7["summary"].items() if k in {"base", "finetuned"}}
        grouped_bars("E7 — base vs fine-tuned on 101 held-out examples", rows,
                     ["task_success", "json_valid", "schema_valid", "citation_f1",
                      "abstain_correct", "fact_exact"], "e7_finetune.png")
    if e7d := load("e7d_independent_test_rescored"):
        rows = {k: e7d["summary"][k] for k in ("base", "finetuned")}
        grouped_bars("E7d - independent test (37 cases per model)", rows,
                     ["task_success", "json_valid", "citation_f1", "key_terms_hit"],
                     "e7d_independent.png")
    loss_curve()


if __name__ == "__main__":
    main()
