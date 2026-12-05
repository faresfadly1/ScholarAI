# Requirements matrix — SENG 378 final-project specification vs ScholarAI 2.0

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
| 3.1 A | ≥ 30–40 pages of meaningful PDF/Word text; load → extract → preprocess → chunk → retrieve; metadata kept | `knowledge/sources.yaml`, `app/genai/loaders.py`, `ingest.py`, `chunking.py` | 6 documents, 223 pages/sections, 210 meaningful, 162 meaningful PDF pages; per-chunk document/programme/version/page/section metadata; Lab → Documents viewer | STATUS:3.1A |
| 3.1 B | Structured database used for retrieval, filtering, aggregation (not only a vector DB) | `knowledge/catalog.yaml`, `app/genai/catalog.py`, `app/models/knowledge.py`, `api/genai.py` | PostgreSQL catalog (4 scholarships, 27 requirements, 16 funding rows, each quote machine-verified); Discover filters, `catalog_stats` GROUP BY, deterministic eligibility, tracker; `D#` evidence in answers; tests in `tests/test_genai.py` | STATUS:3.1B |
| 3.1 B | Vector database | pgvector 0.8.7, `kb_chunks.embedding vector(384)`, HNSW cosine index (`alembic/versions/0002_knowledge_base.py`) | 5 indexes (3 strategies × bge, 2 × e5) queried in E1 | STATUS:3.1Bv |
| 3.1 C | External non-LLM API with meaningful contribution | `app/genai/external.py` (ROR, OpenAlex, Frankfurter), DB cache + stale fallback | Live calls verified (ROR record for Seoul National University, OpenAlex stats, ECB KRW→TRY rate); `A#` evidence in answers; mocked cache/stale tests | STATUS:3.1C |
| 3.1 | Answers combine multiple sources | `pipeline.py` builds S# + D# + A# context | Eval cases of type `multi_source`; assistant evidence panel | STATUS:3.1M |
| 3.2 | Generative model performing a meaningful task; fine-tunable model used | Qwen2.5-1.5B-Instruct 4-bit via `mlx_lm.server` (`ml/serve.sh`, `app/genai/llm.py`) | E4–E7 generations | STATUS:3.2 |
| 3.3 | Real embedding model; stored, indexed vectors; query embedding; similarity search | `embeddings.py` (bge-small-en-v1.5, e5-small-v2), `retrieval.py` | E1 | STATUS:3.3 |
| 3.4 | ≥ 2 chunking strategies, configurations explained and compared | `chunking.py`: fixed, section-aware (contextual header), semantic | E1 (`e1_chunking_embeddings.json`) | STATUS:3.4 |
| 3.5 | Reranking as a real pipeline stage with before/after evidence | `rerank.py` (ms-marco-MiniLM-L-6-v2; bge-reranker-base compared), `pipeline.py` | E2; Lab → RAG inspector before/after tables | STATUS:3.5 |
| 3.6 | Full RAG pipeline | `pipeline.py`, `generation.py` | Assistant, E5/E6 | STATUS:3.6 |
| 3.6 | ≥ 2 advanced techniques, explained; ≥ 1 evaluated against a baseline | Hybrid BM25+dense (RRF), query rewriting (rules/LLM), multi-query, contextual retrieval, adaptive metadata filters, corrective RAG, answer verification | E3 ablation, E3b CRAG calibration | STATUS:3.6A |
| 3.7 | Prompt engineering; ≥ 2 configurations compared on representative examples | `prompts.yaml` (basic-v1, advanced-v1), Lab → Prompts | E4 | STATUS:3.7 |
| 3.8 | Real fine-tuning of a generative model (QLoRA) | `sft_dataset.py`, `ml/config/qlora_qwen2.5_1.5b.yaml`, `ml/train.sh` | `ml/runs/<id>/` (config, data hashes, environment, log, metrics) | STATUS:3.8T |
| 3.8 | Base vs fine-tuned on the same held-out examples | `evaluation.py::experiment_finetune` | E7 (`e7_base_vs_finetuned.json`) | STATUS:3.8C |
| 3.8 | Fine-tuned model integrated in the application | `llm.py` adapter per request; Assistant model selector; Lab → Fine-tuning compare | Browser check | STATUS:3.8I |
| 3.9 | User-facing integrated application showing sources and evidence | `apps/web`: Discover, scholarship detail, Compare, Assistant, Tracker, AI Lab | Browser checks; `npm run lint`, `tsc`, `next build` | STATUS:3.9 |
| 4 | ≥ 20 evaluation cases, varied difficulty, multi-source | `eval/questions.yaml` (56 cases) | — | STATUS:4Q |
| 4 | Six required experiments with quantitative results and examples | `evaluation.py`, `ml/plot_results.py`, `evaluation-report.md` | `eval/results/*.json|csv`, `charts/*.png` | STATUS:4E |
| Deliverables | Source code, README with setup, technical report 5–8 pp, evaluation results, fine-tuning code + artifacts, demo instructions | repository branch `generative-ai-final-project`; `docs/academic/` | — | STATUS:DEL |

## Non-functional constraints from the project brief

| Constraint | How it is met | Status |
|---|---|---|
| Existing features preserved | Original routes, pages and 53 baseline tests untouched; full suite passes | STATUS:NF1 |
| No mock/hard-coded AI output | Mock provider is not used by any new component; offline model → explicit "generation offline" state, never a canned answer | STATUS:NF2 |
| No fabricated results | All numbers in reports are read from committed result files | STATUS:NF3 |
| No secrets in frontend or git | `.env` ignored; no keys required (all APIs keyless) | STATUS:NF4 |
| No student data to external AI providers | Generation is local; profile use opt-in | STATUS:NF5 |
| No paid services | None activated | STATUS:NF6 |
| No admission prediction | Prompt rule, SFT family `chances`, eval behaviour `refuse_prediction`, UI notes | STATUS:NF7 |
| main branch untouched, no force-push | All work on `generative-ai-final-project`; rollback tag `pre-genai-final-project` | STATUS:NF8 |
