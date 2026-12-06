"""Choose between the two int8 quantisations of the encoders on the DEVELOPMENT questions only.

    cd apps/api && .venv/bin/python eval/onnx_int8_select.py PER_TENSOR_DIR PER_CHANNEL_DIR

Both directories come from ``ml/quantize_encoders.py`` (with and without ``--per-tensor``). The
frozen held-out retrieval test is not used here; ``eval/onnx_parity.py int8`` reports it for the
chosen set afterwards. Criterion, fixed before looking: fidelity to the PyTorch models every
experiment used (bge query-vector cosine), provided no development retrieval metric falls below
PyTorch.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml

API = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API))

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.genai import embeddings, rerank  # noqa: E402
from app.genai.evaluation import eval_retrieval_config  # noqa: E402
from app.genai.pipeline import PipelineConfig  # noqa: E402

OUT = API / "eval/results/onnx_int8_dev_selection.json"
METRICS = ["precision", "hit", "recall", "mrr", "ndcg"]


def use(runtime: str, int8_dir: str | None = None):
    settings.kb_runtime = runtime
    settings.kb_onnx_precision = "int8"
    if int8_dir:
        settings.kb_onnx_int8_dir = int8_dir
    embeddings.get_embedder.cache_clear()
    rerank._load_reranker.cache_clear()


def main():
    variants = {"per_tensor": sys.argv[1], "per_channel": sys.argv[2]}
    cases = [
        {**c, "type": c.get("type", "factual")}
        for c in yaml.safe_load((API / "eval/questions.yaml").read_text())["cases"]
        if c.get("relevant")
    ]
    questions = [c["question"] for c in cases]
    default = PipelineConfig(model_variant="none", structured_data=False, external_data=False)

    def bge_queries():
        e = embeddings.get_embedder("BAAI/bge-small-en-v1.5")
        return np.array([e.embed_query(q) for q in questions])

    report: dict = {"split": "eval/questions.yaml (development)", "cases": len(cases)}
    with SessionLocal() as db:
        use("torch")
        summary, torch_rows = eval_retrieval_config(db, cases, default, 5, "dev|torch")
        report["torch"] = {k: summary[k] for k in METRICS}
        reference = bge_queries()
        for name, folder in variants.items():
            use("onnx", folder)
            summary, rows = eval_retrieval_config(db, cases, default, 5, f"dev|{name}")
            cos = (reference * bge_queries()).sum(1)
            same = sum(a["top_citations"] == b["top_citations"] for a, b in zip(torch_rows, rows))
            report[name] = {
                **{k: summary[k] for k in METRICS},
                "bge_query_cosine_min": round(float(cos.min()), 4),
                "bge_query_cosine_mean": round(float(cos.mean()), 4),
                "identical_top5_citations": f"{same}/{len(cases)}",
                "no_metric_below_torch": all(summary[k] >= report["torch"][k] for k in METRICS),
            }
    eligible = [n for n in variants if report[n]["no_metric_below_torch"]]
    report["chosen"] = max(eligible, key=lambda n: report[n]["bge_query_cosine_min"], default=None)
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
