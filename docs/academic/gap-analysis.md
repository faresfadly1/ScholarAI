# Gap analysis — ScholarAI vs. the SENG 378 final-project specification

Baseline inspected: tag `pre-genai-final-project` (commit `2470eb2`, 5 Dec 2026) — the rollback point
created before any final-project change. Specification: *Generative AI – Final Project* (Dr. Aytaç
Gökçe, 12 pages; due 27 Dec 2026, live demo 29–30 Dec 2026).

## What already existed (and was preserved)

| Area | Existing implementation | Notes |
|---|---|---|
| Web app | Next.js 16 / React 19 workspace: onboarding, profile, documents, “My scholarships”, analyses, compare, roadmap, settings, admin | Design system in `apps/web/app/globals.css`; kept unchanged and reused |
| API | FastAPI + SQLAlchemy + Alembic, PostgreSQL/pgvector (SQLite for tests) | Session cookies, CSRF, origin checks, rate limiting, audit log |
| Deterministic engine | `apps/api/app/scoring/engine.py` — requirement fit scoring | Remains authoritative for scoring; nothing generative overrides it |
| LLM layer | `apps/api/app/ai/providers.py` — Mock / OpenAI-compatible / Gemini providers | Default `mock`; no local model |
| “Embeddings” | `MockProvider.embed` — lexical **hash vectors** (1 536-d) | Not semantic; does not satisfy §3.3 |
| Tests | 53 backend tests, vitest + Playwright for web | All passing at baseline |

## Requirement-by-requirement gaps (state at baseline)

| Spec § | Requirement | Baseline | Gap |
|---|---|---|---|
| 3.1 A | ≥ 30–40 pages of meaningful PDF/Word text with load → extract → preprocess → chunk → retrieve, metadata preserved | User uploads only; no curated domain corpus | **Missing** a curated, versioned corpus and ingestion pipeline |
| 3.1 B | Structured DB used for retrieval/filtering/aggregation (vector DB alone insufficient) **and** a vector DB | PostgreSQL holds user data; pgvector column filled with hash vectors | Needs domain records (scholarships, requirements, funding) queried by the AI pipeline, plus a real vector index |
| 3.1 C | Functional external non-LLM API contributing meaningfully | None (only LLM APIs) | **Missing** |
| 3.2 | Generative model performing a meaningful task; a *fine-tunable* model | Gemini (hosted, optional) / mock | Needs an open-weight model that can be fine-tuned and served |
| 3.3 | Real embedding model, stored + indexed vectors, query embedding, similarity search | Hash vectors | **Missing** semantic embeddings and ANN index |
| 3.4 | ≥ 2 chunking strategies, configurations explained, compared | Ad-hoc splitting | **Missing** |
| 3.5 | Reranking stage with before/after evidence | None | **Missing** |
| 3.6 | Full RAG pipeline + ≥ 2 advanced techniques, one evaluated vs baseline | Prompt stuffing of analysis evidence | **Missing** |
| 3.7 | ≥ 2 prompt configurations compared on representative examples | Single prompt | **Missing** comparison and versioning |
| 3.8 | Real SFT/LoRA/QLoRA of a generative model; base vs fine-tuned on the same held-out set; integrated in app | None | **Missing** (mandatory, 20 pts) |
| 3.9 | UI showing sources, evidence, structured results | Present for analyses | Needs evidence-first assistant and AI Lab views |
| 4 | ≥ 20 test cases, 6 experiments, quantitative metrics + examples | None | **Missing** evaluation framework |
| Deliverables | README, technical report 5–8 pp, evaluation results, fine-tuning code/artifacts, demo instructions | General docs only | **Missing** academic documents |

## Constraints that shaped the design

* **Hardware:** Apple M2, 8 GB unified memory, no CUDA, no Docker. → 4-bit 1.5 B model, MLX for QLoRA
  training and serving; small (33 M-parameter) embedders; cross-encoder on CPU.
* **Cost:** no paid services may be activated without approval. → everything runs locally; external
  APIs used are free and keyless (ROR, OpenAlex, Frankfurter).
* **Privacy:** student profiles must not be sent to third-party AI providers. → generation is local;
  only the minimum rule-relevant profile fields are passed, and only when the user opts in.
* **Honesty:** no fabricated data or results. → every catalog fact carries a page number and a
  verbatim quote that is machine-checked against the ingested page text; all metrics are produced
  by scripts committed to the repository.
* **Admission claims:** the product must never predict or guarantee selection. → explicit refusal
  behaviour is part of the prompt, the fine-tuning data and the evaluation set.

## How each gap was closed

See `requirements-matrix.md` for the file-level evidence and verification status of each item.
