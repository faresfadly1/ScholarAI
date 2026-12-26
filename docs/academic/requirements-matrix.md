# Requirements matrix — SENG 378 final-project specification vs ScholarAI 2.0

Evidence snapshot: [recorded takeover checks](takeover-evidence.md), 6 December 2026.

Status values: **NOT STARTED**, **IN PROGRESS**, **IMPLEMENTED — NOT VERIFIED**, **VERIFIED**,
**BLOCKED**. *VERIFIED* means the item was exercised by an automated test, an evaluation run whose
output is committed under `apps/api/eval/results/` or `ml/runs/`, or a recorded manual check in the
running application (browser on `127.0.0.1:3300`). Statuses reflect the date at the bottom of this
file.

## Grading criteria (specification p. 1)

| Criterion | Points | Where it is satisfied |
|---|---|---|
| Multi-source data integration | 10 | §3.1 rows below |
| Chunking, embeddings and retrieval | 15 | §3.3, §3.4 |
| Advanced RAG and reranking | 20 | §3.5, §3.6 |
| Prompt engineering | 10 | §3.7 |
| Generative model fine-tuning | 20 | §3.8 |
| Evaluation and experimental analysis | 10 | §4 |
| Application usability and live demonstration | 5 | §3.9, `live-demo-guide.md` |

## Technical requirements

| Spec § | Requirement | Implementation (files) | Evidence | Status |
|---|---|---|---|---|
| 3.1 A | ≥ 30–40 pages of meaningful PDF/Word text; load → extract → preprocess → chunk → retrieve; metadata kept | `knowledge/sources.yaml`, `app/genai/loaders.py`, `ingest.py`, `chunking.py` | 6 documents, 223 pages/sections, 210 meaningful, 162 meaningful PDF pages; per-chunk document/programme/version/page/section metadata; Lab → Documents viewer | VERIFIED |
| 3.1 B | Structured database used for retrieval, filtering, aggregation (not only a vector DB) | `knowledge/catalog.yaml`, `app/genai/catalog.py`, `app/models/knowledge.py`, `api/genai.py` | PostgreSQL catalog (4 scholarships, 27 requirements, 16 funding rows, each quote machine-verified); Discover filters, `catalog_stats` GROUP BY, deterministic eligibility, tracker; `D#` evidence in answers; tests in `tests/test_genai.py` | VERIFIED |
| 3.1 B | Vector database | pgvector 0.8.7, `kb_chunks.embedding vector(384)`, HNSW cosine index (`alembic/versions/0002_knowledge_base.py`) | Five strategy/model combinations; one HNSW index and live PostgreSQL vector check; E1 | VERIFIED |
| 3.1 C | External non-LLM API with meaningful contribution | `app/genai/external.py` (ROR, OpenAlex, Frankfurter), DB cache + stale fallback | Local product endpoints returned ROR, OpenAlex and Frankfurter from a fresh cache; dated `A#` cited in a generated funding answer; cache fallback unit tests | VERIFIED |
| 3.1 | Answers combine multiple sources | `pipeline.py` builds S# + D# + A# context | One answer on the public site cites S4, D2 and A1 (`demo-evidence/README.md`, section 0). 56-case dataset includes multi-source questions. | VERIFIED |
| 3.2 | Generative model performing a meaningful task; fine-tunable model used | Qwen2.5-1.5B-Instruct 4-bit via `mlx_lm.server` (`ml/serve.sh`, `app/genai/llm.py`) | Real browser QLoRA response; E7d generated outputs | VERIFIED |
| 3.3 | Real embedding model; stored, indexed vectors; query embedding; similarity search | `embeddings.py` (bge-small-en-v1.5, e5-small-v2), `retrieval.py` | E1 | VERIFIED |
| 3.4 | ≥ 2 chunking strategies, configurations explained and compared | `chunking.py`: fixed, section-aware (contextual header), semantic | E1 (`e1_chunking_embeddings.json`) | VERIFIED |
| 3.5 | Reranking as a real pipeline stage with before/after evidence | `rerank.py` (ms-marco-MiniLM-L-6-v2; bge-reranker-base compared), `pipeline.py` | E2; Lab → RAG inspector before/after tables | VERIFIED |
| 3.6 | Full RAG pipeline | `pipeline.py`, `generation.py` | Local Assistant answered the GKS GPA question with a citation; E5/E6 end-to-end comparison (56 paired cases, 50 answerable): advanced RAG 0.60 vs basic 0.40 correctness, McNemar p = 0.021 | VERIFIED |
| 3.6 | ≥ 2 advanced techniques, explained; ≥ 1 evaluated against a baseline | Hybrid BM25+dense (RRF), query rewriting (rules/LLM), multi-query, contextual retrieval, adaptive metadata filters, corrective RAG, answer verification | E1 dense vs hybrid, E3 ablation of every technique (full pipeline recall@5 0.543 → 0.718) and E3b CRAG calibration | VERIFIED |
| 3.7 | Prompt engineering; ≥ 2 configurations compared on representative examples | `prompts.yaml` (basic-v1, advanced-v1), Lab → Prompts | E4: 56 paired cases with matching contexts, valid JSON 0/56 vs 50/56, manual abstention analysis | VERIFIED |
| 3.8 | Real fine-tuning of a generative model (QLoRA) | `sft_dataset.py`, `ml/config/qlora_qwen2.5_1.5b.yaml`, `ml/train.sh` | `ml/runs/20261205-214928/` (config, hashes, log, metrics; interrupted after 670, checkpoint 500 selected) | VERIFIED |
| 3.8 | Base vs fine-tuned on the same held-out examples | `evaluation.py::experiment_finetune` | Completed paired E7 (101 cases, plus 69- and 64-case slices) and E7d (37 cases) | VERIFIED |
| 3.8 | Fine-tuned model integrated in the application | `llm.py` adapter per request; Assistant model selector; Lab → Fine-tuning compare | Observed real QLoRA answer and page citation in the local browser | VERIFIED |
| 3.9 | User-facing integrated application showing sources and evidence | `apps/web`: Discover, scholarship detail, Compare, Assistant, Tracker, AI Lab | Browser checks; `npm run lint`, `tsc`, `next build` | VERIFIED |
| 3.2 / 3.8 / 3.9 | Same base and fine-tuned models usable in the **public** application | MLC `q4f16_1` exports on Hugging Face (`faresfadly/scholarai-qwen2.5-1.5b-{base,ckpt500}-q4f16_1-MLC`, pinned commits), WebLLM in the browser (`apps/web/lib/browser-llm.ts`); server keeps retrieval, reranking, prompting and verification | Export chosen on the isolated validation pack (base 11/20, fine-tuned 10/20 vs MLX 10/20, 10/20); staging acceptance 41/41 with real WebGPU generation of both models; UI answer from the fine-tuned model with a verified citation (`testing-report-2.0.md`) | VERIFIED (staging and production, 53/53 each) |
| 3.3 / 3.5 | Same encoders on the free 512 MB API | Pinned ONNX exports, per-channel int8 (`faresfadly/scholarai-onnx-int8-encoders`) | Chosen on development questions only; held-out test precision/hit/recall equal to PyTorch, nDCG@5 0.5708 vs 0.5699 (`eval/results/onnx_parity_int8.json`); peak 430–458 MB on Render | VERIFIED (staging and production, 53/53 each) |
| 4 | ≥ 20 evaluation cases, varied difficulty, multi-source | `eval/questions.yaml` (56 cases) | — | VERIFIED |
| 4 | Six required experiments with quantitative results and examples | `evaluation.py`, `ml/plot_results.py`, `evaluation-report.md` | `eval/results/*.json|csv`, `charts/*.png`: E1 chunking/embeddings, E2 reranking, E3 advanced-RAG ablation, E4 prompts, E5/E6 basic vs advanced RAG and base vs fine-tuned (McNemar), E7–E7d and E8b/E8c base vs fine-tuned vs routed (held-out 30, frozen before the run) | VERIFIED |
| Deliverables | Source code, README with setup, technical report 5–8 pp, evaluation results, fine-tuning code + artifacts, demo instructions | repository branch `generative-ai-final-project`; `docs/academic/` | Technical report PDF 8 pages including author block and references, revised for v2.0.3 on 7 Dec 2026 (local vs production architecture, scholarship analysis and Fit Score, in-sample disclosure) and inspected page by page (`final-submission-checklist.md`); submission itself is the owner's step | VERIFIED |

## Non-functional constraints from the project brief

| Constraint | How it is met | Status |
|---|---|---|
| Existing features preserved | Existing routes and pages preserved. Backend and web test output in takeover evidence. | VERIFIED |
| No mock/hard-coded AI output | Mock provider is not used by any new component; offline model → explicit "generation offline" state, never a canned answer | VERIFIED |
| No fabricated results | All numbers in reports are read from committed result files | VERIFIED |
| CV analysed against a scholarship gives a meaningful Fit Score | Parsers read abbreviated degrees, field names, GPA scales and CV language scores; profile fills gaps; review-only criteria excluded from the score; `docs/academic/testing-report-2.0.md` §10 | VERIFIED (production 7.8 → 50.0 on the same CV; 15 regression tests; v2.0.2) |
| Scholarship requirements extracted accurately and Fit Score never inflated | Multi-source extraction (pages and PDFs) with exact citations; certificates vs self-reported levels; completed vs in-progress degrees; Fit Score from decided evidence only, with coverage, range and formula shown; unknown never scored as failed; `docs/academic/testing-report-2.0.md` §11 | VERIFIED (56 labelled cases and 7 official sources, blind-run and in-sample figures both reported; staging and production acceptance 53/53; v2.0.3) |
| Real scholarships found by search, never invented or shown as open after the deadline | 241 records from official sources with quoted evidence, source and verification date; status computed on the day of the search; unverified values shown as "Unknown" or "Not available"; separate from the corpus and evaluation sets; `docs/discovery.md` | VERIFIED (production 94/94, §13) |
| Accuracy of the scholarship analysis measured on independent cases | 19 official pages and 15 fictional CVs labelled and committed before the first run; blind and after-fix results reported separately; `apps/api/eval/independent_catalog/README.md`, `docs/academic/testing-report-2.0.md` §13 | MEASURED (blind: requirements found 50/72, decisions 188/368, eligibility 60/98; no claim of full accuracy) |
| Usable from 320 to 1920 px | Responsive sweep of every major page at 10 widths in Chromium and WebKit, desktop and mobile emulation, with overlap check and no global overflow hiding; `docs/screenshots/responsive/`; §11.4 | VERIFIED (emulation, not physical devices; v2.0.3) |
| Password reset and email verification delivered by email | Brevo HTTPS API (free, no card); single-use hashed tokens in the URL fragment, 1 h / 24 h, sessions revoked on reset, no enumeration, failures audited; `docs/academic/testing-report-2.0.md` §9 | VERIFIED (staging 38/38, production 36/36 real-inbox checks + UI with Gmail; v2.0.1) |
| No secrets in frontend or git | `.env` ignored, only `.env.example` tracked; no keys required (all APIs keyless); 6 Dec 2026 scan of tracked files found no API keys, tokens or private keys and no file > 5 MB. Only finding: the local/CI seed password of the synthetic demo account is written in README, CI and docs, as on `main` since the first commit — it must not be reused for any deployed account | VERIFIED |
| No student data to external AI providers | Generation is local; profile use opt-in | VERIFIED |
| No paid services | None activated | VERIFIED |
| No admission prediction | Prompt rule, SFT family `chances` and UI guidance. Adapted model refused 3/4 independent prediction requests; remaining failure prevents a universal guarantee. | IMPLEMENTED — NOT VERIFIED |
| Public deployment at $0 (no card, no paid plan, no trial) | Vercel Hobby + Render Free + Supabase Free (production) / Neon Free (staging) + Hugging Face public repos; generation on the visitor's device; `docs/deployment/free-webgpu-2.0.md` | VERIFIED (production: Vercel Hobby, Render Free, Supabase Free; no card on any account) |
| No dependency on the owner's Mac | Web on Vercel, API on Render, data on Supabase, models on Hugging Face, generation in the visitor's browser; keep-alive runs on GitHub's runners (run 47660981227, HTTP 200). The Mac only ran tests | VERIFIED (production) |
| main branch untouched, no force-push | All work on `generative-ai-final-project`; rollback tag `pre-genai-final-project` | VERIFIED |
