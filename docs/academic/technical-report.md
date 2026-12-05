# ScholarAI 2.0 — Grounded, Fine-Tuned Scholarship Assistant

**Technical report — SENG 378 Generative AI final project** · OSTİM Technical University ·
Instructor: Dr. Aytaç Gökçe · Repository branch `generative-ai-final-project`

## 1. Problem and value

International students decide where to apply from long official calls — the 2026 Global Korea
Scholarship (GKS) graduate guidelines alone are 71 pages — whose rules change every year (the
monthly allowance, age limit and deadlines differ between the 2025 and 2026 GKS guidelines).
Typical failure modes are misreading a GPA conversion rule, using last year's figure, or missing a
deadline. Generic chatbots make this worse: they answer confidently from stale training data and
cannot cite a page.

ScholarAI 2.0 turns official calls into (i) a verified, queryable catalog in which every rule and
amount carries its page and verbatim quote, (ii) a deterministic eligibility check against the
student's profile, and (iii) a grounded assistant that draws on document pages (S#), database records (D#), and dated public data (A#). It is designed
to refuse admission predictions and abstain when evidence is insufficient. The value over a search box is synthesis across sources with
verifiable evidence; the value over a chatbot is that students can inspect the source behind a cited claim.

## 2. Architecture

```mermaid
flowchart LR
  subgraph Sources
    PDF[Official PDFs + DOCX<br/>sha256-pinned]:::src
    CAT[catalog.yaml<br/>page + quote per row]:::src
    API[ROR · OpenAlex · Frankfurter]:::src
  end
  PDF --> L[Loaders + cleaning] --> C[Chunking: fixed / section / semantic] --> E[bge-small / e5-small embeddings]
  E --> V[(pgvector HNSW)]
  C --> B[BM25 index]
  CAT --> DB[(PostgreSQL catalog)]
  API --> X[(API cache)]
  Q[Question] --> RW[Rewrite / multi-query / adaptive filters]
  RW --> V & B --> F[RRF fusion] --> R[Cross-encoder rerank] --> G{CRAG gate}
  G -->|weak| RW
  G --> CTX[Context S# + D# + A#]
  DB --> CTX
  X --> CTX
  CTX --> P[Prompt advanced-v1] --> M[Qwen2.5-1.5B 4-bit<br/>+ QLoRA adapter] --> VF[Answer verification]
  VF --> UI[Assistant · Discover · Tracker · AI Lab]
  classDef src fill:#eaf3ed,stroke:#227557
```

**Stack.** Next.js 16/React 19 front end (existing design system reused); FastAPI + SQLAlchemy +
Alembic; PostgreSQL 18 with pgvector 0.8.7; sentence-transformers for embeddings and the
cross-encoder; MLX / mlx-lm for QLoRA training and local serving on Apple Silicon. The local demonstration runs on an 8 GiB Apple M2. The academic deployment has no new hosting costs.

**Data sources (§3.1).**

| Source | Content | Role in answers |
|---|---|---|
| Documents | GKS 2026 graduate guidelines (71 pp.), Stipendium Hungaricum BA/MA call, PhD call, Application Guide, Dissertation call (PDF); GKS 2025 guidelines (DOCX, superseded). 223 pages/sections, **210 meaningful**, of which **162 meaningful PDF pages** | Retrieved passages, cited `title, p. N` |
| PostgreSQL | 4 scholarships, 27 requirements, 16 funding items, 8 universities — each requirement/funding row has a source page and verbatim quote checked against the ingested text at load time; user tracker rows; RAG traces; evaluation runs | Filtering, aggregation, deterministic eligibility, deadline status, `D#` evidence |
| External APIs | ROR (organisation registry), OpenAlex (research output), Frankfurter (ECB exchange rates) | University enrichment, stipend conversion, `A#` evidence |

**Document processing.** PyMuPDF text extraction in content order (an earlier `sort=True` setting
interleaved table columns — detected because catalog quotes failed verification), OCR fallback,
removal of lines repeated on ≥ 40 % of pages, de-hyphenation, whitespace normalisation,
near-duplicate page detection, DOCX parsing of paragraphs *and* tables split at heading styles.
Each chunk stores document, programme, version, `is_current`, page range and section.

## 3. Retrieval

**Chunking (§3.4).** *Fixed*: 256-token windows with 48-token overlap. *Section-aware*: headings
detected by pattern (numbered, symbol-led, upper-case), recursive splitting on paragraph → line →
sentence → clause → word boundaries to ≤ 320 tokens, merging fragments < 40 tokens, and a contextual
header “document › section” prepended for embedding (contextual retrieval). *Semantic*: sentence
embeddings, breakpoints where adjacent similarity falls below the 20th percentile, ≤ 320 tokens.
Tokens are counted with the embedding model's own tokenizer.

**Embeddings (§3.3).** `BAAI/bge-small-en-v1.5` (384-d, 33 M parameters, MIT): strong small English
retriever with a query instruction suited to asymmetric question → passage search, CPU-friendly
(the corpus is English). `intfloat/e5-small-v2` is the comparison model. Normalised vectors in a
pgvector `vector(384)` column with an HNSW cosine index; query embeddings are LRU-cached.

**Sparse + hybrid.** A BM25 index (k1 = 1.5, b = 0.75) with a tokenizer that keeps numbers and
percentages; dense and BM25 lists (and every query variant) are fused with Reciprocal Rank Fusion
(k = 60), which needs no score calibration between heterogeneous retrievers.

**Reranking (§3.5).** A cross-encoder scores (question, passage) pairs jointly for the top 30 fused
candidates and keeps 5. Two were compared in E2: `BAAI/bge-reranker-base` (278 M parameters,
multilingual) and `cross-encoder/ms-marco-MiniLM-L-6-v2` (22 M, English); the latter is the default
(see §6 for why). Raw logits are kept and mapped through one
sigmoid into a 0–1 relevance used by the CRAG gate.

**Advanced RAG (§3.6).**

| Technique | Why it fits this problem |
|---|---|
| Hybrid BM25 + dense (RRF) | Questions contain exact figures, programme names and test names that lexical matching handles well and embeddings blur |
| Query rewriting (rules; optional LLM) with a guard that re-inserts protected terms | Students write “GPA cutoff”, “SH”, “KGSP”; documents say “CGPA”, “Stipendium Hungaricum”, “GKS” |
| Multi-query (LLM sub-queries) | Multi-part questions (e.g. stipend *and* insurance) |
| Contextual retrieval | Many pages contain generic phrases (“Applicants must…”); the section header disambiguates which programme/section |
| Adaptive metadata filters | Programme detected from the question; current documents only unless the question asks about changes |
| Corrective RAG | If the best rerank relevance is below the threshold, one broadened retry; if still weak and no structured record applies, abstain |
| Answer verification (self-reflective check) | Checks citation IDs and flags numbers absent from supporting text |

Calibration of the CRAG threshold (E3b): the gate compares the sigmoid of the best cross-encoder
logit with a threshold chosen on the SFT validation split (42 in-scope, 8 out-of-scope questions),
not on the evaluation set. The initial value 0.15 never fired; **0.95** abstained on all 8
out-of-scope calibration questions with no false abstentions, and on the 56 evaluation cases caught
4 of 6 out-of-scope questions while wrongly flagging 3 of 50 answerable ones (balanced accuracy
0.803). The trade-off is explicit: a higher threshold refuses more unsupported questions but also
more answerable ones (0.99: 24 % false abstentions).

## 4. Generation and prompt engineering (§3.2, §3.7)

Sources are numbered `S#` (document chunks; superseded versions labelled), `D#` (catalog and
deterministic eligibility records) and `A#` (API records). Two versioned prompt configurations live
in `app/genai/prompts.yaml`:

* **basic-v1** — generic assistant instruction, context, question (baseline).
* **advanced-v1** — role; seven rules (sources only, cite ids, never predict or guarantee admission,
  prefer current versions and flag superseded ones, report conflicts, list missing information,
  abstain with `insufficient_evidence`); a strict JSON schema (`answer`, `key_facts[{fact,source}]`,
  `missing_information`, `conflicts`, `next_steps`, `citations`, `insufficient_evidence`); one
  few-shot example about a fictional scholarship (so the example cannot leak real facts).

The eligibility verdict is computed deterministically and passed in as a `D#` record; the model is
instructed to explain it, never to recompute it. Generated answers are checked by `verify_answer`
and the checks are shown in the UI.

## 5. Fine-tuning (§3.8)

Details and full results: `fine-tuning-report.md`.

* **Base model:** Qwen2.5-1.5B-Instruct (decoder-only transformer, 28 layers, grouped-query
  attention, Apache-2.0), 4-bit MLX weights. Chosen because it is an instruction model we could train (QLoRA) and serve on 8 GB unified memory with comfortable headroom for
  3 k-token prompts, and it already follows JSON-format instructions. A 3 B model was not attempted:
  its 4-bit weights plus training activations would leave little memory for the OS, the database
  and the encoders during the live demo.
* **Task:** given the advanced prompt with retrieved sources, produce the grounded JSON answer —
  exact figures with correct source ids, abstention for out-of-scope programmes, refusal to predict
  admission, conflict reporting between 2025 and 2026 documents, and missing-information lists for
  eligibility questions.
* **Data:** 619 examples (468 train / 50 validation / 101 test) generated programmatically from the
  verified catalog and real retrieved chunks; target records can be traced to the evidence.
  Leakage controls: test-only question templates, 20 % test-only facts, 4 test-only out-of-scope
  programmes, independent seeds, cross-split de-duplication.
* **Method:** QLoRA — LoRA rank 16, scale 10, dropout 0.05 on all attention and MLP projections of
  the top 16 layers (10.55 M trainable parameters, 0.68 %); Adam, learning rate 1e-4 with 30-update
  warm-up; batch 1 with 8-step gradient accumulation; 900 planned iterations; prompt tokens masked; gradient checkpointing; seed 13.
* **Results:** the run stopped after iteration 670. Validation loss fell from 1.174
  before the first update to 0.009 at 500 and 600 (reported precision).
  Checkpoint 500 was selected on validation evidence before held-out inference. The remaining
  optimizer state was not saved, and the original run remains preserved.
* **Integration:** `mlx_lm.server` loads the base model once and applies the adapter per request;
  the Assistant's model selector and the AI Lab comparison use it.

## 6. Evaluation (§4)

Full tables, per-case files and examples: `evaluation-report.md`; raw results in
`apps/api/eval/results/`. The evaluation set has 56 hand-built cases (types: numeric, factual,
conflict, multi-document, multi-source, eligibility, missing information, unanswerable; three
difficulty levels), each with page-level relevance labels, answer keys and the expected behaviour.

| Experiment | Observed result |
|---|---|
| E1, 50 cases | BGE dense recall@5: fixed 0.267, section 0.512, semantic 0.543. Semantic hybrid with MiniLM reranking reached 0.641. |
| E2, 50 cases | Semantic hybrid recall@5 0.597 → 0.641, MRR 0.456 → 0.511, corrected nDCG 0.465 → 0.516 with MiniLM (bge-reranker-base 0.538 at 4.9× the latency). Mean latency 21 → 541 ms. |
| E3, 50 cases | Each technique alone moved recall@5 by at most ±0.07 from dense 0.543; the full pipeline (hybrid + rules rewrite + filters + rerank) reached 0.718 recall, 0.82 hit, 0.621 nDCG at 525 ms. LLM rewriting lowered recall (0.718 → 0.691 in the full pipeline). |
| Independent retrieval, 30 cases | Selected recall@5 0.650 versus hybrid 0.727. MRR 0.648 vs 0.644. Re-scored nDCG 0.570 vs 0.584. |
| E3b, 56 cases | At threshold 0.95, 4/6 out-of-scope cases were rejected and 3/50 answerable cases were incorrectly rejected. |
| E4, 56 cases | Basic vs advanced prompt, identical context: 62% vs 64% answer correctness (50 answerable), 0/56 vs 50/56 valid JSON. Manual abstention/refusal review: 4/6 vs 1/6 in the answer text. |
| E5/E6, 56 cases | Correctness: basic RAG 0.40, advanced + base 0.60, advanced + fine-tuned 0.42. Advanced vs basic McNemar p = 0.012; fine-tuned vs base p = 0.29 (n.s.). Fine-tuned: abstention 6/6, hallucination 0/6, JSON 0.96, citation precision 0.55 (base 3/6, 0.40). |
| E7, 101 cases | Task success 16/101 → 76/101. Removing identical targets: 10/69 → 48/69. The split still shares facts and templates with training. |
| E7d, 37 cases | Corrected task success 4/37 base vs 17/37 adapted. Citation F1 0.221 vs 0.721. Exact gold-quote hit rate 4/20 vs 3/20, and key-term coverage dropped 16/20 to 8/20. |

The preserved historical ranking files use a duplicate-sensitive nDCG calculation whose
per-case values can exceed 1. Re-scoring awards gain for new relevant pages only. It preserves
the recorded retrieval order and metrics such as recall and MRR.

## 7. Responsible AI, privacy and security

* The prompt and UI prohibit admission predictions, but a small language model can violate
  the instruction. The adapted model correctly refused 3 of 4 independent prediction cases.
* Eligibility is rule-based and cited; uncertainty is explicit (`unknown` instead of a guess;
  partial nationality lists are never treated as exclusions).
* Profile use is opt-in per question; only rule-relevant fields are mapped; generation is local, so
  no student data reaches a third-party AI provider. External APIs only receive institution names
  and currency codes.
* Existing controls retained: session cookies + CSRF + origin checks, strict request schemas, rate
  limits on the assistant/lab/external endpoints, owner-scoped tracker rows (tested), the shared
  demo account cannot persist data, AI Lab operator controls are restricted to administrators in production. The loopback
  launcher opens the lab for academic review.
* Reproducibility: pinned document hashes, committed configs, seeds, data hashes per training run,
  and scripts that regenerate every number in this report.

## 8. Deployment and resource use

The generative stack is local by design: an 8 GB laptop runs the 4-bit 1.5 B model (≈ 1 GB), two
small encoders and the cross-encoder. PyTorch is an opt-in dependency group so CI and the existing
free web deployment (Vercel + Render + Supabase) stay unchanged; the full 2.0 stack needs a larger
inference environment. An Oracle ARM candidate exists on paper; CPU portability, measured
capacity and staging are unverified. No new provider resources were activated.
Demo topology: browser → Next.js → FastAPI → PostgreSQL/pgvector + mlx_lm.server, all on
127.0.0.1.

## 9. Limitations and future work

The original test split overlaps training targets (32 of 101), and 5 questions appear in
both splits. The initial validation split also reuses 41 of 50 training questions. A separate
20-case validation pack reserves two new programmes for future model selection. Some duplicated targets are fixed refusal templates. The separate 37-case
test was frozen and reserved for assessment. The model improved response structure and
citation alignment, while exact quotation and key-term coverage on novel factual cases
declined. One adapted response had a contradictory eligibility summary even though it
listed the correct rule statuses. The supported-number check also marked a cited page
number in a correctly sourced answer. These checks are proxies for faithfulness.

The semantic live context differs from the section-aware training context. The paired
context study is needed to quantify the effect. The frozen independent retrieval test
showed a real recall and latency cost from reranking and version selection. Current
application dates are kept in a separately maintained opportunity watch so updates do
not change the evaluation corpus.

## 10. Conclusion and references

ScholarAI combines searchable evidence with rule-based checks and local generative synthesis.
The 2.0 assistant and tracker were exercised through the browser, and the independent
comparison establishes both benefits and regressions. Broader generation results and
staging acceptance must be evaluated from completed runs.

- OSTİM Technical University, *Generative AI — Final Project*, 12-page specification, pp. 1–12.
- [Qwen2.5-1.5B-Instruct model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
  and [Apple MLX-LM](https://github.com/ml-explore/mlx-lm).
- [BGE small English v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5),
  [E5 small v2](https://huggingface.co/intfloat/e5-small-v2),
  and [MS MARCO MiniLM reranker](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2).
- [pgvector](https://github.com/pgvector/pgvector); [GKS graduate guidelines, 2026](https://www.esteri.it/wp-content/uploads/2026/02/2026-GKS-G-Application-Guidelines-English.pdf);
  [Stipendium Hungaricum official call and application guide](https://stipendiumhungaricum.hu/apply/).
- [ROR](https://ror.org), [OpenAlex](https://openalex.org), [Frankfurter](https://frankfurter.dev).
- Project evidence: corpus manifest, evaluation JSON/CSV, validated loss log, and the
  [takeover evidence ledger](takeover-evidence.md).
