"""Generative-AI final-project endpoints: verified catalog, application tracker, grounded assistant,
external data, and the AI Research & Evaluation Lab."""

from __future__ import annotations

import json
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.security import current_user
from app.core.config import settings
from app.core.limits import limit
from app.db.session import get_db
from app.genai import catalog as catalog_service
from app.genai import external
from app.genai import opportunities as opportunity_watch
from app.genai.pipeline import PipelineConfig, run
from app.genai.profiles import eligibility_profile, target_level
from app.models.entities import Profile
from app.models.knowledge import (
    CatalogScholarship,
    EvalRun,
    ExternalApiCache,
    KbChunk,
    KbDocument,
    KbPage,
    RagTrace,
    SavedScholarship,
)
from app.schemas.contracts import StrictModel

router = APIRouter(prefix="/api", tags=["Generative AI"])
API_ROOT = Path(__file__).resolve().parents[2]
ML_ROOT = (API_ROOT / "../../ml").resolve()
RESULTS = API_ROOT / "eval" / "results"
DEMO_EMAIL = "alex@scholarai.demo"
TRACK_STATUSES = ["Interested", "Preparing", "Submitted", "Interview", "Result", "Not applying"]


def lab_user(user=Depends(current_user)):
    if settings.lab_open_to_all or user.role == "admin":
        return user
    raise HTTPException(403, "The AI Lab is restricted to administrators")


def _scholarship(db, slug: str) -> CatalogScholarship:
    s = db.scalar(select(CatalogScholarship).where(CatalogScholarship.slug == slug))
    if not s:
        raise HTTPException(404, "Scholarship not found")
    return s


def _profile(db, user) -> dict:
    row = db.scalar(select(Profile).where(Profile.user_id == user.id))
    return row.data if row else {}


# ------------------------------------------------------------------ catalog (PostgreSQL data)
@router.get("/catalog/scholarships")
def catalog_search(
    q: str | None = Query(None, max_length=120),
    country: str | None = Query(None, max_length=2),
    degree: str | None = Query(None, max_length=20),
    status: str | None = Query(None, max_length=20),
    nationality: str | None = Query(None, max_length=2),
    funding: Literal["tuition", "stipend", "housing"] | None = None,
    verified_nationality: bool = False,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    items = catalog_service.search_catalog(db, q, country, degree, status, nationality, funding)
    if verified_nationality:
        items = [item for item in items if item.get("nationality_check") == "listed"]
    saved = {
        r.scholarship_id: r.status
        for r in db.scalars(select(SavedScholarship).where(SavedScholarship.user_id == user.id))
    }
    for item in items:
        item["tracking_status"] = saved.get(item["id"])
    return {"items": items, "count": len(items)}


@router.get("/catalog/stats")
def catalog_stats(user=Depends(current_user), db: Session = Depends(get_db)):
    return catalog_service.catalog_stats(db)


@router.get("/opportunities")
def opportunities(user=Depends(current_user)):
    """Upcoming / current cycles from official sources; versioned apart from the frozen catalog."""
    return opportunity_watch.list_opportunities()


@router.get("/catalog/compare")
def catalog_compare(
    slugs: str = Query(..., max_length=300),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    wanted = [s for s in slugs.split(",") if s][:4]
    return {
        "items": [
            catalog_service.serialize_scholarship(db, _scholarship(db, s), detail=True)
            for s in wanted
        ]
    }


@router.get("/catalog/scholarships/{slug}")
def catalog_detail(slug: str, user=Depends(current_user), db: Session = Depends(get_db)):
    s = _scholarship(db, slug)
    data = catalog_service.serialize_scholarship(db, s, detail=True)
    saved = db.scalar(
        select(SavedScholarship).where(
            SavedScholarship.user_id == user.id, SavedScholarship.scholarship_id == s.id
        )
    )
    data["tracking"] = _tracking(saved) if saved else None
    return data


class EligibilityInput(StrictModel):
    level: Literal["bachelor", "master", "doctoral"] | None = None
    use_profile: bool = True
    overrides: dict = Field(default_factory=dict)


@router.post("/catalog/scholarships/{slug}/eligibility")
def catalog_eligibility(
    slug: str, body: EligibilityInput, user=Depends(current_user), db: Session = Depends(get_db)
):
    s = _scholarship(db, slug)
    data = _profile(db, user) if body.use_profile else {}
    profile = {
        **eligibility_profile(data),
        **{k: v for k, v in body.overrides.items() if v not in ("", None)},
    }
    level = body.level or target_level(data)
    if level and s.degree_levels and level not in s.degree_levels:
        level = None
    try:
        result = catalog_service.check_eligibility(db, s, profile, level)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "Invalid profile value (dates must be YYYY-MM-DD)") from exc
    result["profile_used"] = profile
    return result


# ------------------------------------------------------------------ application tracker
def _tracking(row: SavedScholarship) -> dict:
    return {
        "status": row.status,
        "notes": row.notes,
        "checklist": row.checklist or {},
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


class TrackInput(StrictModel):
    status: Literal[
        "Interested", "Preparing", "Submitted", "Interview", "Result", "Not applying"
    ] = "Interested"
    notes: str = Field(default="", max_length=4000)
    checklist: dict[str, bool] = Field(default_factory=dict)


@router.get("/tracker")
def tracker(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(SavedScholarship, CatalogScholarship)
        .join(CatalogScholarship, CatalogScholarship.id == SavedScholarship.scholarship_id)
        .where(SavedScholarship.user_id == user.id)
    ).all()
    items = []
    for saved, s in rows:
        info = catalog_service.serialize_scholarship(db, s)
        items.append({**info, "tracking": _tracking(saved)})
    from app.api.discovery import tracking_rows

    items += tracking_rows(db, user.id)
    items.sort(key=lambda x: x.get("application_deadline") or "9999")
    return {"items": items, "statuses": TRACK_STATUSES}


@router.put("/tracker/{slug}")
def track(
    slug: str,
    body: TrackInput,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    limit(request, "tracker", 60, user.id)
    s = _scholarship(db, slug)
    row = db.scalar(
        select(SavedScholarship).where(
            SavedScholarship.user_id == user.id, SavedScholarship.scholarship_id == s.id
        )
    )
    if not row:
        row = SavedScholarship(user_id=user.id, scholarship_id=s.id)
        db.add(row)
    row.status, row.notes = body.status, body.notes
    if len(body.checklist) > 40:
        raise HTTPException(422, "Too many checklist items")
    row.checklist = body.checklist
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _tracking(row)


@router.delete("/tracker/{slug}", status_code=204)
def untrack(slug: str, user=Depends(current_user), db: Session = Depends(get_db)):
    s = _scholarship(db, slug)
    row = db.scalar(
        select(SavedScholarship).where(
            SavedScholarship.user_id == user.id, SavedScholarship.scholarship_id == s.id
        )
    )
    if row:
        db.delete(row)
        db.commit()


# ------------------------------------------------------------------ external non-LLM APIs
@router.get("/external/institution")
def institution(
    name: str = Query(..., min_length=3, max_length=160),
    request: Request = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    limit(request, "external", 30, user.id)
    try:
        ror = external.ror_lookup(db, name)
    except external.ExternalApiError as exc:
        raise HTTPException(503, "The ROR registry is unavailable; try again later") from exc
    ror_id = ((ror.get("data") or {}).get("match") or {}).get("ror_id")
    try:
        openalex = external.openalex_institution(db, name, ror_id)
    except external.ExternalApiError:
        openalex = {
            "provider": "OpenAlex",
            "error": "unavailable",
            "data": None,
            "stale": False,
            "cache": "miss",
        }
    return {"ror": ror, "openalex": openalex}


@router.get("/external/fx")
def fx(
    amount: float = Query(..., gt=0, lt=1e9),
    currency: str = Query(..., min_length=3, max_length=3),
    targets: str = Query("TRY,USD,EUR", max_length=40),
    request: Request = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    limit(request, "external", 30, user.id)
    wanted = [t.strip().upper() for t in targets.split(",") if t.strip()][:5]
    try:
        return external.convert(db, amount, currency.upper(), wanted)
    except external.ExternalApiError as exc:
        if "Unsupported" in str(exc):
            raise HTTPException(422, "Unsupported currency") from exc
        raise HTTPException(503, "Exchange-rate service is unavailable; try again later") from exc


# ------------------------------------------------------------------ grounded assistant
class ClientRuntime(StrictModel):
    """Details the browser reports about its own run (shown, never trusted for scoring)."""

    latency_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    prompt_tokens: int | None = Field(default=None, ge=0, le=100_000)
    completion_tokens: int | None = Field(default=None, ge=0, le=100_000)
    decode_tokens_per_s: float | None = Field(default=None, ge=0, le=100_000)
    prefill_tokens_per_s: float | None = Field(default=None, ge=0, le=1_000_000)
    finish_reason: str | None = Field(default=None, max_length=32)
    webgpu_adapter: str | None = Field(default=None, max_length=120)


class ClientGeneration(StrictModel):
    """Browser backend: the output of one generation request the server returned earlier."""

    key: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str = Field(max_length=20_000)
    runtime: ClientRuntime | None = None


Generations = list[ClientGeneration] | None


def _client_outputs(generations: Generations) -> list[dict] | None:
    return [g.model_dump(exclude_none=True) for g in generations] if generations else None


def _generation_required(session) -> dict | None:
    """Browser backend: the response telling the client which generations to run, if any."""
    required = session.required()
    if not required:
        return None
    return {"status": "generation_required", "requests": required}


class AskInput(StrictModel):
    question: str = Field(min_length=3, max_length=600)
    use_profile: bool = False
    model_variant: Literal["finetuned", "base"] = "base"  # E8c: see PipelineConfig
    generations: Generations = Field(default=None, max_length=4)


def _public_trace(trace: dict) -> dict:
    gen = trace.get("generation") or {}
    return {
        "question": trace["question"],
        "answer": gen.get("answer"),
        "structured": gen.get("parsed"),
        "checks": gen.get("checks"),
        "error": gen.get("error"),
        "gate": gen.get("gate"),
        "model": gen.get("model"),
        "prompt_version": gen.get("prompt_version"),
        "evidence": trace.get("selected_context", []),
        "rewrite": trace.get("rewrite"),
        "filters": trace.get("filters"),
        "crag": trace.get("crag"),
        "timings_ms": trace.get("timings_ms"),
        "latency_ms": trace.get("latency_ms"),
    }


@router.post("/assistant/ask")
def ask(
    body: AskInput, request: Request, user=Depends(current_user), db: Session = Depends(get_db)
):
    from app.genai.llm import client_generation

    limit(request, "assistant", 12, user.id)
    profile = eligibility_profile(_profile(db, user)) if body.use_profile else None
    cfg = PipelineConfig(model_variant=body.model_variant)
    with client_generation(_client_outputs(body.generations)) as session:
        trace = run(db, body.question, cfg, profile)
    if pending := _generation_required(session):
        return pending
    if user.email == DEMO_EMAIL:  # shared synthetic account: never persist visitors' questions
        return {"trace_id": None, **_public_trace(trace)}
    row = RagTrace(
        user_id=user.id,
        question=body.question,
        config=trace["config"],
        trace=json.loads(json.dumps(trace, default=str)),
        latency_ms=trace["latency_ms"],
    )
    db.add(row)
    db.commit()
    return {"trace_id": row.id, **_public_trace(trace)}


@router.get("/assistant/history")
def history(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(RagTrace)
        .where(RagTrace.user_id == user.id)
        .order_by(RagTrace.created_at.desc())
        .limit(20)
    )
    return {
        "items": [
            {
                "id": r.id,
                "question": r.question,
                "created_at": r.created_at.isoformat(),
                "answer": ((r.trace.get("generation") or {}).get("answer")),
            }
            for r in rows
        ]
    }


# ------------------------------------------------------------------ AI Research & Evaluation Lab
@router.get("/lab/documents")
def lab_documents(user=Depends(lab_user), db: Session = Depends(get_db)):
    docs = list(db.scalars(select(KbDocument).order_by(KbDocument.source_key)))
    counts = db.execute(
        select(
            KbChunk.document_id,
            KbChunk.strategy,
            KbChunk.embedding_model,
            func.count(),
            func.avg(KbChunk.token_count),
        ).group_by(KbChunk.document_id, KbChunk.strategy, KbChunk.embedding_model)
    ).all()
    by_doc: dict = {}
    for doc_id, strategy, model, n, avg in counts:
        by_doc.setdefault(doc_id, []).append(
            {
                "strategy": strategy,
                "model": model,
                "chunks": n,
                "avg_tokens": round(float(avg or 0), 1),
            }
        )
    items = [
        {
            "id": d.id,
            "source_key": d.source_key,
            "title": d.title,
            "institution": d.institution,
            "program": d.program,
            "format": d.doc_format,
            "pages": d.page_count,
            "meaningful_pages": d.meaningful_pages,
            "version": d.version_label,
            "is_current": d.is_current,
            "supersedes": d.supersedes_key,
            "source_url": d.source_url,
            "sha256": d.sha256,
            "retrieved_at": d.retrieved_at.isoformat() if d.retrieved_at else None,
            "publication_date": str(d.publication_date) if d.publication_date else None,
            "license_note": d.license_note,
            "indexes": by_doc.get(d.id, []),
        }
        for d in docs
    ]
    totals = {
        "documents": len(items),
        "pages": sum(i["pages"] for i in items),
        "meaningful_pages": sum(i["meaningful_pages"] for i in items),
        "meaningful_pdf_pages": sum(i["meaningful_pages"] for i in items if i["format"] == "pdf"),
        "chunks": db.scalar(select(func.count()).select_from(KbChunk)),
    }
    return {"items": items, "totals": totals}


@router.get("/lab/documents/{document_id}/chunks")
def lab_chunks(
    document_id: str,
    strategy: str = "section",
    page: int | None = None,
    user=Depends(lab_user),
    db: Session = Depends(get_db),
):
    query = (
        select(KbChunk)
        .where(
            KbChunk.document_id == document_id,
            KbChunk.strategy == strategy,
            KbChunk.embedding_model == settings.kb_embedding_model,
        )
        .order_by(KbChunk.chunk_index)
    )
    if page:
        query = query.where(KbChunk.page_start <= page, KbChunk.page_end >= page)
    chunks = list(db.scalars(query.limit(40)))
    pages = []
    if page:
        pages = [
            {"page": p.page, "text": p.text, "meaningful": p.is_meaningful}
            for p in db.scalars(
                select(KbPage).where(KbPage.document_id == document_id, KbPage.page == page)
            )
        ]
    return {
        "pages": pages,
        "chunks": [
            {
                "id": c.id,
                "index": c.chunk_index,
                "pages": [c.page_start, c.page_end],
                "section": c.section,
                "tokens": c.token_count,
                "header": c.context_header,
                "text": c.text,
                "config": c.strategy_config,
            }
            for c in chunks
        ],
    }


class InspectInput(StrictModel):
    question: str = Field(min_length=3, max_length=600)
    strategy: Literal["fixed", "section", "semantic"] | None = None
    embedding_model: Literal["BAAI/bge-small-en-v1.5", "intfloat/e5-small-v2"] | None = None
    retrieval: Literal["dense", "sparse", "hybrid"] = "hybrid"
    rewrite: Literal["none", "rules", "llm"] = "rules"
    multi_query: bool = False
    rerank: bool = True
    adaptive_filters: bool = True
    crag: bool = True
    prompt: Literal["basic", "advanced"] = "advanced"
    model_variant: Literal["finetuned", "base", "none"] = "none"
    structured_data: bool = True
    context_k: int = Field(default=5, ge=1, le=10)
    profile: dict | None = None
    generations: Generations = Field(default=None, max_length=4)


def _cfg(body: InspectInput) -> PipelineConfig:
    names = {f.name for f in fields(PipelineConfig)}
    data = {k: v for k, v in body.model_dump().items() if k in names and v is not None}
    if body.embedding_model == "intfloat/e5-small-v2" and data.get("strategy") == "semantic":
        raise HTTPException(422, "The semantic index is built with bge-small only")
    return PipelineConfig(**data)


@router.post("/lab/inspect")
def lab_inspect(
    body: InspectInput, request: Request, user=Depends(lab_user), db: Session = Depends(get_db)
):
    from app.genai.llm import client_generation

    limit(request, "lab", 30, user.id)
    try:
        with client_generation(_client_outputs(body.generations)) as session:
            trace = run(db, body.question, _cfg(body), body.profile)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "Invalid profile value (dates must be YYYY-MM-DD)") from exc
    if pending := _generation_required(session):
        return pending
    return json.loads(json.dumps(trace, default=str))


class CompareInput(StrictModel):
    question: str = Field(min_length=3, max_length=600)
    compare: Literal["prompt", "model"]
    profile: dict | None = None
    generations: Generations = Field(default=None, max_length=4)


@router.post("/lab/compare")
def lab_compare(
    body: CompareInput, request: Request, user=Depends(lab_user), db: Session = Depends(get_db)
):
    """Same retrieved context, one variable changed: prompt (basic vs advanced, base model) or
    model (base vs fine-tuned, advanced prompt)."""
    from app.genai.generation import generate_answer
    from app.genai.llm import LLMUnavailable, client_generation

    limit(request, "lab", 10, user.id)
    base_cfg = PipelineConfig(model_variant="none")
    trace = run(db, body.question, base_cfg, body.profile)
    sources = trace["selected_context"]
    arms = (
        [("basic", "base"), ("advanced", "base")]
        if body.compare == "prompt"
        else [("advanced", "base"), ("advanced", "finetuned")]
    )
    results = {}
    with client_generation(_client_outputs(body.generations)) as session:
        for prompt, variant in arms:
            try:
                results[f"{prompt}|{variant}"] = generate_answer(
                    body.question, sources, prompt, variant, body.profile
                )
            except LLMUnavailable as exc:
                results[f"{prompt}|{variant}"] = {"error": str(exc)}
    if pending := _generation_required(session):
        return pending
    return {
        "question": body.question,
        "evidence": sources,
        "results": results,
        "retrieval_timings_ms": trace["timings_ms"],
    }


@router.get("/lab/finetune")
def lab_finetune(user=Depends(lab_user)):
    from app.genai.llm import adapter_path, model_status

    runs_dir = ML_ROOT / "runs"
    runs = (
        sorted([p for p in runs_dir.glob("*") if p.is_dir()], reverse=True)
        if runs_dir.exists()
        else []
    )
    latest = None
    for r in runs:
        if (r / "metrics.json").exists():
            latest = r
            break
    out = {"status": model_status(), "adapter_path": adapter_path(), "run": None}
    card = ML_ROOT / "data" / "dataset_card.json"
    if card.exists():
        out["dataset"] = json.loads(card.read_text())
    cfg = ML_ROOT / "config" / "qlora_qwen2.5_1.5b.yaml"
    if cfg.exists():
        out["config_yaml"] = cfg.read_text()
    if latest:
        out["run"] = {
            "id": latest.name,
            "metrics": json.loads((latest / "metrics.json").read_text()),
        }
        env = latest / "environment.txt"
        if env.exists():
            out["run"]["environment"] = env.read_text()[:3000]
    for result_name in ("e7_base_vs_finetuned_rescored", "e7d_independent_test_rescored"):
        path = RESULTS / f"{result_name}.json"
        if path.exists():
            evaluation = json.loads(path.read_text())
            out["evaluation"] = evaluation["summary"]
            out["evaluation_experiment"] = result_name
            out["evaluation_cases"] = evaluation["n_cases"]
            break
    samples = ML_ROOT / "data" / "test.jsonl"
    if samples.exists():
        out["held_out_examples"] = sum(1 for _ in samples.open())
    return out


@router.get("/lab/eval")
def lab_eval(user=Depends(lab_user)):
    items = []
    rescored = RESULTS / "rescored_ndcg.json"
    corrected_ndcg = json.loads(rescored.read_text())["summary"] if rescored.is_file() else {}
    for path in sorted(RESULTS.glob("e*.json")):
        if (RESULTS / f"{path.stem}_rescored.json").exists():
            continue  # Original artifacts remain available by experiment ID.
        data = json.loads(path.read_text())
        if not {"experiment", "summary", "config"} <= set(data):
            continue  # e.g. e8_freeze_manifest.json: provenance, not an experiment result
        corrections = corrected_ndcg.get(path.stem, {})
        if corrections:
            data["config"]["ndcg_definition"] = "novel relevant page per ranked chunk"
            for arm, value in corrections.items():
                data["summary"][arm]["ndcg"] = value
        items.append(
            {
                "experiment": data["experiment"],
                "ran_at": data["ran_at"],
                "n_cases": data["n_cases"],
                "config": data["config"],
                "summary": data["summary"],
            }
        )
    charts = (
        sorted(p.name for p in (RESULTS / "charts").glob("*.png"))
        if (RESULTS / "charts").exists()
        else []
    )
    return {"items": items, "charts": charts}


@router.get("/lab/eval/{experiment}")
def lab_eval_detail(experiment: str, user=Depends(lab_user)):
    if not experiment.replace("_", "").isalnum():
        raise HTTPException(404, "Unknown experiment")
    path = RESULTS / f"{experiment}.json"
    if not path.exists():
        raise HTTPException(404, "Unknown experiment")
    data = json.loads(path.read_text())
    rescored = RESULTS / "rescored_ndcg.json"
    if rescored.is_file():
        corrections = json.loads(rescored.read_text())
        if experiment in corrections["summary"]:
            data["config"]["ndcg_definition"] = corrections["definition"]
            scores = {
                (r["config"], r["id"]): r["ndcg"]
                for r in corrections["cases"]
                if r["experiment"] == experiment
            }
            for row in data["cases"]:
                corrected = scores.get((row["config"], row["id"]))
                if corrected is not None:
                    row["legacy_ndcg"], row["ndcg"] = row["ndcg"], corrected
            for arm, value in corrections["summary"][experiment].items():
                data["summary"][arm]["legacy_ndcg"] = data["summary"][arm]["ndcg"]
                data["summary"][arm]["ndcg"] = value
    return data


@router.get("/lab/eval-chart/{name}")
def lab_eval_chart(name: str, user=Depends(lab_user)):
    from fastapi.responses import FileResponse

    path = (RESULTS / "charts" / name).resolve()
    if path.parent != (RESULTS / "charts").resolve() or not path.exists() or path.suffix != ".png":
        raise HTTPException(404, "Unknown chart")
    return FileResponse(path, media_type="image/png")


@router.get("/lab/health")
def lab_health(user=Depends(lab_user), db: Session = Depends(get_db)):
    from app.genai.llm import model_status

    checks: dict = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"ok": True, "dialect": db.bind.dialect.name}
        if db.bind.dialect.name == "postgresql":
            version = db.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            ).scalar()
            checks["pgvector"] = {"ok": bool(version), "version": version}
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"ok": False, "error": type(exc).__name__}
    indexes = db.execute(
        select(KbChunk.strategy, KbChunk.embedding_model, func.count()).group_by(
            KbChunk.strategy, KbChunk.embedding_model
        )
    ).all()
    checks["indexes"] = [{"strategy": s, "model": m, "chunks": n} for s, m, n in indexes]
    checks["llm"] = model_status()
    cache = db.execute(
        select(
            ExternalApiCache.provider, func.count(), func.max(ExternalApiCache.fetched_at)
        ).group_by(ExternalApiCache.provider)
    ).all()
    checks["external_cache"] = [
        {"provider": p, "entries": n, "last_fetch": str(t)} for p, n, t in cache
    ]
    last = db.scalar(select(EvalRun).order_by(EvalRun.created_at.desc()))
    checks["last_eval"] = (
        {"experiment": last.experiment, "at": last.created_at.isoformat()} if last else None
    )
    traces = db.execute(select(func.count(), func.avg(RagTrace.latency_ms))).one()
    checks["assistant"] = {"requests": traces[0], "mean_latency_ms": round(float(traces[1] or 0))}
    checks["config"] = {
        "default_strategy": settings.kb_default_strategy,
        "embedding_model": settings.kb_embedding_model,
        "reranker": settings.kb_reranker_model,
        "candidate_k": settings.kb_candidate_k,
        "context_k": settings.kb_context_k,
        "pipeline_defaults": asdict(PipelineConfig()),
    }
    return checks
