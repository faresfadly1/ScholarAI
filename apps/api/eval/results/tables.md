## e1_chunking_embeddings

ran_at: 2026-12-05T19:55:52.793801+00:00 · n = 50

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean | indexing_seconds | chunks | avg_tokens |
|---|---|---|---|---|---|---|---|---|---|
| fixed|bge-small-en-v1.5|dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.326 | 17 | 26 | 700 | 256 |
| fixed|bge-small-en-v1.5|hybrid | 0.216 | 0.596 | 0.660 | 0.387 | 0.528 | 20 | — | 700 | 256 |
| fixed|bge-small-en-v1.5|hybrid_rerank | 0.216 | 0.617 | 0.680 | 0.538 | 0.607 | 779 | — | 700 | 256 |
| section|bge-small-en-v1.5|dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.466 | 18 | 42 | 687 | 208 |
| section|bge-small-en-v1.5|hybrid | 0.212 | 0.626 | 0.740 | 0.465 | 0.529 | 22 | — | 687 | 208 |
| section|bge-small-en-v1.5|hybrid_rerank | 0.200 | 0.595 | 0.660 | 0.500 | 0.523 | 846 | — | 687 | 208 |
| semantic|bge-small-en-v1.5|dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.530 | 20 | 96 | 1774 | 81 |
| semantic|bge-small-en-v1.5|hybrid | 0.224 | 0.597 | 0.680 | 0.456 | 0.562 | 20 | — | 1774 | 81 |
| semantic|bge-small-en-v1.5|hybrid_rerank | 0.276 | 0.641 | 0.720 | 0.511 | 0.676 | 542 | — | 1774 | 81 |
| fixed|e5-small-v2|dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.331 | 18 | — | 700 | 256 |
| fixed|e5-small-v2|hybrid | 0.152 | 0.375 | 0.460 | 0.340 | 0.403 | 19 | — | 700 | 256 |
| fixed|e5-small-v2|hybrid_rerank | 0.208 | 0.591 | 0.660 | 0.533 | 0.578 | 583 | — | 700 | 256 |
| section|e5-small-v2|dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.409 | 18 | — | 687 | 208 |
| section|e5-small-v2|hybrid | 0.188 | 0.536 | 0.620 | 0.425 | 0.454 | 19 | — | 687 | 208 |
| section|e5-small-v2|hybrid_rerank | 0.212 | 0.588 | 0.660 | 0.505 | 0.536 | 920 | — | 687 | 208 |

## e1_chunking_embeddings_bge_reranker

ran_at: 2026-12-05T19:36:28.264775+00:00 · n = 50

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean | chunks |
|---|---|---|---|---|---|---|---|
| fixed|bge-small-en-v1.5|dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.326 | 18 | 700 |
| fixed|bge-small-en-v1.5|hybrid_rerank | 0.280 | 0.663 | 0.740 | 0.495 | 0.689 | 5049 | 700 |
| section|bge-small-en-v1.5|dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.466 | 21 | 687 |
| section|bge-small-en-v1.5|hybrid_rerank | 0.196 | 0.574 | 0.640 | 0.457 | 0.495 | 4465 | 687 |
| semantic|bge-small-en-v1.5|dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.530 | 17 | 1774 |
| semantic|bge-small-en-v1.5|hybrid_rerank | 0.280 | 0.665 | 0.720 | 0.528 | 0.674 | 2140 | 1774 |
| fixed|e5-small-v2|dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.331 | 17 | 700 |
| fixed|e5-small-v2|hybrid_rerank | 0.284 | 0.687 | 0.780 | 0.518 | 0.694 | 4037 | 700 |
| section|e5-small-v2|dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.409 | 18 | 687 |
| section|e5-small-v2|hybrid_rerank | 0.192 | 0.590 | 0.640 | 0.461 | 0.502 | 4142 | 687 |

## e2_reranking

ran_at: 2026-12-05T20:01:38.278310+00:00 · n = 50

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean |
|---|---|---|---|---|---|---|
| dense|no_rerank | 0.204 | 0.543 | 0.620 | 0.440 | 0.530 | 21 |
| dense|bge-reranker-base | 0.256 | 0.565 | 0.620 | 0.481 | 0.621 | 2188 |
| dense|ms-marco-MiniLM-L-6-v2 | 0.256 | 0.581 | 0.660 | 0.486 | 0.644 | 400 |
| hybrid|no_rerank | 0.224 | 0.597 | 0.680 | 0.456 | 0.562 | 21 |
| hybrid|bge-reranker-base | 0.280 | 0.665 | 0.720 | 0.528 | 0.674 | 2648 |
| hybrid|ms-marco-MiniLM-L-6-v2 | 0.276 | 0.641 | 0.720 | 0.511 | 0.676 | 541 |

## e2_reranking_section_strategy

ran_at: 2026-12-05T19:51:54.916417+00:00 · n = 50

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean |
|---|---|---|---|---|---|---|
| dense|no_rerank | 0.180 | 0.512 | 0.600 | 0.402 | 0.466 | 23 |
| dense|bge-reranker-base | 0.176 | 0.499 | 0.580 | 0.444 | 0.453 | 1256 |
| dense|ms-marco-MiniLM-L-6-v2 | 0.184 | 0.539 | 0.620 | 0.460 | 0.479 | 278 |
| hybrid|no_rerank | 0.212 | 0.626 | 0.740 | 0.465 | 0.529 | 20 |
| hybrid|bge-reranker-base | 0.196 | 0.574 | 0.640 | 0.457 | 0.495 | 3838 |
| hybrid|ms-marco-MiniLM-L-6-v2 | 0.200 | 0.595 | 0.660 | 0.500 | 0.523 | 844 |

## e3_advanced_rag_retrieval

_not run_

## e3b_crag_calibration

ran_at: 2026-12-05T20:04:32.383189+00:00 · n = 106

| config | answerable | out_of_scope |
|---|---|---|
| calibration_n | 42 | 8 |
| evaluation_n | 50 | 6 |

### calibration_sweep

| config | abstain_on_out_of_scope | false_abstain_on_answerable | balanced_accuracy |
|---|---|---|---|
| 0.005 | 0.000 | 0.000 | 0.500 |
| 0.01 | 0.000 | 0.000 | 0.500 |
| 0.02 | 0.000 | 0.000 | 0.500 |
| 0.05 | 0.000 | 0.000 | 0.500 |
| 0.1 | 0.000 | 0.000 | 0.500 |
| 0.15 | 0.000 | 0.000 | 0.500 |
| 0.2 | 0.000 | 0.000 | 0.500 |
| 0.3 | 0.000 | 0.000 | 0.500 |
| 0.4 | 0.000 | 0.000 | 0.500 |
| 0.5 | 0.000 | 0.000 | 0.500 |
| 0.6 | 0.000 | 0.000 | 0.500 |
| 0.7 | 0.375 | 0.000 | 0.688 |
| 0.8 | 0.375 | 0.000 | 0.688 |
| 0.9 | 0.500 | 0.000 | 0.750 |
| 0.95 | 1.000 | 0.000 | 1.000 |
| 0.98 | 1.000 | 0.024 | 0.988 |
| 0.99 | 1.000 | 0.095 | 0.952 |
| 0.995 | 1.000 | 0.191 | 0.905 |

### evaluation_check

| config | abstain_on_out_of_scope | false_abstain_on_answerable | balanced_accuracy |
|---|---|---|---|
| 0.005 | 0.000 | 0.000 | 0.500 |
| 0.01 | 0.000 | 0.000 | 0.500 |
| 0.02 | 0.000 | 0.000 | 0.500 |
| 0.05 | 0.000 | 0.000 | 0.500 |
| 0.1 | 0.167 | 0.000 | 0.583 |
| 0.15 | 0.167 | 0.000 | 0.583 |
| 0.2 | 0.167 | 0.000 | 0.583 |
| 0.3 | 0.167 | 0.000 | 0.583 |
| 0.4 | 0.167 | 0.000 | 0.583 |
| 0.5 | 0.167 | 0.000 | 0.583 |
| 0.6 | 0.500 | 0.000 | 0.750 |
| 0.7 | 0.500 | 0.000 | 0.750 |
| 0.8 | 0.667 | 0.000 | 0.833 |
| 0.9 | 0.667 | 0.020 | 0.823 |
| 0.95 | 0.667 | 0.060 | 0.803 |
| 0.98 | 0.833 | 0.120 | 0.857 |
| 0.99 | 0.833 | 0.240 | 0.797 |
| 0.995 | 1.000 | 0.340 | 0.830 |

* selected_threshold: 0.950
* current_threshold: 0.150

## e4_prompt_engineering

_not run_

## e5_e6_basic_vs_advanced_rag_end_to_end

_not run_

## e7_base_vs_finetuned

_not run_

