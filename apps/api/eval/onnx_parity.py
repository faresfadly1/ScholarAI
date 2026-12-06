"""Parity of the PyTorch-free encoders (KB_RUNTIME=onnx) with the PyTorch path used in E1–E8.

Same pinned checkpoints, two runtimes. Measured, not assumed:
  1. query vectors (bge-small, e5-small) for every evaluation question — cosine torch vs onnx;
  2. passage vectors for a fixed sample of indexed chunks;
  3. cross-encoder logits on each held-out question's fused candidate list, and whether the
     reranked top-5 order is identical;
  4. the frozen held-out retrieval test (eval/retrieval_test.yaml) with the selected default
     configuration under each runtime — metrics and identical top-5 citations per case.

    cd apps/api && .venv/bin/python eval/onnx_parity.py [int8]   # needs the local KB database
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import yaml
from sqlalchemy import select

API = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API))

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.genai import embeddings, rerank  # noqa: E402
from app.genai.evaluation import eval_retrieval_config  # noqa: E402
from app.genai.pipeline import PipelineConfig, retrieve  # noqa: E402
from app.models.knowledge import KbChunk  # noqa: E402

PRECISION = sys.argv[1] if len(sys.argv) > 1 else "fp32"  # fp32 | int8
OUT = API / (
    "eval/results/onnx_parity.json"
    if PRECISION == "fp32"
    else f"eval/results/onnx_parity_{PRECISION}.json"
)
MODELS = ["BAAI/bge-small-en-v1.5", "intfloat/e5-small-v2"]


def use(runtime: str):
    settings.kb_runtime = runtime
    settings.kb_onnx_precision = PRECISION
    embeddings.get_embedder.cache_clear()
    rerank._load_reranker.cache_clear()


def cos_stats(a: np.ndarray, b: np.ndarray) -> dict:
    cos = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return {
        "n": int(len(cos)),
        "cosine_min": round(float(cos.min()), 6),
        "cosine_mean": round(float(cos.mean()), 6),
        "max_abs_diff": round(float(np.abs(a - b).max()), 6),
    }


def main():
    questions = [
        c["question"] for c in yaml.safe_load((API / "eval/questions.yaml").read_text())["cases"]
    ]
    test = yaml.safe_load((API / "eval/retrieval_test.yaml").read_text())["cases"]
    questions += [c["question"] for c in test]
    with SessionLocal() as db:
        passages = [
            (f"{c.context_header}\n{c.text}" if c.context_header else c.text)
            for c in db.scalars(
                select(KbChunk)
                .where(KbChunk.strategy == "semantic", KbChunk.embedding_model == MODELS[0])
                .order_by(KbChunk.id)
                .limit(200)
            )
        ]
    report: dict = {
        "onnx_precision": PRECISION,
        "questions": len(questions),
        "passages": len(passages),
        "vectors": {},
    }

    vectors: dict = {}
    for runtime in ("torch", "onnx"):
        use(runtime)
        for model in MODELS:
            e = embeddings.get_embedder(model)
            t = time.perf_counter()
            q = np.array([e._encode([e.query_prefix + x], 1)[0] for x in questions])
            q_ms = (time.perf_counter() - t) * 1000 / len(questions)
            p = np.array(e.embed_passages(passages))
            vectors[(runtime, model)] = (q, p, round(q_ms, 1))
    for model in MODELS:
        tq, tp, tms = vectors[("torch", model)]
        oq, op, oms = vectors[("onnx", model)]
        report["vectors"][model] = {
            "query": cos_stats(tq, oq),
            "passage": cos_stats(tp, op),
            "query_ms_torch": tms,
            "query_ms_onnx": oms,
        }

    # 3. reranker logits on real candidate lists (fused hybrid candidates, torch retrieval)
    use("torch")
    cfg = PipelineConfig(model_variant="none", rerank=False, structured_data=False, candidate_k=30)
    cand_lists = []
    with SessionLocal() as db:
        for c in test:
            trace = {"timings_ms": {}}
            cands, _, rw = retrieve(db, c["question"], cfg, trace)
            cand_lists.append((rw["rewritten"], [f"{x.context_header}\n{x.text}" for x in cands]))
    logits = {}
    for runtime in ("torch", "onnx"):
        use(runtime)
        r = rerank.get_reranker()
        r._cache.clear()
        t = time.perf_counter()
        logits[runtime] = [r._predict([(q, p) for p in ps]) for q, ps in cand_lists]
        logits[f"{runtime}_ms_per_list"] = round((time.perf_counter() - t) * 1000 / len(test), 1)
    diffs = [
        abs(a - b)
        for la, lb in zip(logits["torch"], logits["onnx"], strict=True)
        for a, b in zip(la, lb, strict=True)
    ]
    same_top5 = sum(
        list(np.argsort(-np.array(a))[:5]) == list(np.argsort(-np.array(b))[:5])
        for a, b in zip(logits["torch"], logits["onnx"], strict=True)
    )
    report["reranker"] = {
        "lists": len(cand_lists),
        "pairs": len(diffs),
        "max_abs_logit_diff": round(max(diffs), 6),
        "mean_abs_logit_diff": round(statistics.mean(diffs), 7),
        "identical_top5_order": f"{same_top5}/{len(cand_lists)}",
        "ms_per_30_candidates_torch": logits["torch_ms_per_list"],
        "ms_per_30_candidates_onnx": logits["onnx_ms_per_list"],
    }

    # 4. frozen held-out retrieval test, selected default configuration, each runtime
    cases = [{**c, "type": "factual", "difficulty": "held_out"} for c in test]
    default = PipelineConfig(model_variant="none", structured_data=False, external_data=False)
    per_runtime = {}
    with SessionLocal() as db:
        for runtime in ("torch", "onnx"):
            use(runtime)
            summary, rows = eval_retrieval_config(db, cases, default, 5, f"default|{runtime}")
            per_runtime[runtime] = (summary, rows)
    same = sum(
        a["top_citations"] == b["top_citations"]
        for a, b in zip(per_runtime["torch"][1], per_runtime["onnx"][1], strict=True)
    )
    report["retrieval_test"] = {
        "cases": len(cases),
        "torch": per_runtime["torch"][0],
        "onnx": per_runtime["onnx"][0],
        "identical_top5_citations": f"{same}/{len(cases)}",
    }
    report["onnx_revisions"] = {
        m: rev
        for m, (rev, _, _) in __import__(
            "app.genai.onnx_encoders", fromlist=["x"]
        ).ONNX_MODELS.items()
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
