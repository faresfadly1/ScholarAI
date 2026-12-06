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
  CTX --> P[Prompt advanced-v1] --> M[Qwen2.5-1.5B 4-bit<br/>base default · QLoRA selectable] --> VF[Answer verification]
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
  before the first update to 0.009 at 500 and 600. Because the SFT validation split proved
  contaminated (46/50 near-duplicates of training), checkpoints 300–600 were re-compared on an
  isolated 20-case pack of two unseen Erasmus Mundus programmes: 300 6/20, 400 3/20, **500
  10/20**, 600 6/20 (base 10/20). Checkpoint 500 was confirmed; training was not restarted.
* **Integration:** `mlx_lm.server` loads the base model once and applies the adapter per request;
  the Assistant's model selector and the AI Lab comparison use it. After E8 (§6) the **base model
  is the production default** and the fine-tuned adapter remains a working, selectable option.
* **Export:** the adapter was fused into the dequantized base and converted with llama.cpp
  (b12977) to GGUF F16 (3.09 GB) and Q4_K_M (0.99 GB). On 12 independent prompts the F16 file was
  byte-identical to MLX + adapter in 11/12 outputs (same citations 12/12, never equal to base);
  Q4_K_M on Metal kept the scored quality; Q4_K_M CPU-only lowered citation F1 (0.31 vs 0.56).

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
| E7b, 92 cases | Semantic-chunk contexts: task success 0.185 → 0.707 (p < 10⁻¹²) — the chunking mismatch does not explain the end-to-end loss. |
| E7c, 60 cases | Training probe 0.883: generalisation gradient 0.88 (train) → 0.75 (overlapping test) → 0.46 (independent). |
| E7d, 37 cases | Corrected task success 4/37 base vs 17/37 adapted. Citation F1 0.221 vs 0.721. Exact gold-quote hit rate 4/20 vs 3/20, and key-term coverage dropped 16/20 to 8/20. |
| E8b, 56 dev cases | After the A# provenance fix: correctness base 0.60, fine-tuned 0.48, routed 0.56; abstention on unanswerable 0.67 / 1.00 / 0.83. |
| **E8c, 30 held-out** | **Correctness base 17/30, fine-tuned 11/30 (McNemar p = 0.031), routed 17/30 (= base).** Citation precision 0.48 vs 0.54; JSON 0.97 vs 0.93. |

**Why the fine-tuned model lost factual accuracy end to end.** 240 of 468 training targets share one
quote template, which the adapter applied to 37/46 answerable questions, often quoting a
neighbouring record (the PhD instead of the master's stipend); training prompts never contained
API records (A#) and rarely catalog records (D#); and it learned the refusal sentence "ScholarAI's
documents cover GKS and SH", abstaining wrongly on 4/16 answerable questions about unseen
programmes. A provenance bug in converted amounts was fixed (0.42 → 0.48), but not the gap.

**Model choice.** Task-aware routing was derived from the uncontaminated pack only (out-of-scope
questions → fine-tuned; everything else → base), frozen and committed, and then evaluated once on
the held-out set. It tied the base model, so by the pre-registered rule it was not adopted, and
the base model is the default. Eligibility verdicts are deterministic in every configuration; a
post-generation check flags any narrative that contradicts them.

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

Locally, an 8 GB laptop runs the 4-bit 1.5 B model, two small encoders and the cross-encoder
(first answer 9–16 s, later 2–12 s, peak ≈ 2.1 GB resident). The public deployment keeps the
existing URL at zero cost without any server able to hold the model: the API (Render Free, 0.1 CPU,
512 MB) retrieves, reranks, builds every prompt and verifies every answer, and the *visitor's
browser* generates text with WebLLM on WebGPU. Both models were converted to MLC `q4f16_1` and
published with pinned revisions; the export was chosen on the isolated validation pack (base
11/20, fine-tuned 10/20, MLX reference 10/20 each). The server accepts only outputs for prompts it
built (SHA-256 keys) and re-checks them. The encoders run as pinned ONNX exports quantised to
per-channel int8, chosen on development questions only; on the frozen retrieval test they match
PyTorch in precision, hit rate and recall (nDCG@5 0.571 vs 0.570). Peak API memory on Render was
430 MB (458 MB with six parallel requests). Staging acceptance passed 41/41 checks with real
in-browser generation of both models. Limits: a ≈ 0.9 GB download per model, WebGPU with 16-bit
shaders required for generated text (other devices keep retrieval, evidence and rule-based
eligibility), 2–3 minutes to wake the sleeping API (138 s measured), and queueing on 0.1 CPU.

## 9. Limitations and future work

The original test split overlaps training targets (32 of 101), and 5 questions appear in
both splits. The initial validation split reuses 41 of 50 training questions exactly (46/50 are near-duplicates), so checkpoint selection used a separate 20-case pack of two unseen programmes instead. Some duplicated targets are fixed refusal templates. The separate 37-case
test was frozen and reserved for assessment. The model improved response structure and
citation alignment, while exact quotation and key-term coverage on novel factual cases
declined. Generated eligibility narratives can contradict the rule engine (seen with both
models in browser acceptance); the contradiction check flags them but is pattern-based. The
supported-number check also marked a cited page
number in a correctly sourced answer. These checks are proxies for faithfulness.

The fine-tuned model is significantly less accurate on held-out factual questions (11/30 vs
17/30) and partly abstains from a memorised corpus-scope prior; its strengths are structure,
citation precision and abstention. Routing was evaluated on very small validation categories
(4 cases each), and the family detector misses programme names such as "Dissertation
Scholarship". Answer checks are lexical proxies, not proof of faithfulness. The frozen independent retrieval test
showed a real recall and latency cost from reranking and version selection. Current
application dates are kept in a separately maintained opportunity watch so updates do
not change the evaluation corpus.

## 10. Conclusion and references

ScholarAI combines searchable evidence with rule-based checks and local generative synthesis.
Advanced RAG significantly improved end-to-end correctness over basic RAG (0.60 vs 0.40, p = 0.012).
QLoRA fine-tuning taught the target behaviour — valid JSON, precise citations, abstention and
refusal — but over-fitted templates and lost factual accuracy on independent questions, so the
evidence-based choice is the base model as default with the adapter available for comparison.
Every result, including the negative ones, was measured on frozen data with pre-registered rules.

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
