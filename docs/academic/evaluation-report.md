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

TBD-RESULT (E1–E7 tables, findings, success and failure examples).
