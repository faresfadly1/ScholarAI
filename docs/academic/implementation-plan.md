# Implementation plan and execution log

Branch: `generative-ai-final-project` · rollback tag: `pre-genai-final-project` (pushed to origin).
Rule followed throughout: small commits, nothing merged into `main` until verified, no force-push.

| Phase | Scope | Main files | Status |
|---|---|---|---|
| 0 | Inspect repo + spec, rollback tag, branch, baseline tests (53 passing) | — | Done |
| 1 | Curated corpus: 5 official PDFs + 1 superseded DOCX, sha256-pinned manifest | `apps/api/knowledge/sources.yaml` | Done |
| 2 | Loaders (PyMuPDF text + OCR fallback, DOCX paragraphs/tables), cleaning, header/footer removal, near-duplicate detection | `app/genai/loaders.py` | Done |
| 3 | Three chunking strategies; two embedding models; pgvector HNSW index; incremental indexing | `app/genai/chunking.py`, `embeddings.py`, `ingest.py`, `alembic/versions/0002_knowledge_base.py` | Done |
| 4 | Structured catalog (scholarships, requirements, funding, universities) with quote verification; deterministic eligibility | `knowledge/catalog.yaml`, `app/genai/catalog.py` | Done |
| 5 | External APIs: ROR, OpenAlex, Frankfurter with DB cache, retries, stale fallback | `app/genai/external.py` | Done |
| 6 | Retrieval: dense, BM25, hybrid RRF, query rewriting (rules / LLM), multi-query, adaptive metadata filters, cross-encoder reranking, CRAG gate | `sparse.py`, `retrieval.py`, `rewrite.py`, `rerank.py`, `pipeline.py` | Done |
| 7 | Generation: versioned basic/advanced prompts, source numbering (S/D/A), JSON schema, answer verification | `prompts.yaml`, `generation.py`, `llm.py` | Done |
| 8 | Fine-tuning: leakage-controlled SFT dataset, QLoRA on Qwen2.5-1.5B-Instruct (MLX), run logging | `app/genai/sft_dataset.py`, `ml/` | Done |
| 9 | Evaluation: 56-case set, experiments E1–E7, JSON/CSV/DB results, charts | `eval/questions.yaml`, `app/genai/evaluation.py`, `eval/results/` | See evaluation report |
| 10 | API routes + tests (catalog, tracker, assistant, external, lab) | `app/api/genai.py`, `tests/test_genai.py` | Done |
| 11 | UI: Discover, Tracker, Assistant, AI Research & Evaluation Lab | `apps/web/components/{discover,grounded-assistant,lab}.tsx` | Done |
| 12 | Documentation, acceptance report, GO/NO-GO | `docs/academic/` | In progress |

## Engineering decisions worth defending in the viva

1. **Local-first.** Every model runs on the laptop: no per-token cost, no profile data leaves the
   machine, and the live demo does not depend on a third-party quota.
2. **The LLM never decides eligibility.** Eligibility is computed by deterministic rules from the
   verified catalog; the model only explains and cites. This is the main hallucination control.
3. **Opt-in ML dependency group.** PyTorch is installed with `uv sync --group genai`; CI and the
   free web deployment stay small and the test-suite runs without model weights.
4. **One served model, two variants.** `mlx_lm.server` loads the 4-bit base model once and applies
   the LoRA adapter per request, so the UI switch between base and fine-tuned is instant and the
   comparison is exactly controlled (same weights, same decoding).
