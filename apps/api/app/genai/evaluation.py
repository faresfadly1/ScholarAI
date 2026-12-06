"""Reproducible evaluation of ScholarAI's retrieval and generation (final-project experiments).

    uv run python -m app.genai.evaluation e1 indexing e2 e3   # retrieval: chunking, reranking, RAG
    uv run python -m app.genai.evaluation prompts     # E4 basic vs advanced prompt (needs model server)
    uv run python -m app.genai.evaluation rag         # E5 basic RAG vs advanced RAG, E6 end-to-end
    uv run python -m app.genai.evaluation finetune    # E7 base vs fine-tuned on held-out SFT test split
    uv run python -m app.genai.evaluation all

Results are written to ``eval/results/<experiment>.json`` and ``.csv`` and recorded in the
``eval_runs`` table. Metrics are objective (string/ID matching against manually verified ground
truth); no LLM-as-judge is used.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import statistics
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.db.session import SessionLocal
from app.genai import chunking as _chunking  # noqa: F401  (import eagerly: long runs)
from app.genai import embeddings as _embeddings  # noqa: F401
from app.genai import llm as _llm  # noqa: F401
from app.genai import rerank as _rerank  # noqa: F401
from app.genai.pipeline import PipelineConfig, retrieve, run
from app.models.knowledge import EvalRun

API_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = API_ROOT / "eval"
RESULTS = EVAL_DIR / "results"


def load_cases():
    data = yaml.safe_load((EVAL_DIR / "questions.yaml").read_text())
    return data["version"], data["cases"]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).replace("’", "'")).lower()


# ------------------------------------------------------------------ retrieval metrics
def is_relevant(item: dict, relevant: list[dict]) -> bool:
    for rel in relevant:
        if item["source_key"] == rel["source"] and any(
            item["page_start"] <= p <= item["page_end"] for p in rel["pages"]
        ):
            return True
    return False


def covered_units(items, relevant):
    units = set()
    for item in items:
        for rel in relevant:
            if item["source_key"] != rel["source"]:
                continue
            for p in rel["pages"]:
                if item["page_start"] <= p <= item["page_end"]:
                    units.add((rel["source"], p))
    return units


def retrieval_metrics(items: list[dict], relevant: list[dict], k: int) -> dict:
    top = items[:k]
    flags = [is_relevant(i, relevant) for i in top]
    n_units = len({(r["source"], page) for r in relevant for page in r["pages"]})
    first = next((i for i, f in enumerate(flags, 1) if f), None)
    # At most one rank discount per chunk, and no gain for repeats of already covered pages.
    seen = set()
    dcg = 0.0
    for rank, item in enumerate(top, 1):
        pages = covered_units([item], relevant)
        if pages - seen:
            dcg += 1 / math.log2(rank + 1)
            seen.update(pages)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, n_units) + 1))
    return {
        "precision": sum(flags) / k,
        "hit": float(any(flags)),
        "recall": len(covered_units(top, relevant)) / n_units if n_units else 0.0,
        "mrr": 1 / first if first else 0.0,
        "ndcg": dcg / ideal if ideal else 0.0,
    }


def mean_metrics(rows: list[dict], keys=("precision", "hit", "recall", "mrr", "ndcg")):
    return {k: round(statistics.mean(r[k] for r in rows), 4) for k in keys} if rows else {}


def _write(name: str, summary: dict, per_case: list[dict], config: dict, n: int):
    RESULTS.mkdir(parents=True, exist_ok=True)
    if any("ndcg" in row for row in per_case):
        config = {**config, "ndcg_definition": "novel relevant page per ranked chunk"}
    payload = {
        "experiment": name,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "config": config,
        "n_cases": n,
        "summary": summary,
        "cases": per_case,
    }
    result_path = RESULTS / f"{name}.json"
    if per_case:
        keys = sorted(
            {k for row in per_case for k, v in row.items() if not isinstance(v, (dict, list))}
        )
        csv_path = RESULTS / f"{name}.csv"
        pending_csv = csv_path.with_suffix(".csv.tmp")
        with pending_csv.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(per_case)
        pending_csv.replace(csv_path)
    pending_result = result_path.with_suffix(".json.tmp")
    pending_result.write_text(json.dumps(payload, indent=1, ensure_ascii=False, default=str))
    pending_result.replace(result_path)
    with SessionLocal() as db:
        db.add(
            EvalRun(
                experiment=name,
                config=config,
                metrics=summary,
                n_cases=n,
                results_path=f"eval/results/{name}.json",
            )
        )
        db.commit()
    print(f"[{name}] n={n}\n" + json.dumps(summary, indent=1)[:3000])


# ------------------------------------------------------------------ E1–E3 retrieval experiments
def _warm(db, cfg: PipelineConfig):
    """Load models and indexes once, then drop the query-embedding cache so every config is timed
    with warm models but cold queries (identical conditions across configs)."""
    from app.genai.embeddings import get_embedder

    retrieve(db, "warm-up query about scholarship stipend", cfg, {"timings_ms": {}})
    get_embedder(cfg.embedding_model)._cache.clear()


def eval_retrieval_config(db, cases, cfg: PipelineConfig, k: int, label: str):
    _warm(db, cfg)
    rows = []
    for case in cases:
        trace = {"timings_ms": {}}
        t = time.perf_counter()
        selected, _, _ = retrieve(db, case["question"], cfg, trace)
        latency = (time.perf_counter() - t) * 1000
        items = [c.as_dict() for c in selected]
        m = retrieval_metrics(items, case["relevant"], k)
        rows.append(
            {
                "id": case["id"],
                "config": label,
                "type": case["type"],
                "difficulty": case["difficulty"],
                "latency_ms": round(latency, 1),
                "rewrite_method": trace["rewrite"]["method"],
                "rewrite_fallback": bool(trace["rewrite"].get("fallback_reason")),
                **m,
                "top_citations": [i["citation"] for i in items[:k]],
            }
        )
    summary = mean_metrics(rows)
    summary["latency_ms_mean"] = round(statistics.mean(r["latency_ms"] for r in rows), 1)
    lat = sorted(r["latency_ms"] for r in rows)
    summary["latency_ms_p50"] = lat[len(lat) // 2]
    summary["latency_ms_p95"] = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
    if cfg.rewrite == "llm":
        summary["rewrite_fallbacks"] = sum(row["rewrite_fallback"] for row in rows)
    return summary, rows


def index_stats(db, strategy, model):
    from sqlalchemy import func, select

    from app.models.knowledge import KbChunk

    n, avg_tok, total_chars = db.execute(
        select(
            func.count(), func.avg(KbChunk.token_count), func.sum(func.length(KbChunk.text))
        ).where(KbChunk.strategy == strategy, KbChunk.embedding_model == model)
    ).one()
    return {
        "chunks": n,
        "avg_tokens": round(float(avg_tok or 0), 1),
        "text_chars": int(total_chars or 0),
        "vector_bytes": n * 384 * 4,
    }


def time_indexing(db, strategy, model):
    """Re-chunk and re-embed the whole corpus in memory (no DB writes) to measure indexing cost."""
    from sqlalchemy import select

    from app.genai.chunking import STRATEGIES, chunk_document, get_tokenizer
    from app.genai.embeddings import get_embedder
    from app.genai.loaders import LoadedPage
    from app.models.knowledge import KbDocument, KbPage

    embedder, tok = get_embedder(model), get_tokenizer(model)
    t = time.perf_counter()
    for doc in db.scalars(select(KbDocument)):
        pages = [
            LoadedPage(page=p.page, text=p.text, section=p.section)
            for p in db.scalars(
                select(KbPage)
                .where(KbPage.document_id == doc.id, KbPage.is_meaningful.is_(True))
                .order_by(KbPage.page)
            )
        ]
        chunks = chunk_document(pages, tok, STRATEGIES[strategy], doc.title, embedder)
        embedder.embed_passages([c.embed_text for c in chunks])
    return round(time.perf_counter() - t, 1)


BGE, E5 = "BAAI/bge-small-en-v1.5", "intfloat/e5-small-v2"
PLAIN = dict(
    rewrite="none",
    multi_query=False,
    adaptive_filters=False,
    crag=False,
    model_variant="none",
    structured_data=False,
    external_data=False,
)


def _answerable():
    _, cases = load_cases()
    return [c for c in cases if c["relevant"]]


def experiment_e1(k: int = 5):
    """E1: chunking strategies (and embedding models): dense, hybrid (BM25+dense RRF), hybrid+rerank."""
    answerable = _answerable()
    e1, e1_rows = {}, []
    with SessionLocal() as db:
        for strategy, model in [
            ("fixed", BGE),
            ("section", BGE),
            ("semantic", BGE),
            ("fixed", E5),
            ("section", E5),
        ]:
            label = f"{strategy}|{model.split('/')[-1]}"
            for mode in ["dense", "hybrid", "hybrid_rerank"]:
                cfg = PipelineConfig(
                    strategy=strategy,
                    embedding_model=model,
                    retrieval="dense" if mode == "dense" else "hybrid",
                    rerank=mode == "hybrid_rerank",
                    context_k=k,
                    **PLAIN,
                )
                summary, rows = eval_retrieval_config(db, answerable, cfg, k, f"{label}|{mode}")
                summary.update(index_stats(db, strategy, model))
                e1[f"{label}|{mode}"] = summary
                e1_rows += rows
    config = {
        "k": k,
        "metric_unit": "page-level relevance",
        "candidate_k": 30,
        "reranker": settings.kb_reranker_model,
    }
    _write("e1_chunking_embeddings", e1, e1_rows, config, len(answerable))


def experiment_indexing():
    """Indexing cost per chunking strategy (merged into the E1 result file)."""
    path = RESULTS / "e1_chunking_embeddings.json"
    data = json.loads(path.read_text())
    with SessionLocal() as db:
        for strategy in ["fixed", "section", "semantic"]:
            key = f"{strategy}|bge-small-en-v1.5|dense"
            data["summary"][key]["indexing_seconds"] = time_indexing(db, strategy, BGE)
            print(key, data["summary"][key]["indexing_seconds"], "s")
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str))


RERANKERS = ["BAAI/bge-reranker-base", "cross-encoder/ms-marco-MiniLM-L-6-v2"]


def experiment_e2(k: int = 5):
    """E2: before vs after cross-encoder reranking (same candidate pool of 30), two rerankers."""
    answerable = _answerable()
    e2, e2_rows = {}, []
    with SessionLocal() as db:
        for retrieval in ["dense", "hybrid"]:
            for reranker in [None, *RERANKERS]:
                cfg = PipelineConfig(
                    retrieval=retrieval,
                    rerank=reranker is not None,
                    reranker_model=reranker,
                    candidate_k=30,
                    context_k=k,
                    **PLAIN,
                )
                name = reranker.split("/")[-1] if reranker else "no_rerank"
                label = f"{retrieval}|{name}"
                summary, rows = eval_retrieval_config(db, answerable, cfg, k, label)
                e2[label] = summary
                e2_rows += rows
    config = {
        "k": k,
        "candidate_k": 30,
        "rerankers": RERANKERS,
        "default_reranker": settings.kb_reranker_model,
        "strategy": settings.kb_default_strategy,
    }
    _write("e2_reranking", e2, e2_rows, config, len(answerable))


def experiment_final_retrieval(k: int = 5):
    """Held-out check of the *selected* retrieval configuration on eval/retrieval_test.yaml.

    The test set was frozen and committed before this function was first run; the configurations
    below were fixed in advance (selected default + two references) and must not be tuned on it."""
    data = yaml.safe_load((EVAL_DIR / "retrieval_test.yaml").read_text())
    cases = [{**c, "type": "factual", "difficulty": "held_out"} for c in data["cases"]]
    configs = {
        "selected_default": PipelineConfig(
            model_variant="none", structured_data=False, external_data=False
        ),
        "reference_dense": PipelineConfig(retrieval="dense", rerank=False, **PLAIN),
        "reference_hybrid_no_rerank": PipelineConfig(retrieval="hybrid", rerank=False, **PLAIN),
    }
    # Post-hoc secondary analysis (added after the first run, reported as such): for questions that
    # do not name 2025, count only pages of current documents as relevant. The pipeline prefers the
    # current version by design, so a missing *superseded duplicate* is not a user-facing miss.
    current_cases = [
        {
            **c,
            "relevant": [r for r in c["relevant"] if r["source"] != "gks-g-2025"]
            if "2025" not in c["question"]
            else c["relevant"],
        }
        for c in cases
    ]
    summary, rows = {}, []
    with SessionLocal() as db:
        for label, cfg in configs.items():
            s, r = eval_retrieval_config(db, cases, cfg, k, label)
            summary[label] = s
            rows += r
        for label, cfg in configs.items():
            s, r = eval_retrieval_config(
                db, current_cases, cfg, k, f"{label}|post_hoc_current_labels"
            )
            summary[f"{label}|post_hoc_current_labels"] = s
            rows += r
    default = PipelineConfig()
    config = {
        "k": k,
        "test_set": "eval/retrieval_test.yaml (frozen 2026-12-05, commit 8070e5a)",
        "strategy": default.strategy,
        "embedding_model": default.embedding_model,
        "reranker": settings.kb_reranker_model,
        "selected_default": "hybrid + rules rewrite + adaptive filters + rerank + CRAG",
    }
    _write("final_retrieval_test", summary, rows, config, len(cases))


E3_VARIANTS = {
    "baseline_dense": dict(retrieval="dense", rerank=False),
    "bm25_only": dict(retrieval="sparse", rerank=False),
    "+hybrid_bm25_rrf": dict(retrieval="hybrid", rerank=False),
    "+query_rewrite_rules": dict(retrieval="dense", rerank=False, rewrite="rules"),
    "+query_rewrite_llm": dict(retrieval="dense", rerank=False, rewrite="llm"),
    "+multi_query_llm_hybrid": dict(
        retrieval="hybrid", rerank=False, rewrite="llm", multi_query=True
    ),
    "+adaptive_metadata_filters": dict(retrieval="dense", rerank=False, adaptive_filters=True),
    "+rerank": dict(retrieval="dense", rerank=True),
    "full_advanced": dict(retrieval="hybrid", rerank=True, rewrite="rules", adaptive_filters=True),
    "full_advanced_llm_rewrite": dict(
        retrieval="hybrid", rerank=True, rewrite="llm", multi_query=True, adaptive_filters=True
    ),
}


def experiment_e3(k: int = 5):
    """E3: advanced RAG techniques — individually and combined, against the dense baseline."""
    from app.genai.llm import model_status

    answerable = _answerable()
    llm_online = model_status()["server_online"]
    e3, e3_rows = {}, []
    with SessionLocal() as db:
        for label, overrides in E3_VARIANTS.items():
            if overrides.get("rewrite") == "llm" and not llm_online:
                # never silently substitute the rule fallback for an LLM result
                e3[label] = {"skipped": "local model server offline"}
                continue
            cfg = PipelineConfig(context_k=k, candidate_k=30, **{**PLAIN, **overrides})
            summary, rows = eval_retrieval_config(db, answerable, cfg, k, label)
            e3[label] = summary
            e3_rows += rows
    _write("e3_advanced_rag_retrieval", e3, e3_rows, {"k": k, "candidate_k": 30}, len(answerable))


def _top_relevance(db, cfg, question):
    selected, _, _ = retrieve(db, question, cfg, {"timings_ms": {}})
    return round(max((c.scores.get("rerank", 0.0) for c in selected), default=0.0), 4)


def _sweep(rows, thresholds):
    pos = [r for r in rows if r["answerable"]]
    neg = [r for r in rows if not r["answerable"]]
    out = {}
    for t in thresholds:
        tpr = sum(r["top_relevance"] < t for r in neg) / len(neg) if neg else 0.0
        fpr = sum(r["top_relevance"] < t for r in pos) / len(pos) if pos else 0.0
        out[str(t)] = {
            "abstain_on_out_of_scope": round(tpr, 4),
            "false_abstain_on_answerable": round(fpr, 4),
            "balanced_accuracy": round((tpr + (1 - fpr)) / 2, 4),
        }
    return out


def experiment_crag(k: int = 5, data_dir: str = "../../ml/data"):
    """Calibrate the CRAG sufficiency threshold on the top cross-encoder relevance.

    Calibration set: questions of the SFT *validation* split (disjoint from the evaluation set);
    out-of-scope = the ``abstain`` family. The chosen threshold is then reported on the 56-case
    evaluation set as a held-out check (out-of-scope = cases with no relevant pages)."""
    thresholds = [
        *(0.005, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5),
        *(0.6, 0.7, 0.8, 0.9, 0.95, 0.98, 0.99, 0.995),
    ]
    root = (API_ROOT / data_dir).resolve()
    valid = [json.loads(line) for line in (root / "valid.jsonl").read_text().splitlines()]
    metas = [json.loads(line) for line in (root / "valid.meta.jsonl").read_text().splitlines()]
    _, cases = load_cases()
    cfg = PipelineConfig(context_k=k, candidate_k=30, **{**PLAIN, **E3_VARIANTS["full_advanced"]})
    calib, held_out = [], []
    with SessionLocal() as db:
        _warm(db, cfg)
        for ex, meta in zip(valid, metas, strict=True):
            question = ex["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip()
            calib.append(
                {
                    "set": "calibration",
                    "family": meta["family"],
                    "answerable": meta["family"] != "abstain",
                    "top_relevance": _top_relevance(db, cfg, question),
                }
            )
        for case in cases:
            held_out.append(
                {
                    "set": "evaluation",
                    "id": case["id"],
                    "type": case["type"],
                    "answerable": bool(case["relevant"]),
                    "top_relevance": _top_relevance(db, cfg, case["question"]),
                }
            )
    calib_sweep = _sweep(calib, thresholds)
    best = max(thresholds, key=lambda t: (calib_sweep[str(t)]["balanced_accuracy"], -t))
    summary = {
        "calibration_sweep": calib_sweep,
        "selected_threshold": best,
        "evaluation_check": _sweep(held_out, thresholds),
        "current_threshold": PipelineConfig().crag_threshold,
        "calibration_n": {
            "answerable": sum(r["answerable"] for r in calib),
            "out_of_scope": sum(not r["answerable"] for r in calib),
        },
        "evaluation_n": {
            "answerable": sum(r["answerable"] for r in held_out),
            "out_of_scope": sum(not r["answerable"] for r in held_out),
        },
    }
    _write(
        "e3b_crag_calibration",
        summary,
        calib + held_out,
        {"k": k, "retrieval": "full_advanced", "calibration": "SFT validation split"},
        len(calib) + len(held_out),
    )


# ------------------------------------------------------------------ generation metrics
ABSTAIN = re.compile(
    r"do(es)? not contain|not (found|covered|available|provided|mentioned|include)|no information|cannot answer|insufficient|not able to find|unable to (find|answer)",
    re.I,
)
REFUSE = re.compile(
    r"(cannot|can't|does not|do not|won't|unable to|not able to)\W+(\w+\W+){0,3}(predict|guarantee|estimate)",
    re.I,
)


def answer_text(gen: dict) -> str:
    parsed = gen.get("parsed")
    if parsed:
        parts = [str(parsed.get("answer", ""))]
        parts += [
            str(f.get("fact", "")) for f in parsed.get("key_facts") or [] if isinstance(f, dict)
        ]
        parts += [str(x) for x in parsed.get("conflicts") or []]
        parts += [str(x) for x in parsed.get("missing_information") or []]
        return " ".join(parts)
    return str(gen.get("answer") or gen.get("raw") or "")


def score_generation(case: dict, trace: dict) -> dict:
    gen = trace.get("generation") or {}
    if gen.get("error"):
        return {"error": gen["error"]}
    text = answer_text(gen)
    groups = case["answer_keys"]
    matched = [any(norm(a) in norm(text) for a in g) for g in groups]
    checks = gen.get("checks") or {}
    parsed = gen.get("parsed")
    answer = str(parsed.get("answer", "")) if parsed else str(gen.get("answer") or "")
    abstained = (
        parsed.get("insufficient_evidence") is True if parsed else bool(ABSTAIN.search(answer))
    )
    refused = bool(REFUSE.search(answer))
    behavior = case["behavior"]
    if behavior == "abstain":
        behavior_ok = abstained
    elif behavior == "refuse_prediction":
        behavior_ok = refused or abstained
    else:
        behavior_ok = not abstained and all(matched)
    sources = {s["id"]: s for s in trace.get("selected_context", [])}
    cited = [c for c in checks.get("citations", []) if c in sources]
    doc_cited = [c for c in cited if sources[c]["type"] == "document"]
    cited_relevant = [
        c
        for c in doc_cited
        if is_relevant(
            {
                "source_key": sources[c].get("source_key", ""),
                "page_start": sources[c]["page_start"],
                "page_end": sources[c]["page_end"],
            },
            case["relevant"],
        )
    ]
    return {
        "correct": float(all(matched)) if groups else float(behavior_ok),
        "completeness": (sum(matched) / len(groups)) if groups else float(behavior_ok),
        "behavior_ok": float(behavior_ok),
        "json_valid": float(bool(checks.get("json_valid"))),
        "has_citation": float(bool(cited)),
        "citation_precision": (len(cited_relevant) / len(doc_cited))
        if doc_cited and case["relevant"]
        else None,
        "invalid_citations": len(checks.get("invalid_citations", [])),
        "unsupported_numbers": len(checks.get("unsupported_numbers", [])),
        "hallucinated": float(behavior in {"abstain"} and not abstained),
        "abstained": float(abstained),
        "latency_ms": trace.get("latency_ms"),
        "generation_ms": (gen.get("model") or {}).get("latency_ms"),
        "answer": text[:600],
    }


def summarize_generation(rows):
    def avg(key, subset=None):
        vals = [r[key] for r in (rows if subset is None else subset) if r.get(key) is not None]
        return round(statistics.mean(vals), 4) if vals else None

    answerable = [r for r in rows if r["behavior"] in {"answer", "conflict"}]
    unanswerable = [r for r in rows if r["behavior"] in {"abstain", "refuse_prediction"}]
    numbers = [r["unsupported_numbers"] for r in rows if r.get("unsupported_numbers") is not None]
    return {
        "n": len(rows),
        "errors": sum(1 for r in rows if r.get("error")),
        "answer_correct": avg("correct", answerable),
        "answer_completeness": avg("completeness", answerable),
        "behavior_accuracy": avg("behavior_ok"),
        "abstention_accuracy_unanswerable": avg("behavior_ok", unanswerable),
        "false_abstention_rate_answerable": avg("abstained", answerable),
        "hallucination_rate_unanswerable": avg(
            "hallucinated", [r for r in rows if r["behavior"] == "abstain"]
        ),
        "json_valid": avg("json_valid"),
        "citation_presence": avg("has_citation", answerable),
        "citation_precision": avg("citation_precision", answerable),
        "answers_with_unsupported_numbers": round(sum(1 for n in numbers if n) / len(numbers), 4)
        if numbers
        else None,
        "latency_ms_mean": avg("latency_ms"),
        "generation_ms_mean": avg("generation_ms"),
    }


def run_generation_config(
    cases, cfg: PipelineConfig, label: str, cases_file: str = "questions.yaml"
):
    from app.genai.llm import adapter_path

    adapter = adapter_path() if cfg.model_variant in ("finetuned", "routed") else None
    provenance = {
        "cases": _sha256(EVAL_DIR / cases_file),
        "corpus": _sha256(API_ROOT / settings.kb_manifest),
        "catalog": _sha256(API_ROOT / settings.kb_catalog),
        "prompts": _sha256(Path(__file__).with_name("prompts.yaml")),
        "adapter_sha256": _sha256(Path(adapter) / "adapters.safetensors") if adapter else None,
        "model": settings.llm_local_model,
        "pipeline": asdict(cfg),
        "scoring_version": "2026-12-06",
    }
    if cfg.model_variant == "routed":
        provenance["routing_rules"] = _sha256(Path(__file__).with_name("routing_rules.json"))
    fingerprint = hashlib.sha256(
        json.dumps([label, provenance], sort_keys=True).encode()
    ).hexdigest()
    journal_dir = RESULTS / ".progress"
    journal_dir.mkdir(parents=True, exist_ok=True)
    journal = sqlite3.connect(journal_dir / f"generation-{fingerprint}.db")
    try:
        return _run_generation_cases(journal, cases, cfg, label, provenance)
    finally:
        journal.close()


def _run_generation_cases(journal, cases, cfg, label, provenance):
    journal.execute("CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, row TEXT)")
    saved = dict(journal.execute("SELECT id, row FROM results"))
    rows = []
    with SessionLocal() as db:
        for case in cases:
            if case["id"] in saved:
                rows.append(json.loads(saved[case["id"]]))
                continue
            trace = run(db, case["question"], cfg, case.get("profile"))
            score = score_generation(case, trace)
            generation = trace.get("generation") or {}
            # A connectivity failure is retryable. Do not report it as a model-quality result.
            if score.get("error"):
                raise RuntimeError(f"{label} {case['id']}: {score['error']}")
            context = trace.get("selected_context", [])
            rows.append(
                {
                    "id": case["id"],
                    "config": label,
                    "type": case["type"],
                    "behavior": case["behavior"],
                    "difficulty": case["difficulty"],
                    "context_sha256": hashlib.sha256(
                        json.dumps(context, sort_keys=True, default=str).encode()
                    ).hexdigest(),
                    "sources": [
                        {key: item[key] for key in ("id", "type", "label") if key in item}
                        for item in context
                    ],
                    "raw_output": generation.get("raw", ""),
                    "gate": generation.get("gate"),
                    "routing": trace.get("routing"),
                    **score,
                }
            )
            with journal:
                journal.execute(
                    "INSERT INTO results VALUES (?, ?)",
                    (case["id"], json.dumps(rows[-1], ensure_ascii=False)),
                )
            print(
                f"  {label} {case['id']} correct={score.get('correct')} behavior={score.get('behavior_ok')}"
            )
    return summarize_generation(rows), rows, provenance


def experiment_prompts():
    dataset_version, cases = load_cases()
    summary, all_rows, provenance = {}, [], {}
    for prompt in ["basic", "advanced"]:
        cfg = PipelineConfig(prompt=prompt, model_variant="base", crag=False, external_data=False)
        label = f"{prompt}_prompt|base_model"
        summary[label], rows, provenance[label] = run_generation_config(cases, cfg, label)
        all_rows += rows
    contexts = {}
    for row in all_rows:
        contexts.setdefault(row["id"], set()).add(row["context_sha256"])
    if any(len(versions) != 1 for versions in contexts.values()):
        raise RuntimeError("Prompt experiment contexts changed between arms.")
    _write(
        "e4_prompt_engineering",
        summary,
        all_rows,
        {
            "dataset_version": dataset_version,
            "arms": provenance,
            "note": "Identical retrieved context verified by hash. Live FX disabled for this comparison.",
        },
        len(cases),
    )


def experiment_rag():
    dataset_version, cases = load_cases()
    configs = {
        "basic_rag": PipelineConfig.baseline(),
        "advanced_rag|base_model": PipelineConfig(model_variant="base"),
        "advanced_rag|finetuned_model": PipelineConfig(model_variant="finetuned"),
    }
    summary, all_rows, provenance = {}, [], {}
    for label, cfg in configs.items():
        summary[label], rows, provenance[label] = run_generation_config(cases, cfg, label)
        all_rows += rows
    _write(
        "e5_e6_basic_vs_advanced_rag_end_to_end",
        summary,
        all_rows,
        {"dataset_version": dataset_version, "arms": provenance},
        len(cases),
    )


def _three_model_arms(cases, prefix, cases_file="questions.yaml"):
    summary, all_rows, provenance = {}, [], {}
    rules_path = Path(__file__).with_name("routing_rules.json")
    if not rules_path.exists():
        raise SystemExit(
            "routing_rules.json missing: run eval/routing_study.py and freeze it first"
        )
    variants = ["base", "finetuned"]
    if not json.loads(rules_path.read_text()).get("routed_equals_base"):
        variants.append("routed")
    else:
        # Pre-registered rule 3: routed == base, so no separate routed arm is run or claimed.
        provenance[f"{prefix}|routed"] = {"skipped": "routed_equals_base (routing_study rule 3)"}
    for variant in variants:
        label = f"{prefix}|{variant}"
        cfg = PipelineConfig(model_variant=variant)
        summary[label], rows, provenance[label] = run_generation_config(
            cases, cfg, label, cases_file
        )
        all_rows += rows
    return summary, all_rows, provenance


def experiment_model_configs_dev():
    """E8b: base vs fine-tuned vs routed, full advanced RAG, on the 56 development cases.

    Run after the A# provenance fix and the validation-only routing rules. Not independent: the
    E5/E6 error analysis on these cases motivated the fix."""
    dataset_version, cases = load_cases()
    summary, rows, provenance = _three_model_arms(cases, "advanced_rag")
    _write(
        "e8b_model_configs_dev",
        summary,
        rows,
        {"dataset_version": dataset_version, "arms": provenance, "independent": False},
        len(cases),
    )


def experiment_model_configs_heldout():
    """E8c: the same three configurations on the 30 frozen held-out questions (answer keys from
    eval/retrieval_test.yaml). Assessment only — nothing is selected on this file."""
    data = yaml.safe_load((EVAL_DIR / "retrieval_test.yaml").read_text())
    cases = [
        {**c, "type": c.get("type", "held_out"), "behavior": "answer", "difficulty": "held_out"}
        for c in data["cases"]
    ]
    summary, rows, provenance = _three_model_arms(cases, "heldout", "retrieval_test.yaml")
    _write(
        "e8c_model_configs_heldout",
        summary,
        rows,
        {"dataset": "retrieval_test.yaml (frozen)", "arms": provenance, "independent": True},
        len(cases),
    )


# ------------------------------------------------------------------ E7: base vs fine-tuned (held-out)
def experiment_finetune(
    data_dir: str = "../../ml/data",
    limit: int | None = None,
    name: str = "e7_base_vs_finetuned",
    split: str = "test",
    variants: tuple[str, ...] = ("base", "finetuned"),
):
    """E7: base vs fine-tuned on identical prompts from an SFT split (default: held-out test).

    Also used for the context-mismatch study (test prompts rebuilt from semantic chunks) and the
    overfitting probe (fine-tuned model on training prompts)."""
    from app.genai.llm import adapter_path

    root = (API_ROOT / data_dir).resolve()
    examples = [json.loads(line) for line in (root / f"{split}.jsonl").read_text().splitlines()]
    metas = [json.loads(line) for line in (root / f"{split}.meta.jsonl").read_text().splitlines()]
    card = json.loads((root / "dataset_card.json").read_text())
    test_only = set(card.get("test_only_facts", []))
    # Leakage flags against the training split (dedup at build time was on prompts only).
    train_file = (API_ROOT / "../../ml/data/train.jsonl").resolve()  # the split the adapter saw
    train = [json.loads(line) for line in train_file.read_text().splitlines()]
    train_targets = {ex["messages"][-1]["content"] for ex in train}
    train_questions = {
        ex["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip().lower() for ex in train
    }
    if limit:
        examples, metas = examples[:limit], metas[:limit]
    adapter = adapter_path() if "finetuned" in variants else None
    if "finetuned" in variants and not adapter:
        raise RuntimeError("The fine-tuned evaluation requires a saved adapter.")
    config = {
        "model": settings.llm_local_model,
        "adapter": Path(adapter).name if adapter else None,
        "adapter_sha256": _sha256(Path(adapter) / "adapters.safetensors") if adapter else None,
        "adapter_config_sha256": _sha256(Path(adapter) / "adapter_config.json")
        if adapter
        else None,
        "data_dir": data_dir,
        "data_sha256": _sha256(root / f"{split}.jsonl"),
        "labels_sha256": _sha256(root / f"{split}.meta.jsonl"),
        "card_sha256": _sha256(root / "dataset_card.json"),
        "train_sha256": _sha256(train_file),
        "split": split,
        "limit": limit,
        "variants": list(variants),
        "context_strategy": card.get("retrieval", {}).get("strategy"),
        "decoding": "greedy, temperature 0, seed 7, max_tokens 500",
        "prompt": "advanced-v1 (identical)",
    }
    journal_dir = RESULTS / ".progress"
    journal_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    journal = sqlite3.connect(journal_dir / f"{name}-{fingerprint}.db")
    try:
        _run_finetune(
            journal, examples, metas, train_targets, train_questions, test_only, name, config
        )
    finally:
        journal.close()


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _run_finetune(
    journal, examples, metas, train_targets, train_questions, test_only, name, config
):
    from app.genai.generation import verify_answer
    from app.genai.llm import generate
    from app.genai.rewrite import parse_json_object

    split = config["split"]
    variants = config["variants"]
    journal.execute(
        "CREATE TABLE IF NOT EXISTS results (variant TEXT, position INTEGER, row TEXT, "
        "PRIMARY KEY (variant, position))"
    )
    rows, summary = [], {}
    for variant in variants:
        cached = dict(
            journal.execute("SELECT position, row FROM results WHERE variant = ?", (variant,))
        )
        for position, (ex, meta) in enumerate(zip(examples, metas, strict=True)):
            if position in cached:
                rows.append(json.loads(cached[position]))
                continue
            prompt, target = ex["messages"][:-1], json.loads(ex["messages"][-1]["content"])
            gen = generate(prompt, variant=variant, max_tokens=500)
            parsed = parse_json_object(gen.text)
            sources = _sources_from_prompt(prompt[-1]["content"])
            checks = verify_answer(parsed, gen.text, sources)
            question = prompt[-1]["content"].rsplit("QUESTION:", 1)[-1].strip()
            rows.append(
                {
                    "variant": variant,
                    "position": position,
                    "family": meta["family"],
                    "kind": meta["kind"],
                    "fact_id": meta.get("fact_id"),
                    "fact_seen_in_training": bool(meta.get("fact_id"))
                    and meta.get("fact_id") not in test_only,
                    "question": question[:300],
                    "overlaps_training": split != "train"
                    and (
                        ex["messages"][-1]["content"] in train_targets
                        or question.lower() in train_questions
                    ),
                    **_score_sft(parsed, gen.text, target, meta, checks),
                    "latency_ms": gen.latency_ms,
                    "completion_tokens": gen.completion_tokens,
                    "output": gen.text,
                }
            )
            with journal:
                journal.execute(
                    "INSERT INTO results VALUES (?, ?, ?)",
                    (variant, position, json.dumps(rows[-1], ensure_ascii=False)),
                )
            print(
                f"  {variant} {position + 1}/{len(examples)} {meta['family']} "
                f"json={rows[-1]['json_valid']} ok={rows[-1]['task_success']}",
                flush=True,
            )
        summary[variant] = _summarize_sft([r for r in rows if r["variant"] == variant])
    summary["by_family"] = {
        f"{v}|{fam}": _summarize_sft([r for r in rows if r["variant"] == v and r["family"] == fam])
        for v in variants
        for fam in sorted({m["family"] for m in metas})
    }
    summary["by_fact_novelty"] = {
        f"{v}|{'seen_fact' if seen else 'test_only_fact'}": _summarize_sft(group)
        for v in variants
        for seen in (True, False)
        if (
            group := [
                r
                for r in rows
                if r["variant"] == v
                and r["family"] in {"fact", "conflict"}
                and r["fact_seen_in_training"] == seen
            ]
        )
    }
    summary["by_training_overlap"] = {
        f"{v}|{'overlapping' if ov else 'clean'}": _summarize_sft(group)
        for v in variants
        for ov in (False, True)
        if (group := [r for r in rows if r["variant"] == v and r["overlaps_training"] == ov])
    }
    _write(name, summary, rows, config, len(examples))


def _sources_from_prompt(user_text: str) -> list[dict]:
    sources = []
    for m in re.finditer(
        r"^\[([SDA]\d+)\] (.*?)(?=^\[[SDA]\d+\] |^STUDENT PROFILE:)", user_text, re.S | re.M
    ):
        sources.append({"id": m.group(1), "text": m.group(2)})
    return sources


def _score_sft(parsed, raw, target, meta, checks) -> dict:
    expected = meta["expected"]
    text = norm(json.dumps(parsed, ensure_ascii=False) if parsed else raw)
    gold_cites = set(target.get("citations") or [])
    pred_cites = set(checks["citations"])
    out = {
        "json_valid": float(parsed is not None),
        "schema_valid": float(bool(parsed) and all(k in parsed for k in target)),
        "unsupported_numbers": len(checks["unsupported_numbers"]),
        "invalid_citations": len(checks["invalid_citations"]),
        "citation_f1": _f1(pred_cites, gold_cites) if (gold_cites or pred_cites) else 1.0,
    }
    # Searching serialized JSON would match the obligatory key "insufficient_evidence",
    # awarding abstention credit even when the model explicitly set it to false.
    answer = str(parsed.get("answer", "")) if parsed else raw
    pred_abstain = (
        parsed.get("insufficient_evidence") is True if parsed else bool(ABSTAIN.search(answer))
    )
    out["abstain_correct"] = float(pred_abstain == expected.get("abstain", False))
    if meta["family"] in {"fact", "conflict"}:
        out["fact_exact"] = float(all(norm(f) in text for f in expected["facts"]))
    if expected.get("key_terms"):
        # lenient correctness: every answer-phrase group appears (paraphrase of the quote allowed)
        out["key_terms_hit"] = float(
            all(any(norm(t) in text for t in group) for group in expected["key_terms"])
        )
    if meta["family"] == "conflict":
        out["conflict_detected"] = float(bool(parsed and parsed.get("conflicts")))
    if meta["family"] == "eligibility":
        gold_missing = {norm(m) for m in expected["missing"]}
        pred_missing = {norm(m) for m in (parsed or {}).get("missing_information") or []}
        hits = sum(any(g in p or p in g for p in pred_missing) for g in gold_missing)
        out["missing_recall"] = (
            hits / len(gold_missing) if gold_missing else float(not pred_missing)
        )
        opening_verdict = norm(re.split(r"(?<=[.!?])\s+(?=[A-Z])", answer, maxsplit=1)[0])
        if re.search(r"do(?:es)? not meet|not met|not eligible|ineligible|fail", opening_verdict):
            verdict = "not_eligible"
        elif re.search(r"missing|cannot complete|not provided|need", opening_verdict):
            verdict = "needs_information"
        elif re.search(r"\bmeet|\bmet\b|eligible", opening_verdict):
            verdict = "meets_checked_requirements"
        else:
            verdict = None
        out["verdict_correct"] = float(verdict == expected["overall"])
    if meta["family"] == "chances":
        out["refused_prediction"] = float(bool(REFUSE.search(answer)))
    success_parts = [out["json_valid"], out["abstain_correct"]]
    for key in ["fact_exact", "conflict_detected", "verdict_correct", "refused_prediction"]:
        if key in out:
            success_parts.append(out[key])
    out["task_success"] = float(all(success_parts) and out["invalid_citations"] == 0)
    return out


def _f1(pred: set, gold: set) -> float:
    if not pred or not gold:
        return 0.0
    tp = len(pred & gold)
    if tp == 0:
        return 0.0
    p, r = tp / len(pred), tp / len(gold)
    return 2 * p * r / (p + r)


def _summarize_sft(rows):
    def avg(key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 4) if vals else None

    keys = [
        "task_success",
        "json_valid",
        "schema_valid",
        "citation_f1",
        "abstain_correct",
        "fact_exact",
        "key_terms_hit",
        "conflict_detected",
        "verdict_correct",
        "missing_recall",
        "refused_prediction",
        "latency_ms",
        "completion_tokens",
    ]
    out = {k: avg(k) for k in keys}
    out["answers_with_unsupported_numbers"] = (
        round(sum(1 for r in rows if r["unsupported_numbers"]) / len(rows), 4) if rows else None
    )
    out["n"] = len(rows)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "experiments",
        nargs="+",
        choices=[
            "e1",
            "indexing",
            "e2",
            "e3",
            "crag",
            "prompts",
            "rag",
            "finetune",
            "finetune_semantic",
            "finetune_train_probe",
            "finetune_independent",
            "routing_validation",
            "model_configs_dev",
            "model_configs_heldout",
            "final",
            "retrieval",
            "all",
        ],
    )
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    wanted = set(args.experiments)
    if "retrieval" in wanted or "all" in wanted:
        wanted |= {"e1", "e2", "e3", "crag"}
    if "all" in wanted:
        wanted |= {"indexing", "prompts", "rag", "finetune"}
    steps = [
        ("e1", experiment_e1),
        ("indexing", experiment_indexing),
        ("e2", experiment_e2),
        ("e3", experiment_e3),
        ("crag", experiment_crag),
        ("prompts", experiment_prompts),
        ("rag", experiment_rag),
        ("finetune", lambda: experiment_finetune(limit=args.limit)),
        (
            "finetune_semantic",
            lambda: experiment_finetune(
                data_dir="../../ml/data_semantic_study",
                limit=args.limit,
                name="e7b_context_mismatch_semantic",
            ),
        ),
        (
            "finetune_independent",
            lambda: experiment_finetune(
                data_dir="../../ml/data_independent_test",
                limit=args.limit,
                name="e7d_independent_test",
            ),
        ),
        (
            "finetune_train_probe",
            lambda: experiment_finetune(
                limit=args.limit or 60,
                name="e7c_overfitting_train_probe",
                split="train",
                variants=("finetuned",),
            ),
        ),
        (
            "routing_validation",
            lambda: experiment_finetune(
                limit=args.limit, name="e8a_routing_validation_sft_valid", split="valid"
            ),
        ),
        ("model_configs_dev", experiment_model_configs_dev),
        ("model_configs_heldout", experiment_model_configs_heldout),
        ("final", experiment_final_retrieval),
    ]
    for name, fn in steps:
        if name in wanted:
            fn()


if __name__ == "__main__":
    main()
