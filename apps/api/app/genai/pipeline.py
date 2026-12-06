"""End-to-end advanced RAG pipeline with a full inspection trace.

    question
      → (adaptive) metadata filters: programme detection, current-version preference
      → query rewriting (rules | llm) [+ multi-query]
      → dense (pgvector) + sparse (BM25) retrieval per query → Reciprocal Rank Fusion
      → cross-encoder reranking (candidate_k → context_k)
      → corrective gate (CRAG): low relevance ⇒ one broadened second retrieval ⇒ else abstain
      → structured records (PostgreSQL catalog + deterministic eligibility) + external API data
      → prompt (basic | advanced) → local Qwen (base | LoRA fine-tuned)
      → citation / numeric-grounding verification

The *baseline* configuration (``PipelineConfig.baseline()``) is plain dense retrieval → top-k →
basic prompt, kept for the experiments.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from sqlalchemy import select

from app.core.config import settings
from app.genai import catalog as catalog_service
from app.genai.retrieval import Filters, dense_search, hybrid_search, sparse_search
from app.genai.rewrite import detect_programs, rewrite, wants_history

PROGRAM_TO_SLUGS = {
    "gks-graduate": ["gks-graduate-2026"],
    "stipendium-hungaricum": ["stipendium-hungaricum-2026-27", "stipendium-hungaricum-phd-2026-27"],
    "stipendium-hungaricum-dissertation": ["sh-dissertation-2026"],
}


@dataclass
class PipelineConfig:
    strategy: str = field(default_factory=lambda: settings.kb_default_strategy)
    embedding_model: str = field(default_factory=lambda: settings.kb_embedding_model)
    retrieval: str = "hybrid"  # dense | sparse | hybrid
    rewrite: str = "rules"  # none | rules | llm
    multi_query: bool = False
    rerank: bool = True
    reranker_model: str | None = None  # None → settings.kb_reranker_model
    candidate_k: int = field(default_factory=lambda: settings.kb_candidate_k)
    context_k: int = field(default_factory=lambda: settings.kb_context_k)
    adaptive_filters: bool = True
    crag: bool = True
    crag_threshold: float = 0.95  # calibrated in E3b (SFT validation split)
    prompt: str = "advanced"  # basic | advanced
    model_variant: str = "base"  # base | finetuned | routed | none (retrieval only)
    # Default = base: highest correctness on the frozen held-out set (E8c 17/30 vs fine-tuned 11/30,
    # McNemar p = 0.031); routed tied base and was not adopted (pre-registered rule 4,
    # eval/routing_study.py). The fine-tuned adapter remains selectable per request.
    structured_data: bool = True
    external_data: bool = True
    profile_currency: str = "TRY"

    @classmethod
    def baseline(cls, **overrides):
        base = dict(
            retrieval="dense",
            rewrite="none",
            multi_query=False,
            rerank=False,
            adaptive_filters=False,
            crag=False,
            prompt="basic",
            model_variant="base",
            structured_data=False,
            external_data=False,
        )
        base.update(overrides)
        return cls(**base)


def _timed(trace, name):
    class Timer:
        def __enter__(self):
            self.t = time.perf_counter()

        def __exit__(self, *exc):
            trace["timings_ms"][name] = round((time.perf_counter() - self.t) * 1000, 1)

    return Timer()


def retrieve(db, question: str, cfg: PipelineConfig, trace: dict):
    filters = None
    if cfg.adaptive_filters:
        programs = detect_programs(question)
        filters = Filters(programs=programs or None, current_only=not wants_history(question))
        trace["filters"] = asdict(filters)
    with _timed(trace, "rewrite"):
        rw = rewrite(question, cfg.rewrite, cfg.multi_query)
    trace["rewrite"] = rw
    queries = rw["queries"]
    k = cfg.candidate_k if cfg.rerank else cfg.context_k
    with _timed(trace, "retrieval"):
        if cfg.retrieval == "dense":
            candidates = dense_search(
                db, rw["rewritten"], cfg.strategy, cfg.embedding_model, k, filters
            )
            trace["dense"] = [c.as_dict(300) for c in candidates[:10]]
        elif cfg.retrieval == "sparse":
            candidates = sparse_search(
                db, rw["rewritten"], cfg.strategy, cfg.embedding_model, k, filters
            )
            trace["sparse"] = [c.as_dict(300) for c in candidates[:10]]
        else:
            candidates, per_query = hybrid_search(
                db, queries, cfg.strategy, cfg.embedding_model, k, filters
            )
            last = per_query.get(rw["rewritten"]) or per_query[queries[0]]
            trace["dense"] = [c.as_dict(300) for c in last["dense"][:10]]
            trace["sparse"] = [c.as_dict(300) for c in last["sparse"][:10]]
            trace["hybrid"] = [c.as_dict(300) for c in candidates[:10]]
    trace["before_rerank"] = [c.as_dict(300) for c in candidates[: max(cfg.context_k, 10)]]
    if cfg.rerank and candidates:
        from app.genai.rerank import get_reranker

        with _timed(trace, "rerank"):
            selected = get_reranker(cfg.reranker_model).rerank(
                rw["rewritten"], candidates, cfg.context_k
            )
        trace["after_rerank"] = [c.as_dict(300) for c in selected]
    else:
        selected = candidates[: cfg.context_k]
    return selected, filters, rw


def corrective_retrieval(db, question, cfg, trace, selected, filters):
    """CRAG gate. Bounded to ONE corrective retrieval to keep latency predictable."""
    top = max((c.scores.get("rerank", 0) for c in selected), default=0.0)
    trace["crag"] = {
        "initial_top_relevance": top,
        "threshold": cfg.crag_threshold,
        "retried": False,
    }
    if top >= cfg.crag_threshold:
        trace["crag"]["decision"] = "sufficient"
        return selected, True
    broadened = PipelineConfig(
        **{
            **asdict(cfg),
            "rewrite": "rules",
            "multi_query": True,
            "adaptive_filters": False,
            "candidate_k": cfg.candidate_k * 2,
            "crag": False,
        }
    )
    retry_trace = {"timings_ms": {}}
    second, _, _ = retrieve(db, question, broadened, retry_trace)
    top2 = max((c.scores.get("rerank", 0) for c in second), default=0.0)
    trace["crag"].update(
        retried=True,
        second_top_relevance=top2,
        decision="sufficient_after_retry" if top2 >= cfg.crag_threshold else "insufficient",
    )
    trace["timings_ms"]["crag_retry"] = sum(retry_trace["timings_ms"].values())
    best = second if top2 > top else selected
    return best, top2 >= cfg.crag_threshold


def structured_records(db, question: str, profile: dict | None, cfg: PipelineConfig, trace):
    from app.models.knowledge import CatalogScholarship

    programs = detect_programs(question)
    slugs = [s for p in programs for s in PROGRAM_TO_SLUGS.get(p, [])][:2]
    records = []
    for slug in slugs:
        s = db.scalar(select(CatalogScholarship).where(CatalogScholarship.slug == slug))
        if not s:
            continue
        info = catalog_service.serialize_scholarship(db, s, detail=True)
        status_line = f"{info['name']} ({info['cycle']}): {info['label']}. {info['deadline_note']}"
        records.append(
            {
                "type": "database",
                "label": f"ScholarAI catalog · {s.slug}",
                "text": status_line,
                "table": "catalog_scholarships",
            }
        )
        if profile:
            check = catalog_service.check_eligibility(db, s, profile, profile.get("target_level"))
            lines = [f"{r['requirement']}: {r['status']} ({r['reason']})" for r in check["results"]]
            records.append(
                {
                    "type": "database",
                    "label": f"Deterministic eligibility check · {s.slug}",
                    "text": "; ".join(lines)
                    + (
                        f". Missing: {', '.join(check['missing_information'])}"
                        if check["missing_information"]
                        else ""
                    ),
                    "table": "catalog_requirements",
                    "eligibility": check,
                }
            )
        if cfg.external_data:
            amounts = [f for f in info["funding"] if f["amount"] and f["currency"]]
            if amounts:
                from app.genai.external import ExternalApiError, convert

                parts, meta = [], None
                for f in amounts[:3]:
                    try:
                        conv = convert(
                            db, f["amount"], f["currency"], [cfg.profile_currency, "EUR"]
                        )
                    except ExternalApiError as exc:
                        trace.setdefault("external_errors", []).append(str(exc))
                        continue
                    meta = conv
                    vals = ", ".join(f"{v:,.0f} {k}" for k, v in conv["converted"].items())
                    # Name the scholarship on every amount: two calls of one programme (e.g. SH
                    # master's and PhD) otherwise yield indistinguishable "Monthly stipend" lines.
                    parts.append(
                        f"{info['name']} ({info['cycle']}) — {f['item']}: "
                        f"{f['amount']:,.0f} {f['currency']} per {f['period']} ≈ {vals}"
                    )
                if parts and meta:
                    stale = " (STALE cached rate)" if meta["stale"] else ""
                    records.append(
                        {
                            "type": "external_api",
                            "label": f"{meta['provider']}, rates of {meta['data']['date']}{stale}",
                            "text": "; ".join(parts) + ". Converted amounts are indicative only.",
                            "url": meta["provider_url"],
                            "fetched_at": meta["fetched_at"],
                        }
                    )
    trace["structured_records"] = records
    return records


def run(db, question: str, cfg: PipelineConfig | None = None, profile: dict | None = None) -> dict:
    from app.genai.generation import build_sources, generate_answer, verdict_conflict
    from app.genai.llm import LLMUnavailable

    cfg = cfg or PipelineConfig()
    started = time.perf_counter()
    trace: dict = {"question": question, "config": asdict(cfg), "timings_ms": {}}
    selected, filters, rw = retrieve(db, question, cfg, trace)
    sufficient = True
    if cfg.crag and cfg.rerank:
        with _timed(trace, "crag"):
            selected, sufficient = corrective_retrieval(db, question, cfg, trace, selected, filters)
    records = []
    if cfg.structured_data:
        with _timed(trace, "structured_and_external"):
            records = structured_records(db, question, profile, cfg, trace)
    sources = build_sources(selected, records)
    trace["selected_context"] = sources
    result = None
    if cfg.model_variant != "none":
        if not sufficient and not records:
            result = {
                "answer": "I could not find enough evidence in ScholarAI's official documents to "
                "answer this reliably. Please check the official programme website or rephrase "
                "the question with the scholarship name.",
                "parsed": {
                    "insufficient_evidence": True,
                    "missing_information": [],
                    "citations": [],
                },
                "checks": {
                    "abstained": True,
                    "grounded": True,
                    "json_valid": True,
                    "citations": [],
                    "invalid_citations": [],
                    "unsupported_numbers": [],
                },
                "model": None,
                "prompt_version": None,
                "raw": "",
                "gate": "crag_abstain",
            }
        else:
            variant = cfg.model_variant
            if variant == "routed":
                from app.genai.routing import route

                variant, family = route(question)
                trace["routing"] = {"family": family, "variant": variant}
            try:
                with _timed(trace, "generation"):
                    result = generate_answer(question, sources, cfg.prompt, variant, profile)
            except LLMUnavailable as exc:
                result = {"error": str(exc), "answer": None}
            else:
                # The deterministic verdict is authoritative: flag (never rewrite) a generated
                # narrative that contradicts it. Added after browser acceptance; E1–E8 predate it.
                verdicts = [r["eligibility"]["overall"] for r in records if r.get("eligibility")]
                if len(verdicts) == 1 and result.get("checks"):
                    conflict = verdict_conflict(result.get("answer"), verdicts[0])
                    result["checks"]["verdict_conflict"] = conflict
                    if conflict:
                        result["checks"]["grounded"] = False
    trace["generation"] = result
    trace["latency_ms"] = round((time.perf_counter() - started) * 1000)
    return trace
