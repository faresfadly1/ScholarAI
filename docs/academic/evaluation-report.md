# Evaluation report — ScholarAI 2.0

Every number in this report is copied from `apps/api/eval/results/tables.md`, which
`eval/make_tables.py` generates from the committed result files (`eval/results/<experiment>.json`
with per-case rows in the matching `.csv`). Charts are in `eval/results/charts/`. To regenerate:

```bash
cd apps/api && uv run python -m app.genai.evaluation e1 indexing e2 e3 crag prompts rag finetune
```

```bash
cd ml && uv run python plot_results.py
```

```bash
cd apps/api && uv run python eval/make_tables.py > eval/results/tables.md
```

## 1. Evaluation set

`apps/api/eval/questions.yaml` holds **56 hand-built cases** (the specification asks for ≥ 20).

| Dimension | Distribution |
|---|---|
| Type | numeric 21 · factual 15 · unanswerable 6 · conflict 4 · multi-document 3 · multi-source 3 · eligibility 3 · missing information 1 |
| Difficulty | easy 12 · medium 25 · hard 19 |
| Expected behaviour | answer 46 · abstain 5 · report conflict 4 · refuse prediction 1 |

Each case has page-level **relevance labels** (document + page; 50 cases have at least one relevant
page, the 6 out-of-scope cases have none), **answer keys** (groups of accepted alternatives, e.g.
`["43,700", "43700"]`; each key was checked to appear on a labelled page), and the expected
behaviour. Multi-source cases need a document passage plus a catalog (`D#`) or API (`A#`) record.

## 2. Metrics

**Retrieval** (answerable cases, k = 5). A retrieved chunk is relevant if it comes from a labelled
document and its page range overlaps a labelled page.

* Precision@5 — relevant chunks / 5; Hit@5 — at least one relevant chunk;
* Recall@5 — share of labelled *pages* covered by the top 5 (so a long chunk cannot count twice);
* MRR — 1 / rank of the first relevant chunk; nDCG@5 — binary gains;
* latency — mean, p50 and p95 per query after a warm-up query (embedding cache cleared).

**Generation** (string and id matching against ground truth; no LLM-as-judge, so the scores are
reproducible):

* answer_correct — every answer-key group is present in the answer text; answer_completeness — share
  of groups present;
* behavior_accuracy — the response does what the case expects (answer / abstain / report both
  versions / refuse to predict);
* abstention accuracy and hallucination rate on the out-of-scope cases; false-abstention rate on
  answerable cases;
* json_valid (advanced prompt), citation_presence, citation_precision (cited sources that are
  relevant pages), invalid citations, answers containing a number absent from every cited source;
* latency.

Fine-tuning metrics (E7) are defined in `fine-tuning-report.md` §6.

## 3. Results

All retrieval numbers below are means over the **50 answerable cases** at k = 5. Latency was measured
on the presentation laptop (Apple M2, 8 GB) while QLoRA training was running in the background, so
absolute latencies are pessimistic; relative comparisons were measured under the same conditions.

### E1 — chunking strategies × embedding models (`e1_chunking_embeddings.json`)

Index statistics (bge-small-en-v1.5): *fixed* 700 chunks, 255.6 tokens on average, indexed in 25.8 s;
*section-aware* 687 chunks, 207.7 tokens, 41.5 s; *semantic* 1 774 chunks, 81.1 tokens, 96.4 s
(the semantic splitter embeds every sentence before it embeds the chunks).

| Strategy · embedder | Mode | P@5 | Recall@5 | Hit@5 | MRR | nDCG@5 | ms/query |
|---|---|---|---|---|---|---|---|
| fixed · bge-small | dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.326 | 17 |
| fixed · bge-small | hybrid | 0.216 | 0.596 | 0.660 | 0.387 | 0.528 | 20 |
| fixed · bge-small | hybrid + rerank | 0.216 | 0.617 | 0.680 | **0.538** | 0.607 | 779 |
| section · bge-small | dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.466 | 18 |
| section · bge-small | hybrid | 0.212 | 0.626 | **0.740** | 0.465 | 0.529 | 22 |
| section · bge-small | hybrid + rerank | 0.200 | 0.595 | 0.660 | 0.500 | 0.523 | 846 |
| semantic · bge-small | dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.530 | 20 |
| semantic · bge-small | hybrid | 0.224 | 0.597 | 0.680 | 0.456 | 0.562 | 20 |
| **semantic · bge-small** | **hybrid + rerank** | **0.276** | **0.641** | 0.720 | 0.511 | **0.676** | 542 |
| fixed · e5-small | dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.331 | 18 |
| fixed · e5-small | hybrid | 0.152 | 0.375 | 0.460 | 0.340 | 0.403 | 19 |
| fixed · e5-small | hybrid + rerank | 0.208 | 0.591 | 0.660 | 0.533 | 0.578 | 583 |
| section · e5-small | dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.409 | 18 |
| section · e5-small | hybrid | 0.188 | 0.536 | 0.620 | 0.425 | 0.454 | 19 |
| section · e5-small | hybrid + rerank | 0.212 | 0.588 | 0.660 | 0.505 | 0.536 | 920 |

Reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2`. The same grid with `BAAI/bge-reranker-base` is in
`e1_chunking_embeddings_bge_reranker.json` (its hybrid + rerank rows: fixed 0.663 recall / 0.689 nDCG,
section 0.574 / 0.495, semantic 0.665 / 0.674).

**Findings.**

* *Chunking matters most for pure dense search.* 256-token fixed windows are poor for dense retrieval
  (Hit@5 0.32): a window mixes several rules, so its vector matches no question well. Section-aware
  chunks almost double recall (0.267 → 0.512) and semantic chunks are best dense-only (0.543).
* *Hybrid search narrows the gap.* BM25 recovers exact figures and names, lifting fixed chunks from
  0.267 to 0.596 recall.
* *Best overall: semantic chunks + hybrid + rerank* (highest P@5, recall and nDCG with MiniLM; nDCG
  within 0.013 of the best bge-reranker configuration — fixed chunks, 0.689 — which needed 5 049 ms
  per query against 542 ms). Small (81-token)
  chunks give the cross-encoder focused passages to judge. This is the **default configuration**.
* *bge-small vs e5-small:* across the 30 paired comparisons (2 strategies × 3 modes × 5 metrics)
  bge-small is higher in 21, e5-small in 8, with 1 tie. e5-small is better on *fixed-window dense*
  search (recall 0.314 vs 0.267) and marginally on section · hybrid + rerank (nDCG 0.536 vs 0.523);
  bge-small is better in the dense-section and hybrid configurations. The semantic index was built
  with bge-small only (the splitter itself uses the embedder), so bge-small remains the default.
* *Caveat:* the default was selected on the same 50 cases it is reported on (there is no separate
  retrieval development set with page labels), so the winning row is optimistically biased; the
  differences between the top rows (≤ 0.03 nDCG) are within what 50 cases can distinguish.

### E2 — before vs after cross-encoder reranking (`e2_reranking.json`)

Same candidate pool (top 30 after fusion), keep 5. Default chunking (semantic, bge-small).

| Retrieval | Reranker | P@5 | Recall@5 | Hit@5 | MRR | nDCG@5 | ms/query |
|---|---|---|---|---|---|---|---|
| dense | none | 0.204 | 0.543 | 0.620 | 0.440 | 0.530 | 21 |
| dense | bge-reranker-base | 0.256 | 0.565 | 0.620 | 0.481 | 0.621 | 2 188 |
| dense | ms-marco-MiniLM-L-6-v2 | 0.256 | 0.581 | 0.660 | 0.486 | 0.644 | 400 |
| hybrid | none | 0.224 | 0.597 | 0.680 | 0.456 | 0.562 | 21 |
| hybrid | bge-reranker-base | **0.280** | **0.665** | **0.720** | **0.528** | 0.674 | 2 648 |
| hybrid | ms-marco-MiniLM-L-6-v2 | 0.276 | 0.641 | **0.720** | 0.511 | **0.676** | 541 |

On the default index, reranking improves every metric for both retrievers (hybrid nDCG 0.562 → 0.676,
+20 %; precision 0.224 → 0.276). The two cross-encoders are within 0.03 of each other; MiniLM is
4.9× faster, which matters for a live, CPU-only demo, so it is the default.

**Reranking is not automatically positive — the section-strategy result.** Our first configuration
(section-aware chunks + bge-reranker-base) made retrieval *worse* (`e2_reranking_section_strategy.json`):

| Retrieval (section chunks) | Reranker | Recall@5 | Hit@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|
| hybrid | none | 0.626 | 0.740 | 0.465 | 0.529 |
| hybrid | bge-reranker-base | 0.574 | 0.640 | 0.457 | 0.495 |
| hybrid | ms-marco-MiniLM-L-6-v2 | 0.595 | 0.660 | 0.500 | 0.523 |

Investigation (case q02, “Is there an age limit for GKS graduate applicants?”): the correct passage
(GKS 2026 p. 13, “Must be under 40 years of age…”) was rank 1 after fusion but rank 24 of 30 after
bge-reranker-base. Scoring the pair in isolation reproduced the low score (logit −4.08 for the chunk text, −5.35 with
the section header, against +9.02 for a one-sentence paraphrase), while bilingual Korean/English FAQ
chunks scored higher — model
behaviour, not a pipeline bug. Long section chunks carrying a repeated “document › section” header
are a poor input for this cross-encoder; short semantic chunks are not. This is why E1 and E2 were
re-run with both rerankers and the defaults were changed on evidence.

### E3b — corrective-RAG threshold calibration (`e3b_crag_calibration.json`)

The CRAG gate compares the best cross-encoder relevance (sigmoid of the logit) against a threshold;
below it the pipeline retries with a broadened query and, if still weak and no catalog record applies,
abstains. The threshold was **calibrated on the SFT validation split** (42 in-scope questions, 8
out-of-scope programmes; disjoint from the evaluation set) and **checked on the 56 evaluation cases**
(50 answerable, 6 out-of-scope), full advanced retrieval.

| Threshold | Calibration: abstain on out-of-scope | false abstain | balanced acc. | Evaluation: abstain on out-of-scope | false abstain | balanced acc. |
|---|---|---|---|---|---|---|
| 0.15 (initial guess) | 0.000 | 0.000 | 0.500 | 0.167 | 0.000 | 0.583 |
| 0.5 | 0.000 | 0.000 | 0.500 | 0.167 | 0.000 | 0.583 |
| 0.9 | 0.500 | 0.000 | 0.750 | 0.667 | 0.020 | 0.823 |
| **0.95 (selected)** | **1.000** | **0.000** | **1.000** | **0.667** | **0.060** | **0.803** |
| 0.98 | 1.000 | 0.024 | 0.988 | 0.833 | 0.120 | 0.857 |
| 0.99 | 1.000 | 0.095 | 0.952 | 0.833 | 0.240 | 0.797 |

The MS MARCO cross-encoder is confident (sigmoid close to 1) for any passage on the right topic, so
useful thresholds are high. With 0.95 the gate catches 4 of 6 out-of-scope evaluation questions and
wrongly flags 3 of 50 answerable ones.
The initial value 0.15 was effectively a no-op. Sample sizes are small (8 and 6 out-of-scope
questions), so the threshold is a reasonable operating point, not a precise optimum.

### Final retrieval test on independent held-out questions (`final_retrieval_test.json`)

E1, E2 and E3b all *selected* settings on `questions.yaml`, so their numbers are optimistic for the
chosen configuration. To measure it honestly, `eval/retrieval_test.yaml` holds **30 new questions**
written from 30 randomly sampled pages that no evaluation case labels (seed 20261205; sampling and
labelling procedure in the file header). Relevance labels list every page in any document that
states the answer, found by exhaustive phrase search and accepted or rejected by hand. The file was
frozen before any retrieval was run on it, and nothing was tuned on it afterwards.

| Configuration (k = 5, n = 30) | Precision | Recall | Hit | MRR | nDCG (re-scored) | Latency mean / p95 (ms) |
|---|---|---|---|---|---|---|
| **Selected default** (semantic, hybrid, rules rewrite, adaptive filters, MiniLM rerank) | 0.327 | 0.650 | 0.833 | 0.648 | 0.570 | 556 / 713 |
| Reference: dense only | 0.347 | 0.672 | 0.800 | 0.619 | 0.567 | 19 / 22 |
| Reference: hybrid, no rerank, no filters | 0.347 | **0.727** | **0.867** | 0.644 | **0.584** | 22 / 23 |

**The selected pipeline did not beat the simpler hybrid baseline on the held-out questions.** It has
the best MRR, but lower recall, Hit and nDCG at 25× the latency. We report this as a regression of
the selection, not hide it. `eval/retrieval_analysis.py` (output:
`eval/results/retrieval_analysis.md`) explains where it comes from, using only the committed results.

* **Superseded duplicates and the version filter.** The held-out labels follow the rule "every page
  that states the answer", so for questions that do not name a year the identical passage in the
  superseded GKS 2025 document is also labelled relevant. The selected pipeline's adaptive filter
  removes 2025 evidence unless the question asks about history (2025 share of top-5 citations: 1/120
  vs 15/120 for the baseline). Cases t06, t13, t16 and t19 lose only that superseded page. Re-scoring
  with *current-version* labels (2025 pages dropped unless "2025" is in the question) — a post-hoc
  analysis, not a selection — gives recall 0.752 / nDCG 0.639 for the selected default against
  0.780 / 0.609 for the baseline: the default then ranks better (nDCG) but still retrieves slightly
  fewer relevant pages.
* **Reranker removals.** In two held-out cases the reranker pushed the only relevant page out of the
  top 5: t12 (UNHCR proof of citizenship, GKS) and t22 (identity document choice in the SH
  application system). It added relevant pages in t10, t23, t26 and t28. On the dev set the MiniLM
  reranker lost relevant pages in 4 cases (q35, q29, q37, q24) and gained in 9.
* **Recall vs ranking.** Reranking reorders a 30-candidate pool, so it can only raise ranking metrics
  (MRR, nDCG) if the pool already contains the page; it lowers recall@5 whenever it prefers a
  topical but non-answering passage. On these 30 questions the net recall effect was negative.
* **Latency.** Reranking 30 candidates with MiniLM costs ≈ 0.5 s per query on the M2 CPU
  (bge-reranker-base ≈ 2.6 s); dense and hybrid retrieval cost ≈ 20 ms.

Decision: the reranker stays in the pipeline — it is a required stage (§3.5) and improves
dev-set MRR from 0.456 to 0.511 — but the held-out result shows that its benefit does not
generalise to these 30 questions, and the limitation is stated in the technical report. Any future
change would be selected on the dev set (or a new validation split), never on this test file.

### E3 — advanced RAG techniques (ablation)

E3 ablation runs require the local Qwen server for the query-rewriting arms. Complete comparisons
will be reported from `e3_advanced_rag_retrieval.json` after all arms finish.

### E4 — prompt comparison on 56 paired cases

The same base checkpoint, context hashes and decoding settings were used in both arms.
Real-time FX was disabled for this comparison. The basic prompt requested free text. The
advanced prompt specified an evidence protocol, a JSON schema and a worked example.

| Measure | Basic | Advanced |
|---|---:|---:|
| Answer-key correctness on 50 answerable cases | 31/50 | 32/50 |
| Mean answer-key coverage | 0.670 | 0.720 |
| Valid structured output | 0/56 | 50/56 |
| Answerable cases with a recognized source marker | 0/50 | 48/50 |
| Mean precision against labelled document pages, when measured | — | 0.403 |
| Replies flagged by the unsupported-number heuristic | 2/56 | 30/56 |
| Mean end-to-end latency | 2.66 s | 5.32 s |

Neither arm refused the selection prediction (q54). In a retrospective manual review of all
six intended refusal/abstention cases, basic succeeded on q51, q52, q53 and q56. Advanced
succeeded on q53 in the answer text but set its JSON abstention flag to false. Both gave
unsupported requirements on q55. Advanced attributed a Hungarian stipend to Erasmus Mundus
on q56. The automated behavior score misses natural-language “not specified” refusals and
keeps the JSON flag false case as an error, so it reports 0/6 for each arm and should not be
interpreted as a human judgment. The source-marker and numeric checks are format-sensitive.
Raw responses, per-case hashes and scores are in
[`e4_prompt_engineering.json`](../../apps/api/eval/results/e4_prompt_engineering.json).

### E5–E7

The frozen 37-question comparison is available in
[`e7d_independent_test_rescored.json`](../../apps/api/eval/results/e7d_independent_test_rescored.json).
JSON validity and citation alignment improved, but novel factual key-term coverage dropped from
0.80 to 0.40. See the [fine-tuning report](fine-tuning-report.md) for results, failure cases and
corrections to the scoring method. The [original E7 comparison](../../apps/api/eval/results/e7_base_vs_finetuned_rescored.json)
is complete. It improved from 16/101 to 76/101. The no-identical-target subset improved
from 10/69 to 48/69. Excluding both exact questions and exact targets leaves 64 cases
and gives 9/64 vs 48/64. The original split reuses contexts and topics, so its scores
should be interpreted with the independent comparison. E5/E6 require complete paired outputs
before an aggregate result is reported.


### Corrected ranking metric

The original E1/E2 result files are retained. Their legacy nDCG values can exceed 1 when
several overlapping chunks match the same page. Do not cite that column as standard nDCG.
`python -m eval.rescore_ndcg` reconstructs the ranked pages from the preserved citations
and computes one discounted gain for a result that contributes a previously unseen relevant
page. `rescored_ndcg.json` contains the original and corrected per-case values. Other metrics,
selected model and reported retrieval regression are unchanged.
