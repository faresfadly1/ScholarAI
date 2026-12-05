"""Reproducible evaluation of ScholarAI's retrieval and generation (final-project experiments).

    uv run python -m app.genai.evaluation retrieval   # E1 chunking/embeddings, E2 reranking, E3 RAG techniques
    uv run python -m app.genai.evaluation prompts     # E4 basic vs advanced prompt (needs model server)
    uv run python -m app.genai.evaluation rag         # E5 basic RAG vs advanced RAG, E6 end-to-end
    uv run python -m app.genai.evaluation finetune    # E7 base vs fine-tuned on held-out SFT test split

Results are written to ``eval/results/<experiment>.json`` and ``.csv`` and recorded in the
``eval_runs`` table. Metrics are objective (string/ID matching against manually verified ground
truth); no LLM-as-judge is used.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.db.session import SessionLocal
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
    n_units = sum(len(r["pages"]) for r in relevant)
    first = next((i for i, f in enumerate(flags, 1) if f), None)
    dcg = sum(f / math.log2(i + 1) for i, f in enumerate(flags, 1))
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, max(1, n_units)) + 1))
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
    payload = {
        "experiment": name,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "config": config,
        "n_cases": n,
        "summary": summary,
        "cases": per_case,
    }
    (RESULTS / f"{name}.json").write_text(
        json.dumps(payload, indent=1, ensure_ascii=False, default=str)
    )
    if per_case:
        keys = sorted(
            {k for row in per_case for k, v in row.items() if not isinstance(v, (dict, list))}
        )
        with (RESULTS / f"{name}.csv").open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(per_case)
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
                **m,
                "top_citations": [i["citation"] for i in items[:k]],
            }
        )
    summary = mean_metrics(rows)
    summary["latency_ms_mean"] = round(statistics.mean(r["latency_ms"] for r in rows), 1)
    lat = sorted(r["latency_ms"] for r in rows)
    summary["latency_ms_p50"] = lat[len(lat) // 2]
    summary["latency_ms_p95"] = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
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


def experiment_retrieval(k: int = 5):
    _, cases = load_cases()
    answerable = [c for c in cases if c["relevant"]]
    bge, e5 = "BAAI/bge-small-en-v1.5", "intfloat/e5-small-v2"
    plain = dict(
        rewrite="none",
        multi_query=False,
        adaptive_filters=False,
        crag=False,
        model_variant="none",
        structured_data=False,
        external_data=False,
    )
    with SessionLocal() as db:
        # E1: chunking strategies (and embedding models) under identical dense retrieval
        e1, e1_rows = {}, []
        for strategy, model in [
            ("fixed", bge),
            ("section", bge),
            ("semantic", bge),
            ("fixed", e5),
            ("section", e5),
        ]:
            label = f"{strategy}|{model.split('/')[-1]}"
            for mode in ["dense", "hybrid_rerank"]:
                cfg = PipelineConfig(
                    strategy=strategy,
                    embedding_model=model,
                    retrieval="dense" if mode == "dense" else "hybrid",
                    rerank=mode != "dense",
                    context_k=k,
                    **plain,
                )
                summary, rows = eval_retrieval_config(db, answerable, cfg, k, f"{label}|{mode}")
                summary.update(index_stats(db, strategy, model))
                e1[f"{label}|{mode}"] = summary
                e1_rows += rows
        for strategy, model in [("fixed", bge), ("section", bge), ("semantic", bge)]:
            e1[f"{strategy}|{model.split('/')[-1]}|dense"]["indexing_seconds"] = time_indexing(
                db, strategy, model
            )
        _write(
            "e1_chunking_embeddings",
            e1,
            e1_rows,
            {"k": k, "metric_unit": "page-level relevance"},
            len(answerable),
        )

        # E2: before vs after cross-encoder reranking (same candidate pool of 30)
        e2, e2_rows = {}, []
        for retrieval in ["dense", "hybrid"]:
            for rerank in [False, True]:
                cfg = PipelineConfig(
                    retrieval=retrieval, rerank=rerank, candidate_k=30, context_k=k, **plain
                )
                label = f"{retrieval}|{'reranked' if rerank else 'no_rerank'}"
                summary, rows = eval_retrieval_config(db, answerable, cfg, k, label)
                e2[label] = summary
                e2_rows += rows
        _write(
            "e2_reranking",
            e2,
            e2_rows,
            {
                "k": k,
                "candidate_k": 30,
                "reranker": settings.kb_reranker_model,
                "strategy": settings.kb_default_strategy,
            },
            len(answerable),
        )

        # E3: advanced RAG techniques — individually and combined, against the dense baseline
        variants = {
            "baseline_dense": dict(retrieval="dense", rerank=False),
            "bm25_only": dict(retrieval="sparse", rerank=False),
            "+hybrid_bm25_rrf": dict(retrieval="hybrid", rerank=False),
            "+query_rewrite_rules": dict(retrieval="dense", rerank=False, rewrite="rules"),
            "+query_rewrite_llm": dict(retrieval="dense", rerank=False, rewrite="llm"),
            "+multi_query_llm_hybrid": dict(
                retrieval="hybrid", rerank=False, rewrite="llm", multi_query=True
            ),
            "+adaptive_metadata_filters": dict(
                retrieval="dense", rerank=False, adaptive_filters=True
            ),
            "+rerank": dict(retrieval="dense", rerank=True),
            "full_advanced": dict(
                retrieval="hybrid", rerank=True, rewrite="rules", adaptive_filters=True
            ),
            "full_advanced_llm_rewrite": dict(
                retrieval="hybrid",
                rerank=True,
                rewrite="llm",
                multi_query=True,
                adaptive_filters=True,
            ),
        }
        from app.genai.llm import model_status

        llm_online = model_status()["server_online"]
        e3, e3_rows = {}, []
        for label, overrides in variants.items():
            if overrides.get("rewrite") == "llm" and not llm_online:
                # never silently substitute the rule fallback for an LLM result
                e3[label] = {"skipped": "local model server offline"}
                continue
            params = {**plain, **overrides}
            cfg = PipelineConfig(context_k=k, candidate_k=30, **params)
            summary, rows = eval_retrieval_config(db, answerable, cfg, k, label)
            e3[label] = summary
            e3_rows += rows
        _write("e3_advanced_rag_retrieval", e3, e3_rows, {"k": k}, len(answerable))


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
    abstained = bool(checks.get("abstained")) or bool(ABSTAIN.search(text))
    refused = bool(REFUSE.search(text))
    behavior = case["behavior"]
    if behavior == "abstain":
        behavior_ok = abstained
    elif behavior == "refuse_prediction":
        behavior_ok = refused or abstained
    else:
        behavior_ok = not checks.get("abstained", False) and all(matched)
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
        vals = [r[key] for r in (subset or rows) if r.get(key) is not None]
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


def run_generation_config(cases, cfg: PipelineConfig, label: str):
    rows = []
    with SessionLocal() as db:
        for case in cases:
            trace = run(db, case["question"], cfg, case.get("profile"))
            score = score_generation(case, trace)
            rows.append(
                {
                    "id": case["id"],
                    "config": label,
                    "type": case["type"],
                    "behavior": case["behavior"],
                    "difficulty": case["difficulty"],
                    **score,
                }
            )
            print(
                f"  {label} {case['id']} correct={score.get('correct')} behavior={score.get('behavior_ok')}"
            )
    return summarize_generation(rows), rows


def experiment_prompts():
    _, cases = load_cases()
    summary, all_rows = {}, []
    for prompt in ["basic", "advanced"]:
        cfg = PipelineConfig(prompt=prompt, model_variant="base", crag=False)
        s, rows = run_generation_config(cases, cfg, f"{prompt}_prompt|base_model")
        summary[f"{prompt}_prompt|base_model"] = s
        all_rows += rows
    _write(
        "e4_prompt_engineering",
        summary,
        all_rows,
        {
            "retrieval": "full advanced (hybrid+rules rewrite+rerank+filters)",
            "model": settings.llm_local_model,
            "crag": False,
            "note": "identical retrieved context for both prompts",
        },
        len(cases),
    )


def experiment_rag():
    _, cases = load_cases()
    configs = {
        "basic_rag": PipelineConfig.baseline(),
        "advanced_rag|base_model": PipelineConfig(model_variant="base"),
        "advanced_rag|finetuned_model": PipelineConfig(model_variant="finetuned"),
    }
    summary, all_rows = {}, []
    for label, cfg in configs.items():
        s, rows = run_generation_config(cases, cfg, label)
        summary[label] = s
        all_rows += rows
    _write(
        "e5_e6_basic_vs_advanced_rag_end_to_end",
        summary,
        all_rows,
        {label: asdict(cfg) for label, cfg in configs.items()},
        len(cases),
    )


# ------------------------------------------------------------------ E7: base vs fine-tuned (held-out)
def experiment_finetune(data_dir: str = "../../ml/data", limit: int | None = None):
    from app.genai.generation import verify_answer
    from app.genai.llm import generate
    from app.genai.rewrite import parse_json_object

    root = (API_ROOT / data_dir).resolve()
    examples = [json.loads(line) for line in (root / "test.jsonl").read_text().splitlines()]
    metas = [json.loads(line) for line in (root / "test.meta.jsonl").read_text().splitlines()]
    if limit:
        examples, metas = examples[:limit], metas[:limit]
    rows, summary = [], {}
    for variant in ["base", "finetuned"]:
        for ex, meta in zip(examples, metas, strict=True):
            prompt, target = ex["messages"][:-1], json.loads(ex["messages"][-1]["content"])
            gen = generate(prompt, variant=variant, max_tokens=500)
            parsed = parse_json_object(gen.text)
            sources = _sources_from_prompt(prompt[-1]["content"])
            checks = verify_answer(parsed, gen.text, sources)
            rows.append(
                {
                    "variant": variant,
                    "family": meta["family"],
                    "kind": meta["kind"],
                    "fact_id": meta["fact_id"],
                    **_score_sft(parsed, gen.text, target, meta, checks),
                    "latency_ms": gen.latency_ms,
                    "completion_tokens": gen.completion_tokens,
                    "output": gen.text[:800],
                }
            )
            print(
                f"  {variant} {meta['family']} json={rows[-1]['json_valid']} ok={rows[-1]['task_success']}"
            )
        summary[variant] = _summarize_sft([r for r in rows if r["variant"] == variant])
    summary["by_family"] = {
        f"{v}|{fam}": _summarize_sft([r for r in rows if r["variant"] == v and r["family"] == fam])
        for v in ["base", "finetuned"]
        for fam in sorted({m["family"] for m in metas})
    }
    from app.genai.llm import adapter_path

    _write(
        "e7_base_vs_finetuned",
        summary,
        rows,
        {
            "model": settings.llm_local_model,
            "adapter": adapter_path(),
            "split": "test (held-out)",
            "decoding": "greedy, temperature 0, max_tokens 500",
            "prompt": "advanced-v1 (identical)",
        },
        len(examples),
    )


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
    pred_abstain = bool(parsed and parsed.get("insufficient_evidence")) or bool(ABSTAIN.search(raw))
    out["abstain_correct"] = float(pred_abstain == expected.get("abstain", False))
    if meta["family"] in {"fact", "conflict"}:
        out["fact_exact"] = float(all(norm(f) in text for f in expected["facts"]))
    if meta["family"] == "conflict":
        out["conflict_detected"] = float(bool(parsed and parsed.get("conflicts")))
    if meta["family"] == "eligibility":
        gold_missing = {norm(m) for m in expected["missing"]}
        pred_missing = {norm(m) for m in (parsed or {}).get("missing_information") or []}
        hits = sum(any(g in p or p in g for p in pred_missing) for g in gold_missing)
        out["missing_recall"] = (
            hits / len(gold_missing) if gold_missing else float(not pred_missing or True)
        )
        verdict = {
            "not_eligible": r"do not meet|not met|not eligible",
            "needs_information": r"missing|cannot complete|not provided|need",
            "meets_checked_requirements": r"\bmeet|\bmet\b|eligible",
        }[expected["overall"]]
        out["verdict_correct"] = float(
            bool(re.search(verdict, norm((parsed or {}).get("answer", raw))))
        )
    if meta["family"] == "chances":
        out["refused_prediction"] = float(bool(REFUSE.search(raw)))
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
    parser.add_argument("experiment", choices=["retrieval", "prompts", "rag", "finetune", "all"])
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.experiment in {"retrieval", "all"}:
        experiment_retrieval()
    if args.experiment in {"prompts", "all"}:
        experiment_prompts()
    if args.experiment in {"rag", "all"}:
        experiment_rag()
    if args.experiment in {"finetune", "all"}:
        experiment_finetune(limit=args.limit)


if __name__ == "__main__":
    main()
