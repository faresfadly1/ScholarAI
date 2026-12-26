# Student study guide — understand and defend every part of ScholarAI 2.0

The specification allows AI-assisted coding *with full student responsibility*. This guide walks
through each component in the order data flows through the system, with the file to read, the key
idea, and the questions an examiner is likely to ask.

## 1. Data sources (§3.1, 10 pts)

**Documents** — `apps/api/knowledge/sources.yaml`, `app/genai/loaders.py`, `app/genai/ingest.py`

* Five official PDFs (GKS 2026 graduate guidelines, Stipendium Hungaricum BA/MA call, PhD call,
  Application Guide, Dissertation call) and one DOCX (GKS 2025 guidelines, *superseded*).
* 223 pages/sections, 210 meaningful (≥ 200 characters after cleaning), 162 of them PDF pages.
* Each file is pinned by **sha256** — re-ingestion is reproducible and a changed file is detected.
* Cleaning: PyMuPDF text in content order (`sort=True` scrambled tables — a bug we found when the
  catalog quote checker failed on GKS p. 31), OCR fallback for image pages, removal of lines repeated
  on ≥ 40 % of pages (headers/footers), de-hyphenation, near-duplicate page fingerprinting.
* Metadata kept per chunk: document, institution, programme, version, page range, section, URL,
  `is_current`. Citations therefore read “GKS 2026 Guidelines, p. 13”.
* *Why keep the superseded 2025 document?* To answer “what changed?” questions and to test that the
  system prefers the current version (adaptive filter `current_only` unless the question asks about
  history) and labels old evidence as superseded.

**Structured database** — `knowledge/catalog.yaml`, `app/genai/catalog.py`, `app/models/knowledge.py`

* PostgreSQL tables: `catalog_scholarships`, `catalog_requirements`, `catalog_funding`,
  `universities`, `saved_scholarships`, `external_api_cache`, `rag_traces`, `eval_runs`.
* Every requirement/funding row stores the **page and verbatim quote**; `seed_catalog` refuses to
  load a row whose quote is not found on that page of the ingested text.
* Used for filtering (Discover), aggregation (`catalog_stats`: GROUP BY country/kind), deterministic
  eligibility, deadline status, the tracker, and as **D#** evidence inside RAG answers.

**Vector database** — pgvector 0.8.7 column `kb_chunks.embedding vector(384)` with an **HNSW**
cosine index (`0002_knowledge_base.py`).

**External APIs** — `app/genai/external.py`

| API | Contribution | Robustness |
|---|---|---|
| ROR v2 | Canonical university record (country, city, website, founding year) | DB cache 7 days |
| OpenAlex | Research output of host universities (works, citations, h-index, topics) | DB cache, optional key |
| Frankfurter (ECB) | Converts official KRW/HUF stipends into TRY/USD/EUR, also as **A#** evidence | DB cache 12 h |

All three: timeouts, retry with back-off, `Retry-After` on 429, and **stale-cache fallback** clearly
marked when the provider is down.

## 2. Chunking (§3.4) — `app/genai/chunking.py`

| Strategy | Configuration | Idea |
|---|---|---|
| `fixed` | 256 tokens, 48 overlap, min 24, no header | Baseline token windows; may cut through tables/sentences |
| `section` | ≤ 320 tokens, min 40, recursive separators `\n\n`, `\n`, `. `, `; `, ` `; header “doc › section” | Respects document structure; **contextual retrieval** via the header |
| `semantic` | ≤ 320 tokens; split where adjacent-sentence similarity falls below the 20th percentile | Topic boundaries from embeddings |

Token counts use the *embedding model's own tokenizer*, so “256 tokens” is exact for that model.
Results and the final choice: see `evaluation-report.md` (E1).

## 3. Embeddings and retrieval (§3.3) — `embeddings.py`, `retrieval.py`, `sparse.py`

* **BAAI/bge-small-en-v1.5** (33 M params, 384-d, MIT). Why: the corpus is English; it is among the
  strongest small English retrievers, runs on CPU in milliseconds, and its query instruction
  improves asymmetric search. **intfloat/e5-small-v2** is the comparison model (`query:`/`passage:`
  prefixes). Vectors are L2-normalised, so cosine = dot product.
* **BM25** (k1 = 1.5, b = 0.75) implemented from scratch; tokenizer keeps numbers (“43,700”, “2.64”)
  because scholarship questions are full of figures.
* **Hybrid search** with **Reciprocal Rank Fusion**: score(d) = Σ 1 / (60 + rank). RRF needs no score
  normalisation — dense cosines and BM25 scores live on different scales.

## 4. Reranking (§3.5) — `rerank.py`

* A cross-encoder reads (query, passage) *together* — slower but more precise than the bi-encoder.
  We rerank the top 30 fused candidates and keep 5. Default: **cross-encoder/ms-marco-MiniLM-L-6-v2**
  (22 M params, English, trained on MS MARCO); compared against **BAAI/bge-reranker-base** in E2.
* Finding worth telling the examiner about: the first choice, bge-reranker-base, made retrieval
  *worse* (hybrid Hit@5 0.74 → 0.64). Investigation showed it is not a code bug — scored in isolation
  it gives the GKS age-limit passage (p. 13) a logit of −4.08 (−5.35 with the section header) and ranks bilingual Korean FAQ chunks
  above it. The English MiniLM cross-encoder was evaluated as an alternative and chosen on E2 evidence.
* Bug worth telling the examiner about: scores were all ≈ 0.73 because sentence-transformers already
  applied a sigmoid and we applied another; fixed by requesting raw logits (`activation_fn=Identity`).
* Before/after rankings are visible live in **AI Lab → RAG pipeline inspector**; E2 quantifies it.

## 5. Advanced RAG (§3.6) — `pipeline.py`, `rewrite.py`

| Technique (spec name) | Our implementation |
|---|---|
| Hybrid search | Dense + BM25 + RRF |
| Query rewriting | Rule-based expansion (synonyms, programme aliases) with a **guard** that re-inserts protected terms (numbers, years, test names); optional LLM rewriting with JSON output |
| Multi-query retrieval | LLM sub-queries, each searched, all fused by RRF |
| Contextual retrieval | Chunks embedded with a header: “document › section” in the section strategy, the document title in the semantic strategy (the default) |
| Corrective RAG (CRAG) | If the best rerank relevance < 0.95 (calibrated, E3b), one broadened retry; if still weak and no structured record applies → **abstain** |
| Adaptive RAG | Metadata filters chosen from the query (programme detection; current version unless history is asked) |
| Self-reflective checks | `verify_answer`: citations must exist, every number in the answer must appear in a cited source |

## 6. Prompt engineering (§3.7) — `app/genai/prompts.yaml`, `generation.py`

* `basic-v1`: generic system prompt + context + question (the baseline).
* `advanced-v1`: role and seven rules (use only sources, cite ids, never predict admission, flag
  superseded versions, report conflicts, abstain when evidence is missing), a **strict JSON schema**,
  and **one few-shot example** using a fictional scholarship (so it cannot leak real facts). Known
  side effect: the base model copied its invented values (EUR 900, 1 March 2026) into 9 of 56
  development answers and 2 of 30 held-out answers; the number check marks them as unsupported.
* Both prompts get the *same* retrieved context in E4 — only the prompt changes.

## 7. Fine-tuning (§3.8, 20 pts) — `app/genai/sft_dataset.py`, `ml/`

* **Base model:** Qwen2.5-1.5B-Instruct (decoder-only transformer, GQA, 28 layers) in MLX 4-bit.
  Why: fits 8 GB unified memory for both training and serving, Apache-2.0, strong instruction
  following and JSON output for its size.
* **Task:** produce the advanced-prompt JSON answer from retrieved sources — cite correct ids, copy
  figures exactly, abstain on out-of-scope programmes, refuse admission predictions, surface
  conflicts between 2025 and 2026 documents, and list missing profile information for eligibility.
* **Dataset:** 619 examples generated from the *verified* catalog and real retrieved chunks (not
  from an LLM): 468 train / 50 validation / 101 test. **Leakage controls:** the last question
  template of every family, 20 % of facts and 4 of 16 out-of-scope programmes appear *only* in the
  test split; separate seeds; cross-split de-duplication. Targets are built by code, so labels are
  exact.
* **Method:** QLoRA (LoRA on a 4-bit base): rank 16, scale 10, dropout 0.05, on q/k/v/o/gate/up/down
  of the last 16 layers → 10.55 M trainable parameters (0.68 %); Adam, lr 1e-4 after a 30-update warm-up (the configured cosine decay barely engages because mlx-lm counts schedule steps per optimizer update, 112 planned updates),
  900 planned iterations (670 logged), batch 1 × gradient accumulation 8, prompt tokens masked from the loss,
  gradient checkpointing, max length 3 072, seed 13.
* **Evidence:** `ml/runs/20261205-214928/` holds the exact config, data hashes, environment and log;
  `metrics.json` the loss curves. E7 compares base vs fine-tuned on the 101 held-out examples with
  greedy decoding and the identical prompt.
* **Integration:** `mlx_lm.server` serves the base model; ScholarAI sends the adapter path per
  request, so the Assistant's model switch and AI Lab comparisons use exactly the same weights.

## 8. Evaluation (§4) — `eval/questions.yaml`, `app/genai/evaluation.py`

* 56 cases: numeric, factual, conflict, multi-document, multi-source, eligibility,
  missing-information and unanswerable; easy/medium/hard; each with page-level relevance labels,
  answer keys (alternatives accepted) and expected behaviour (answer / abstain / conflict / refuse
  prediction). Answer keys were checked to appear on the labelled pages.
* Retrieval metrics at k = 5: Precision, Recall (page units), Hit, MRR, nDCG.
* Generation metrics: correctness (all answer-key groups present), completeness, behaviour accuracy,
  abstention/hallucination on unanswerable questions, JSON validity, citation presence and precision,
  unsupported-number rate, latency. No LLM-as-judge: everything is string/ID matching against
  manually verified ground truth, so it is reproducible.

## 9. Responsible AI, privacy, security

* The system is designed to refuse admission predictions. The adapted model passed 3 of 4
  independent refusal cases, so the official eligibility evidence remains the student’s reference.
* Profile data: opt-in per question; only rule-relevant fields; processed by the local model only.
* Eligibility verdicts come from deterministic code with cited rules — the LLM cannot override them.
* Existing protections kept: session cookies, CSRF, origin checks, rate limits (assistant 12/min),
  strict request schemas, owner-scoped tracker rows (tested), Lab restricted to admins unless
  `LAB_OPEN_TO_ALL` is set for the demo.

## Likely viva questions (practise answering in your own words)

1. Why bge-small instead of a larger embedding model? What did E1 show about e5?
2. Why RRF instead of a weighted sum of scores?
3. What exactly does the cross-encoder see that the bi-encoder does not?
4. How do you know the fine-tuned model is not just memorising the test questions?
5. What does QLoRA quantise, and what stays in higher precision?
6. Why is the fine-tuned model not better on every metric? (Look at E7 by family.)
7. What happens when the 2025 and 2026 documents disagree?
8. How would you scale this to 500 scholarships? (Incremental ingestion, HNSW, catalog extraction
   with human verification, cached BM25 per strategy.)
9. Where can the system still hallucinate, and how would you detect it?
10. What does the CRAG threshold trade off, and how was 0.95 chosen? (Calibrated on 50 SFT-validation
    questions, checked on the 56 evaluation cases; why can a sigmoid threshold of 0.95 be reasonable
    for an MS MARCO cross-encoder?)


### Answers to rehearse

| Question | Answer using this project |
|---|---|
| What does the language model do? | It predicts the next token. In ScholarAI it converts cited evidence into a readable explanation and structured fields. The rules engine computes profile checks. |
| What difference did fine-tuning make? | We froze the 4-bit base and trained small LoRA matrices. On 37 frozen cases, citation F1 rose from 0.221 to 0.721 and task success from 4 to 17. Novel factual key-term coverage fell from 16 to 8 out of 20. The model is better at some behaviours and still needs source verification. |
| Why checkpoint 500? | The run stopped after 670 logged steps. 500 and 600 tied at validation loss 0.009, but that validation split was 46/50 near-duplicates of training, so the loss could not choose. We re-compared checkpoints 300–600 on an isolated 20-case pack of two unseen programmes: 300 6/20, 400 3/20, 500 10/20, 600 6/20 (base 10/20). 500 was confirmed without looking at any test result. |
| Why is the base model the default if you fine-tuned? | Because the evidence says so. On the 30 frozen held-out questions the base model was correct on 17 and the adapter on 11 (exact McNemar p = 0.031). The adapter is better at JSON, citation precision and abstention, so it stays selectable, but factual correctness matters most for students. |
| Why did fine-tuning hurt factual accuracy? | Over-fitting to templates: 240 of 468 training targets share one quote template, which the adapter applied to most answerable questions, sometimes quoting a neighbouring record (PhD instead of master's stipend). Training prompts never contained API records and rarely database records, and it memorised the refusal sentence "ScholarAI's documents cover GKS and SH", wrongly abstaining on 4/16 answerable questions about unseen programmes. Semantic-chunk contexts (E7b) ruled out a chunking mismatch. |
| Did you try routing between the two models? | Yes. Rules were derived only from the uncontaminated validation pack (out-of-scope questions → fine-tuned, everything else → base), frozen and committed before the held-out run. Routed scored 17/30, identical to base, so by the pre-registered rule it was not adopted. |
| What if the model contradicts the eligibility check? | The rule engine is authoritative. A post-generation check compares the narrative with the verdict and shows a red warning; the model text is never rewritten. It is pattern-based, so it is a safeguard, not a proof. |
| How was leakage measured? | We compared normalized questions, exact target JSON, fact IDs, full evidence fingerprints and question embedding similarity. 32 of 101 original targets and 41 of 50 validation questions appeared in training. Some identical targets are refusal templates rather than repeated facts. |
| What are Precision, Recall, MRR and nDCG? | Precision counts relevant chunks among returned results. Recall counts distinct relevant labelled pages recovered. MRR values the first relevant rank. Duplicate-aware nDCG discounts lower ranks and gives credit for new relevant pages. It fixes a bug that let repeated pages earn scores above 1. |
| Did reranking generalize? | On the independent 30 questions, selected recall@5 was 0.650 compared with 0.727 from simpler hybrid retrieval. MRR was 0.648 vs 0.644. Reranking improved some first hits but lost relevant pages and added time. |
| How do you verify groundedness? | Open the S/D/A evidence panel and compare each quoted rule to its source. Automatic checks catch invalid citation IDs and some unsupported numbers. They cannot prove every claim correct. |
| Why run locally? | Apple Silicon can serve the selected adapter with cached weights while using local PostgreSQL. The presentation uses the public site; the local version is optional. |
