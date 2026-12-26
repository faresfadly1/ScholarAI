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

| Strategy · embedder | Mode | P@5 | Recall@5 | Hit@5 | MRR | nDCG@5 (corrected) | ms/query |
|---|---|---|---|---|---|---|---|
| fixed · bge-small | dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.233 | 17 |
| fixed · bge-small | hybrid | 0.216 | 0.596 | 0.660 | 0.387 | 0.421 | 20 |
| fixed · bge-small | hybrid + rerank | 0.216 | 0.617 | 0.680 | **0.538** | 0.516 | 779 |
| section · bge-small | dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.401 | 18 |
| section · bge-small | hybrid | 0.212 | 0.626 | **0.740** | 0.465 | 0.475 | 22 |
| section · bge-small | hybrid + rerank | 0.200 | 0.595 | 0.660 | 0.500 | 0.498 | 846 |
| semantic · bge-small | dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.435 | 20 |
| semantic · bge-small | hybrid | 0.224 | 0.597 | 0.680 | 0.456 | 0.465 | 20 |
| **semantic · bge-small** | **hybrid + rerank** | **0.276** | **0.641** | 0.720 | 0.511 | 0.516 | 542 |
| fixed · e5-small | dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.239 | 18 |
| fixed · e5-small | hybrid | 0.152 | 0.375 | 0.460 | 0.340 | 0.309 | 19 |
| fixed · e5-small | hybrid + rerank | 0.208 | 0.591 | 0.660 | 0.533 | 0.497 | 583 |
| section · e5-small | dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.396 | 18 |
| section · e5-small | hybrid | 0.188 | 0.536 | 0.620 | 0.425 | 0.426 | 19 |
| section · e5-small | hybrid + rerank | 0.212 | 0.588 | 0.660 | 0.505 | 0.502 | 920 |

Reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2`. The same grid with `BAAI/bge-reranker-base` is in
`e1_chunking_embeddings_bge_reranker.json` (its hybrid + rerank rows: fixed 0.663 recall / 0.514 corrected nDCG,
section 0.574 / 0.470, semantic 0.665 / 0.538).

**nDCG correction.** The first scorer credited every retrieved chunk from a relevant page, so five
chunks of one page could score a perfect nDCG. The corrected scorer (`eval/rescore_ndcg.py`,
`rescored_ndcg.json`) gives gain only when a chunk adds a *new* relevant page and uses an ideal of
min(k, distinct relevant pages). All nDCG values in this report are the corrected ones; P, recall,
hit and MRR were unaffected.

**Findings.**

* *Chunking matters most for pure dense search.* 256-token fixed windows are poor for dense retrieval
  (Hit@5 0.32): a window mixes several rules, so its vector matches no question well. Section-aware
  chunks almost double recall (0.267 → 0.512) and semantic chunks are best dense-only (0.543).
* *Hybrid search narrows the gap.* BM25 recovers exact figures and names, lifting fixed chunks from
  0.267 to 0.596 recall.
* *Best overall: semantic chunks + hybrid + rerank* (highest P@5 and recall with MiniLM; corrected
  nDCG 0.516, tied with fixed chunks + rerank at 0.516 and below bge-reranker-base on the same
  semantic index, 0.538, which costs 2.6 s per query against 0.54 s). Small (81-token) chunks give
  the cross-encoder focused passages to judge. This is the **default configuration**; the full
  pipeline adds the rules rewrite and adaptive filters (E3).
* *bge-small vs e5-small:* across the 30 paired comparisons (2 strategies × 3 modes × 5 metrics)
  bge-small is higher in 21, e5-small in 8, with 1 tie. e5-small is better on *fixed-window dense*
  search (recall 0.314 vs 0.267) and marginally on section · hybrid + rerank (corrected nDCG 0.502 vs 0.498);
  bge-small is better in the dense-section and hybrid configurations. The semantic index was built
  with bge-small only (the splitter itself uses the embedder), so bge-small remains the default.
* *Caveat:* the default was selected on the same 50 cases it is reported on (there is no separate
  retrieval development set with page labels), so the winning row is optimistically biased; the
  differences between the top rows (≤ 0.03 nDCG) are within what 50 cases can distinguish.

### E2 — before vs after cross-encoder reranking (`e2_reranking.json`)

Same candidate pool (top 30 after fusion), keep 5. Default chunking (semantic, bge-small).

| Retrieval | Reranker | P@5 | Recall@5 | Hit@5 | MRR | nDCG@5 (corrected) | ms/query |
|---|---|---|---|---|---|---|---|
| dense | none | 0.204 | 0.543 | 0.620 | 0.440 | 0.435 | 21 |
| dense | bge-reranker-base | 0.256 | 0.565 | 0.620 | 0.481 | 0.468 | 2 188 |
| dense | ms-marco-MiniLM-L-6-v2 | 0.256 | 0.581 | 0.660 | 0.486 | 0.485 | 400 |
| hybrid | none | 0.224 | 0.597 | 0.680 | 0.456 | 0.465 | 21 |
| hybrid | bge-reranker-base | **0.280** | **0.665** | **0.720** | **0.528** | 0.538 | 2 648 |
| hybrid | ms-marco-MiniLM-L-6-v2 | 0.276 | 0.641 | **0.720** | 0.511 | 0.516 | 541 |

On the default index, reranking improves every metric for both retrievers (hybrid corrected nDCG
0.465 → 0.516 with MiniLM, 0.538 with bge-reranker-base; precision 0.224 → 0.276). Under the
corrected nDCG, **bge-reranker-base is slightly better** on the semantic hybrid index (0.538 vs 0.516;
recall 0.665 vs 0.641), but it is 4.9× slower (2 648 vs 541 ms/query on CPU). The gap is small
against that latency cost for a live, CPU-only demo, so MiniLM remains the default; this is a
latency trade-off, not a quality win.

**Reranking is not automatically positive — the section-strategy result.** Our first configuration
(section-aware chunks + bge-reranker-base) made retrieval *worse* (`e2_reranking_section_strategy.json`):

| Retrieval (section chunks) | Reranker | Recall@5 | Hit@5 | MRR | nDCG@5 (corrected) |
|---|---|---|---|---|---|
| hybrid | none | 0.626 | 0.740 | 0.465 | 0.475 |
| hybrid | bge-reranker-base | 0.574 | 0.640 | 0.457 | 0.470 |
| hybrid | ms-marco-MiniLM-L-6-v2 | 0.595 | 0.660 | 0.500 | 0.498 |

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

### E3 — advanced RAG techniques (ablation) (`e3_advanced_rag_retrieval.json`)

Each arm adds or isolates one technique on the semantic bge-small index (k = 5, 50 answerable dev
cases, corrected nDCG). LLM rewrites use the local Qwen2.5-1.5B base model (temperature 0).

| Configuration | P@5 | Recall@5 | Hit@5 | MRR | nDCG@5 | Mean latency (ms) |
|---|---|---|---|---|---|---|
| Baseline: dense only | 0.204 | 0.543 | 0.62 | 0.440 | 0.435 | 16 |
| BM25 only | 0.228 | 0.613 | 0.68 | 0.461 | 0.472 | 2 |
| + hybrid (BM25 + dense, RRF) | 0.224 | 0.597 | 0.68 | 0.456 | 0.465 | 17 |
| + rules query rewrite (dense) | 0.220 | 0.559 | 0.66 | 0.461 | 0.458 | 14 |
| + LLM query rewrite (dense) | 0.188 | 0.516 | 0.62 | 0.430 | 0.412 | 688 |
| + LLM multi-query (hybrid) | 0.216 | 0.583 | 0.68 | 0.471 | 0.453 | 761 |
| + adaptive metadata filters (dense) | 0.220 | 0.553 | 0.62 | 0.461 | 0.457 | 20 |
| + MiniLM rerank (dense) | 0.256 | 0.581 | 0.66 | 0.486 | 0.485 | 325 |
| **Full advanced** (hybrid + rules rewrite + filters + rerank) | **0.324** | **0.718** | **0.82** | **0.627** | **0.621** | 525 |
| Full advanced with LLM rewrite instead of rules | 0.292 | 0.691 | 0.76 | 0.565 | 0.579 | 1 199 |

**Findings.** No single technique is decisive on its own; the combination is. Every isolated arm
stays within ±0.07 recall of the dense baseline, while the full pipeline gains +0.175 recall, +0.20
Hit and +0.19 nDCG. The techniques are complementary: the rules rewrite expands programme names and
acronyms that BM25 then matches, the filters remove superseded or wrong-programme candidates, and
the reranker reorders the cleaner pool. **The LLM rewrite hurts** (recall 0.543 → 0.516 alone;
0.718 → 0.691 inside the full pipeline) at +0.7 s per query: the 1.5B model paraphrases away exact
names and figures (one rewrite fell back to the original query). The deterministic rules rewrite is
therefore the default. These are dev-set numbers and are optimistic for the selected arm; the
independent 30-question test above is the unbiased check, where the full pipeline did not beat
plain hybrid retrieval.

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

**Side effect of the worked example (found in the final audit, 26 December 2026).** The advanced
prompt contains one invented scholarship (stipend EUR 900, deadline 1 March 2026, born after
1 March 1991). None of these values occurs in the corpus, but the models sometimes copy them into
an answer. A search of the stored raw outputs finds them in 6 of 56 advanced-prompt answers here
(0 of 56 with the basic prompt); in E8b in 9 of 56 base and 1 of 56 fine-tuned answers; and in E8c,
on the held-out questions, in 2 of 30 for each model. The answer-key score does not notice this: eleven
of these answers (q02, q14 and q33 in E4; q02, q14, q33, q50 and q54 in E8b; t28, t29 and t19 in
E8c) count as correct although they also contain a false statement. The number check in the
application marks such values as unsupported. Removing or changing the example is the first
improvement we would test; the prompt was left as evaluated.

### E5/E6 — basic RAG vs advanced RAG, end to end (`e5_e6_basic_vs_advanced_rag_end_to_end.json`)

56 paired development cases (50 answerable, 6 refusal/abstention). Basic RAG = dense top-5 + basic
prompt; advanced RAG = the full E3 pipeline + advanced JSON prompt + CRAG gate + answer verifier,
with either the base model or the QLoRA adapter (checkpoint 500). Same base weights, greedy decoding.

| Metric | Basic RAG | Advanced RAG, base | Advanced RAG, fine-tuned |
|---|---:|---:|---:|
| Answer-key correctness (50 answerable) | 0.40 | **0.60** | 0.42 |
| Answer-key completeness | 0.47 | **0.70** | 0.50 |
| Expected behaviour (all 56) | 0.357 | **0.554** | 0.464 |
| Answers with a citation | 0.04 | 0.98 | **1.00** |
| Citation precision vs labelled pages | 0.50 | 0.402 | **0.551** |
| Abstention on unanswerable | 0.167 | 0.50 | **1.00** |
| Hallucination on unanswerable | 0.80 | 0.40 | **0.00** |
| False abstention on answerable | 0.08 | 0.08 | **0.02** |
| Unsupported-number rate | **0.161** | 0.536 | 0.286 |
| Valid JSON | 0 | 0.857 | **0.964** |
| Mean latency (ms) | **1 670** | 5 927 | 5 089 |

**Significance (exact McNemar on paired correctness, `eval/e5_e6_paired.py`).** Advanced RAG with
the base model beats basic RAG. On the 50 answerable cases (the ones behind the 0.40 and 0.60
above) 13 are right only with advanced RAG and 3 only with basic, p = 0.021. The fine-tuned arm
against the base arm is **not significant**: 14 vs 5, p = 0.064; fine-tuned vs basic, 13 vs 12,
p = 1.0. The script also counts the six unanswerable cases, where a correct refusal scores as right
(all 56 cases): 16 vs 4, p = 0.012 (behaviour 16 vs 5, p = 0.027); 14 vs 8, p = 0.29; 18 vs 12,
p = 0.36. Earlier versions of this report quoted these 56-case p-values beside the 50-case scores.
The basic arm's low unsupported-number rate reflects that it rarely states figures at all, not
better grounding.

**Reading.** The advanced pipeline is the main source of quality. The fine-tuned model is the
safest arm — it abstains on every unanswerable question, never hallucinates there, cites in every
answer with the best citation precision, and emits valid JSON — but it answers fewer factual
questions correctly than the base model (0.42 vs 0.60, not significant at n = 50).

### Diagnosis of the fine-tuned factual regression (`eval/regression_diagnosis.py`)

* **Memorised template / over-fitting.** 240 of 468 training targets use one pattern
  ("<label>. The official guideline states (S#, p. N): "…""). The fine-tuned model used it in 37 of
  46 answerable cases (the base model in 0); only 16/37 templated answers were correct. 11 of its
  14 losses against the base arm are templated answers that quote a *neighbouring* record — e.g. q03
  asks for the master's stipend and receives the PhD figure (HUF 140,000); q24 quotes the wrong
  GKS deadline.
* **Context mismatch.** Training prompts contained document sources (S#) in all 468 examples,
  catalog records (D#) only in 104 eligibility examples and external-API records (A#) in none,
  while live contexts average 5.0 S, 1.3 D and 1.2 A records. The model attributed quotes to
  A# records as if they were pages ("A1, p. 11").
* **A pipeline provenance bug** amplified this: converted FX amounts (A#) did not say which
  programme, cycle or level they belonged to, so the SH master's and PhD stipends looked alike.
  Each converted amount now carries "programme (cycle) — item: amount per period"
  (`app/genai/pipeline.py`). The E5/E6 numbers above were measured **before** this fix.
* **Decoding** is not the cause: both arms use greedy decoding with the same token budget, and the
  fine-tuned outputs are shorter (572 vs 992 characters) and better formed.

Remedies that would need new training (more A#/D# contexts, paraphrased targets instead of one
template, early stopping on an uncontaminated validation set) are listed as future work; training
was not restarted.

### E7 — base vs fine-tuned on the SFT test split and the independent test

The frozen 37-question comparison is in
[`e7d_independent_test_rescored.json`](../../apps/api/eval/results/e7d_independent_test_rescored.json):
task success 4/37 → 17/37, citation F1 0.221 → 0.721, valid JSON 31/37 → 36/37, but novel factual
key-term coverage dropped from 0.80 to 0.40. The [original E7 comparison](../../apps/api/eval/results/e7_base_vs_finetuned_rescored.json)
improved from 16/101 to 76/101; the no-identical-target subset from 10/69 to 48/69; excluding both
identical questions and targets (64 cases) 9/64 → 48/64. The SFT split reuses contexts and topics
(leakage audit: 52/101 test rows are near-duplicates of a training row, 12 more share a fact and 5
share a template; 32 share none of these, and 32 rows repeat a training target word for word), so its gains mostly measure format
and behaviour learning; the independent comparison is the honest estimate. See the
[fine-tuning report](fine-tuning-report.md) for failure cases and scoring corrections.

*Note on the raw rows.* The per-case field `fact_seen_in_training` is `true` for all 37 E7d cases.
It is a default of the shared scorer (it only looks up the SFT test-only fact list), not a
measurement. A direct recount for the final audit (26 December 2026) found that all 20 fact cases of
E7d use facts that never occur in the training file, no question is shared, and four refusal targets
repeat a training refusal sentence. The frozen result file was not changed.

### E7b — context mismatch: semantic-chunk contexts (`e7b_context_mismatch_semantic_rescored.json`)

The adapter was trained on prompts built from *section-aware* chunks, while the live pipeline uses
*semantic* chunks. E7b regenerates the SFT test families with semantic-chunk contexts
(`ml/data_semantic_study`, 92 cases, same generator and seed) and compares base vs checkpoint 500.

| Metric (n = 92) | Base | Fine-tuned |
|---|---:|---:|
| Task success | 0.185 | **0.707** |
| Valid JSON | 0.772 | **0.957** |
| Citation F1 | 0.327 | **0.824** |
| Abstention correct | 0.804 | **0.957** |
| Exact fact (fact/conflict cases) | 0.393 | **0.679** |
| Refused prediction (chances) | 0.00 | **1.00** |
| Unsupported-number rate | 0.435 | **0.087** |
| Mean latency (ms) | 4 692 | 3 515 |

Paired: 50 cases only the fine-tuned model succeeds, 2 only base (exact McNemar p < 10⁻¹²). On the
23 cases whose fact never appears in training: 11 → 15 successes. Task success fell only from 0.75
(section contexts, E7) to 0.71 (semantic contexts), so **chunking mismatch alone does not explain
the end-to-end regression**; the live contexts differ more in their *mix* of record types (D#, A#)
and in the number of similar neighbouring records (see the diagnosis above). The study split shares
templates with training (37/92 exact-overlap rows), so it is not independent evidence.

### E7c — over-fitting probe on training examples (`e7c_overfitting_train_probe_rescored.json`)

60 training examples scored with the same checks: fine-tuned task success **0.883** (JSON 1.00,
citation F1 0.978, exact fact 0.882). Together with E7 and E7d this gives a clear generalisation
gradient — **0.88 on training examples → 0.75 on the overlapping SFT test split → 0.46 on the
independent test** — consistent with memorisation of templates and facts on top of genuinely learned
format and behaviour (JSON, abstention and refusal stay high on the independent test while
key-term coverage of novel facts drops).

### Checkpoint selection and routing rules — uncontaminated validation only (`routing_study.md`)

**Validation data audit.** The SFT validation split cannot be used for selection:
`eval/leakage_analysis.py` (set "valid") finds 46/50 rows near-duplicates of training questions
and the remaining 4 sharing a training fact (0 clean). The only uncontaminated validation data is
the isolated 20-case pack (`ml/data_isolated_validation`): two Erasmus Mundus programmes
(Euroculture, RELIC) absent from every training, validation and test input — 12 single-programme
fact questions, 4 two-programme comparisons and 4 questions that must be abstained on. The decision
rules (`eval/routing_study.py`) were committed (`d7c1379`) before any pack output existed.

| Candidate | Success | Fact (12) | Compare (4) | Abstain (4) | Valid JSON | Mean latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Base | 10/20 | 7/12 | **3/4** | 0/4 | 20/20 | 1 800 |
| Checkpoint 300 | 6/20 | 5/12 | 0/4 | 1/4 | 16/20 | 2 614 |
| Checkpoint 400 | 3/20 | 2/12 | 0/4 | 1/4 | 20/20 | 2 029 |
| **Checkpoint 500** | **10/20** | 7/12 | 0/4 | **3/4** | 20/20 | 2 074 |
| Checkpoint 600 | 6/20 | 5/12 | 0/4 | 1/4 | 16/20 | 3 681 |

* **Rule 1 (checkpoint):** checkpoint 500 has the highest success among the fine-tuned candidates —
  it confirms the earlier loss-based choice on independent evidence. The ranking is not monotonic in
  training steps (400 is worst), so with n = 20 differences of a few cases are noisy.
* **Rule 2 (routing table, family → model):** a family is sent to the fine-tuned model only if it is
  strictly better on the mapped pack category. Result: `out_of_scope_risk` → **fine-tuned**
  (abstention 3/4 vs 0/4); `fact` → base (tie 7/12); `conflict` → base (comparison 3/4 vs 0/4);
  `eligibility` and `chances` → base (no uncontaminated evidence; the deterministic eligibility
  engine is authoritative either way).
* **A memorised scope shortcut.** Inspecting the pack outputs shows *why* the fine-tuned model
  abstains well: it learned the training refusal sentence "ScholarAI's documents cover the Global
  Korea Scholarship and Stipendium Hungaricum". Checkpoint 500 used it in 5/20 outputs and wrongly
  abstained on 4 of the 16 *answerable* pack questions (base: 0), including two comparisons whose
  evidence was in the context; on the other two comparisons it answered for one programme only.
  Its abstention is therefore partly a prior about the corpus scope, not evidence checking. For the
  deployed corpus (GKS and SH only) the shortcut is usually right, which is why routing only
  `out_of_scope_risk` questions — those naming no known programme — to it is defensible, but it
  would break as soon as new programmes are ingested without re-training. Checkpoints 300–600
  show the same phrase (3–8/20).
* **Rule 3:** routed differs from base, so a routed arm is evaluated.
* The task family is computed deterministically from the question (`app/genai/routing.py`): a
  prediction request → `chances`; eligibility wording → `eligibility`; no known programme named →
  `out_of_scope_risk`; history/change wording → `conflict`; otherwise `fact`.

The selected checkpoint, routing rules, pipeline, prompts and held-out file were then hashed and
committed (`e8_freeze_manifest.json`, commit `97f9088`) **before** E8b/E8c were run.

### E8 — base vs fine-tuned vs task-aware routing, end to end (`e8b_model_configs_dev.json`, `e8c_model_configs_heldout.json`)

Full advanced RAG, identical retrieval and prompt, greedy decoding, with the A# provenance fix and
the frozen configuration (`e8_freeze_manifest.json`). **E8b** reuses the 56 development cases (not
independent: the E5/E6 error analysis on them motivated the fix) and is the only place abstention
can be measured. **E8c** uses the 30 frozen held-out questions of the retrieval test (all
answerable, written from randomly sampled pages; never used for any selection).

| Metric | E8b base | E8b fine-tuned | E8b routed | **E8c base** | **E8c fine-tuned** | **E8c routed** |
|---|---:|---:|---:|---:|---:|---:|
| Answer correctness (answerable) | **0.60** | 0.48 | 0.56 | **0.567** (17/30) | 0.367 (11/30) | **0.567** (17/30) |
| Completeness | **0.70** | 0.57 | 0.67 | **0.60** | 0.40 | **0.60** |
| Expected behaviour (all cases) | **0.571** | 0.536 | 0.554 | — | — | — |
| Abstention on unanswerable (6) | 0.667 | **1.00** | 0.833 | — | — | — |
| Hallucination on unanswerable | 0.40 | **0.00** | 0.20 | — | — | — |
| False abstention (answerable) | 0.04 | **0.02** | 0.04 | **0.00** | 0.067 | **0.00** |
| Citation presence | 0.98 | **1.00** | 0.98 | **1.00** | 0.933 | **1.00** |
| Citation precision vs labelled pages | 0.414 | **0.571** | 0.435 | 0.479 | **0.536** | 0.479 |
| Answers with unsupported numbers | 0.50 | **0.304** | 0.482 | 0.30 | 0.30 | 0.30 |
| Valid JSON | 0.857 | **0.946** | 0.857 | **0.967** | 0.933 | **0.967** |
| Mean end-to-end latency (ms) | 5 815 | **4 885** | 5 906 | 4 747 | 4 672 | 4 647 |

**Paired tests on the held-out set (exact McNemar, correctness).** Base vs fine-tuned: 6 questions
only base answers correctly, 0 only fine-tuned, **p = 0.031** — the fine-tuned model's factual
deficit is statistically significant on independent questions. Routed vs base: 0 discordant —
every held-out question names a programme, so all 30 were routed to the base model and the
routed arm reproduced the base outputs.

**On the dev set** the A# provenance fix raised fine-tuned correctness from 0.42 (E5/E6) to 0.48,
but not to the base model's 0.60. The routed configuration sent 4 questions to the fine-tuned
model: it gained the correct abstention on q56 but lost q12 and q36, two answerable questions
about the SH *Dissertation* Scholarship, which the deterministic family detector does not
recognise as a named programme. Routing therefore traded 2 correct answers for 1 correct abstention.

**Decision (pre-registered rule 4).** Highest held-out correctness: base and routed tie at 17/30;
they also tie on grounding (unsupported-number rate 0.30). Routing is adopted only if strictly
better than both single models, so **routing is not adopted** and the **production default is the
base model** (`PipelineConfig.model_variant = "base"`, API and Assistant default). The fine-tuned
adapter remains a fully working, user-selectable option in the Assistant and the AI Lab comparison,
recommended where its measured strengths matter — structured output, citation precision and
abstention on out-of-scope questions — and the routing code and rules stay in the repository as an
evaluated, non-default configuration. Eligibility verdicts are deterministic in every arm. Optional
architecture experimentation stopped here.



### Corrected ranking metric

The original E1/E2 result files are retained. Their legacy nDCG values can exceed 1 when
several overlapping chunks match the same page. Do not cite that column as standard nDCG.
`python -m eval.rescore_ndcg` reconstructs the ranked pages from the preserved citations
and computes one discounted gain for a result that contributes a previously unseen relevant
page. `rescored_ndcg.json` contains the original and corrected per-case values. Other metrics,
selected model and reported retrieval regression are unchanged.
