## e1_chunking_embeddings

ran_at: 2026-12-05T19:55:52.793801+00:00 · n = 50

The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean | indexing_seconds | chunks | avg_tokens |
|---|---|---|---|---|---|---|---|---|---|
| fixed\|bge-small-en-v1.5\|dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.233 | 17 | 26 | 700 | 256 |
| fixed\|bge-small-en-v1.5\|hybrid | 0.216 | 0.596 | 0.660 | 0.387 | 0.421 | 20 | — | 700 | 256 |
| fixed\|bge-small-en-v1.5\|hybrid_rerank | 0.216 | 0.617 | 0.680 | 0.538 | 0.516 | 779 | — | 700 | 256 |
| section\|bge-small-en-v1.5\|dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.401 | 18 | 42 | 687 | 208 |
| section\|bge-small-en-v1.5\|hybrid | 0.212 | 0.626 | 0.740 | 0.465 | 0.475 | 22 | — | 687 | 208 |
| section\|bge-small-en-v1.5\|hybrid_rerank | 0.200 | 0.595 | 0.660 | 0.500 | 0.498 | 846 | — | 687 | 208 |
| semantic\|bge-small-en-v1.5\|dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.435 | 20 | 96 | 1774 | 81 |
| semantic\|bge-small-en-v1.5\|hybrid | 0.224 | 0.597 | 0.680 | 0.456 | 0.465 | 20 | — | 1774 | 81 |
| semantic\|bge-small-en-v1.5\|hybrid_rerank | 0.276 | 0.641 | 0.720 | 0.511 | 0.516 | 542 | — | 1774 | 81 |
| fixed\|e5-small-v2\|dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.239 | 18 | — | 700 | 256 |
| fixed\|e5-small-v2\|hybrid | 0.152 | 0.375 | 0.460 | 0.340 | 0.309 | 19 | — | 700 | 256 |
| fixed\|e5-small-v2\|hybrid_rerank | 0.208 | 0.591 | 0.660 | 0.533 | 0.497 | 583 | — | 700 | 256 |
| section\|e5-small-v2\|dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.396 | 18 | — | 687 | 208 |
| section\|e5-small-v2\|hybrid | 0.188 | 0.536 | 0.620 | 0.425 | 0.426 | 19 | — | 687 | 208 |
| section\|e5-small-v2\|hybrid_rerank | 0.212 | 0.588 | 0.660 | 0.505 | 0.502 | 920 | — | 687 | 208 |

## e1_chunking_embeddings_bge_reranker

ran_at: 2026-12-05T19:36:28.264775+00:00 · n = 50

The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean | chunks |
|---|---|---|---|---|---|---|---|
| fixed\|bge-small-en-v1.5\|dense | 0.112 | 0.267 | 0.320 | 0.250 | 0.233 | 18 | 700 |
| fixed\|bge-small-en-v1.5\|hybrid_rerank | 0.280 | 0.663 | 0.740 | 0.495 | 0.514 | 5049 | 700 |
| section\|bge-small-en-v1.5\|dense | 0.180 | 0.512 | 0.600 | 0.402 | 0.401 | 21 | 687 |
| section\|bge-small-en-v1.5\|hybrid_rerank | 0.196 | 0.574 | 0.640 | 0.457 | 0.470 | 4465 | 687 |
| semantic\|bge-small-en-v1.5\|dense | 0.204 | 0.543 | 0.620 | 0.440 | 0.435 | 17 | 1774 |
| semantic\|bge-small-en-v1.5\|hybrid_rerank | 0.280 | 0.665 | 0.720 | 0.528 | 0.538 | 2140 | 1774 |
| fixed\|e5-small-v2\|dense | 0.136 | 0.314 | 0.400 | 0.260 | 0.239 | 17 | 700 |
| fixed\|e5-small-v2\|hybrid_rerank | 0.284 | 0.687 | 0.780 | 0.518 | 0.525 | 4037 | 700 |
| section\|e5-small-v2\|dense | 0.160 | 0.505 | 0.560 | 0.394 | 0.396 | 18 | 687 |
| section\|e5-small-v2\|hybrid_rerank | 0.192 | 0.590 | 0.640 | 0.461 | 0.476 | 4142 | 687 |

## e2_reranking

ran_at: 2026-12-05T20:01:38.278310+00:00 · n = 50

The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean |
|---|---|---|---|---|---|---|
| dense\|no_rerank | 0.204 | 0.543 | 0.620 | 0.440 | 0.435 | 21 |
| dense\|bge-reranker-base | 0.256 | 0.565 | 0.620 | 0.481 | 0.468 | 2188 |
| dense\|ms-marco-MiniLM-L-6-v2 | 0.256 | 0.581 | 0.660 | 0.486 | 0.485 | 400 |
| hybrid\|no_rerank | 0.224 | 0.597 | 0.680 | 0.456 | 0.465 | 21 |
| hybrid\|bge-reranker-base | 0.280 | 0.665 | 0.720 | 0.528 | 0.538 | 2648 |
| hybrid\|ms-marco-MiniLM-L-6-v2 | 0.276 | 0.641 | 0.720 | 0.511 | 0.516 | 541 |

## e2_reranking_section_strategy

ran_at: 2026-12-05T19:51:54.916417+00:00 · n = 50

The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean |
|---|---|---|---|---|---|---|
| dense\|no_rerank | 0.180 | 0.512 | 0.600 | 0.402 | 0.401 | 23 |
| dense\|bge-reranker-base | 0.176 | 0.499 | 0.580 | 0.444 | 0.414 | 1256 |
| dense\|ms-marco-MiniLM-L-6-v2 | 0.184 | 0.539 | 0.620 | 0.460 | 0.438 | 278 |
| hybrid\|no_rerank | 0.212 | 0.626 | 0.740 | 0.465 | 0.475 | 20 |
| hybrid\|bge-reranker-base | 0.196 | 0.574 | 0.640 | 0.457 | 0.470 | 3838 |
| hybrid\|ms-marco-MiniLM-L-6-v2 | 0.200 | 0.595 | 0.660 | 0.500 | 0.498 | 844 |

## final_retrieval_test

ran_at: 2026-12-05T20:21:50.573962+00:00 · n = 30

The nDCG column uses duplicate-aware page gains. Raw files retain the legacy metric.

| config | precision | recall | hit | mrr | ndcg | latency_ms_mean |
|---|---|---|---|---|---|---|
| selected_default | 0.327 | 0.650 | 0.833 | 0.648 | 0.570 | 556 |
| reference_dense | 0.347 | 0.672 | 0.800 | 0.619 | 0.567 | 19 |
| reference_hybrid_no_rerank | 0.347 | 0.727 | 0.867 | 0.644 | 0.584 | 22 |
| selected_default\|post_hoc_current_labels | 0.327 | 0.752 | 0.833 | 0.648 | 0.639 | 574 |
| reference_dense\|post_hoc_current_labels | 0.300 | 0.680 | 0.767 | 0.608 | 0.578 | 20 |
| reference_hybrid_no_rerank\|post_hoc_current_labels | 0.313 | 0.780 | 0.867 | 0.619 | 0.609 | 22 |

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

ran_at: 2026-12-05T21:25:10.674435+00:00 · n = 56

| config | answer_correct | answer_completeness | behavior_accuracy | json_valid | citation_presence | citation_precision | answers_with_unsupported_numbers | latency_ms_mean |
|---|---|---|---|---|---|---|---|---|
| basic_prompt\|base_model | 0.620 | 0.670 | 0.554 | 0.000 | 0.000 | — | 0.036 | 2661 |
| advanced_prompt\|base_model | 0.640 | 0.720 | 0.554 | 0.893 | 0.960 | 0.403 | 0.536 | 5322 |

## e5_e6_basic_vs_advanced_rag_end_to_end

_not run_

## e7_base_vs_finetuned_rescored

ran_at: 2026-12-05T21:18:36.595205+00:00 · n = 101

| config | task_success | json_valid | schema_valid | citation_f1 | abstain_correct | fact_exact | key_terms_hit | conflict_detected | verdict_correct | missing_recall | refused_prediction | latency_ms | completion_tokens | answers_with_unsupported_numbers | n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 0.158 | 0.653 | 0.653 | 0.373 | 0.802 | 0.350 | — | 0.000 | 0.130 | 0.304 | 0.000 | 6075 | 310 | 0.505 | 101 |
| base\|abstain | 0.000 | 0.750 | 0.750 | 0.000 | 0.250 | — | — | — | — | — | — | 5115 | 247 | 0.583 | 12 |
| base\|chances | 0.000 | 0.667 | 0.667 | 0.167 | 1.000 | — | — | — | — | — | 0.000 | 7333 | 422 | 0.667 | 6 |
| base\|conflict | 0.000 | 1.000 | 1.000 | 0.417 | 1.000 | 0.250 | — | 0.000 | — | — | — | 4649 | 204 | 0.500 | 4 |
| base\|eligibility | 0.000 | 0.261 | 0.261 | 0.346 | 0.696 | — | — | — | 0.130 | 0.304 | — | 7529 | 396 | 0.565 | 23 |
| base\|fact | 0.286 | 0.768 | 0.768 | 0.483 | 0.929 | 0.357 | — | — | — | — | — | 5650 | 285 | 0.446 | 56 |
| base\|exact_overlap | 0.189 | 0.703 | 0.703 | 0.441 | 0.919 | 0.290 | — | 0.000 | — | — | 0.000 | 6546 | 345 | 0.405 | 37 |
| base\|no_exact_overlap | 0.141 | 0.625 | 0.625 | 0.334 | 0.734 | 0.414 | — | 0.000 | 0.130 | 0.304 | — | 5802 | 290 | 0.562 | 64 |
| base\|no_exact_target_overlap | 0.145 | 0.623 | 0.623 | 0.356 | 0.739 | 0.382 | — | 0.000 | 0.130 | 0.304 | — | 5870 | 297 | 0.551 | 69 |
| finetuned | 0.752 | 0.990 | 0.990 | 0.875 | 0.980 | 0.700 | — | 0.250 | 0.870 | 0.435 | 1.000 | 4245 | 150 | 0.059 | 101 |
| finetuned\|abstain | 0.833 | 1.000 | 1.000 | 0.833 | 0.833 | — | — | — | — | — | — | 3181 | 95 | 0.083 | 12 |
| finetuned\|chances | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | — | — | — | — | — | 1.000 | 2815 | 90 | 0.000 | 6 |
| finetuned\|conflict | 0.000 | 1.000 | 1.000 | 0.750 | 1.000 | 0.500 | — | 0.250 | — | — | — | 4106 | 147 | 0.250 | 4 |
| finetuned\|eligibility | 0.870 | 1.000 | 1.000 | 0.986 | 1.000 | — | — | — | 0.870 | 0.435 | — | 5908 | 236 | 0.000 | 23 |
| finetuned\|fact | 0.714 | 0.982 | 0.982 | 0.833 | 1.000 | 0.714 | — | — | — | — | — | 3953 | 134 | 0.071 | 56 |
| finetuned\|exact_overlap | 0.757 | 1.000 | 1.000 | 0.892 | 1.000 | 0.710 | — | 1.000 | — | — | 1.000 | 3794 | 124 | 0.027 | 37 |
| finetuned\|no_exact_overlap | 0.750 | 0.984 | 0.984 | 0.865 | 0.969 | 0.690 | — | 0.000 | 0.870 | 0.435 | — | 4505 | 166 | 0.078 | 64 |
| finetuned\|no_exact_target_overlap | 0.696 | 0.986 | 0.986 | 0.860 | 0.971 | 0.588 | — | 0.000 | 0.870 | 0.435 | — | 4484 | 166 | 0.072 | 69 |

## e7b_context_mismatch_semantic_rescored

_not run_

## e7c_overfitting_train_probe_rescored

_not run_

## e7d_independent_test_rescored

ran_at: 2026-12-05T21:18:36.654800+00:00 · n = 37

| config | task_success | json_valid | schema_valid | citation_f1 | abstain_correct | fact_exact | key_terms_hit | conflict_detected | verdict_correct | missing_recall | refused_prediction | latency_ms | completion_tokens | answers_with_unsupported_numbers | n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 0.108 | 0.838 | 0.838 | 0.221 | 0.784 | 0.200 | 0.800 | — | 0.200 | 0.200 | 0.000 | 4962 | 233 | 0.216 | 37 |
| base\|abstain | 0.000 | 0.875 | 0.875 | 0.000 | 0.000 | — | — | — | — | — | — | 4297 | 217 | 0.250 | 8 |
| base\|chances | 0.000 | 1.000 | 1.000 | 0.000 | 1.000 | — | — | — | — | — | 0.000 | 3577 | 176 | 0.500 | 4 |
| base\|eligibility | 0.000 | 0.200 | 0.200 | 0.453 | 1.000 | — | — | — | 0.200 | 0.200 | — | 10331 | 484 | 0.400 | 5 |
| base\|fact | 0.200 | 0.950 | 0.950 | 0.295 | 1.000 | 0.200 | 0.800 | — | — | — | — | 4162 | 188 | 0.100 | 20 |
| base\|exact_overlap | 0.000 | 1.000 | 1.000 | 0.000 | 1.000 | — | — | — | — | — | 0.000 | 3577 | 176 | 0.500 | 4 |
| base\|no_exact_overlap | 0.121 | 0.818 | 0.818 | 0.247 | 0.758 | 0.200 | 0.800 | — | 0.200 | 0.200 | — | 5130 | 240 | 0.182 | 33 |
| base\|no_exact_target_overlap | 0.121 | 0.818 | 0.818 | 0.247 | 0.758 | 0.200 | 0.800 | — | 0.200 | 0.200 | — | 5130 | 240 | 0.182 | 33 |
| finetuned | 0.460 | 0.973 | 0.973 | 0.721 | 1.000 | 0.150 | 0.400 | — | 0.800 | 0.000 | 0.750 | 3848 | 128 | 0.081 | 37 |
| finetuned\|abstain | 0.875 | 0.875 | 0.875 | 0.875 | 1.000 | — | — | — | — | — | — | 3037 | 101 | 0.125 | 8 |
| finetuned\|chances | 0.750 | 1.000 | 1.000 | 0.750 | 1.000 | — | — | — | — | — | 0.750 | 2740 | 92 | 0.000 | 4 |
| finetuned\|eligibility | 0.800 | 1.000 | 1.000 | 1.000 | 1.000 | — | — | — | 0.800 | 0.000 | — | 7198 | 235 | 0.000 | 5 |
| finetuned\|fact | 0.150 | 1.000 | 1.000 | 0.583 | 1.000 | 0.150 | 0.400 | — | — | — | — | 3555 | 119 | 0.100 | 20 |
| finetuned\|exact_overlap | 0.750 | 1.000 | 1.000 | 0.750 | 1.000 | — | — | — | — | — | 0.750 | 2740 | 92 | 0.000 | 4 |
| finetuned\|no_exact_overlap | 0.424 | 0.970 | 0.970 | 0.717 | 1.000 | 0.150 | 0.400 | — | 0.800 | 0.000 | — | 3982 | 132 | 0.091 | 33 |
| finetuned\|no_exact_target_overlap | 0.424 | 0.970 | 0.970 | 0.717 | 1.000 | 0.150 | 0.400 | — | 0.800 | 0.000 | — | 3982 | 132 | 0.091 | 33 |

