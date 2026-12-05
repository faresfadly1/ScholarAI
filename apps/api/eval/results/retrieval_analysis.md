# Retrieval analysis (generated from committed results)

Sources: e2_reranking ran_at 2026-12-05T20:01:38.278310+00:00; final_retrieval_test ran_at 2026-12-05T20:21:50.573962+00:00; e3b_crag_calibration ran_at 2026-12-05T20:04:32.383189+00:00.

## 1. Pages removed or added by reranking

### Dev set (semantic chunks): `hybrid|no_rerank` → `hybrid|ms-marco-MiniLM-L-6-v2`

* cases where reranking **lost** relevant pages from the top-5: 4
* cases where reranking **gained** relevant pages: 9
* unchanged recall: 37

| case | Δ recall | question | top-5 after rerank |
|---|---|---|---|
| q35 | -1.00 | My university uses a 100-point grading scale. What does GKS require? | Application Guidelines for Graduate Degrees (Word), section 58; Application Guidelines for Graduate Degrees (Word), section 28; Call for Applications for bachel |
| q29 | -0.50 | Do I need a TOPIK certificate to apply to GKS? | Application Guidelines for Graduate Degrees (Word), section 58; Application Guidelines for Graduate Degrees (Word), section 58; Application Guidelines for Gradu |
| q37 | -0.50 | Did the GKS degree-programme allowance change between the 2025 and 2026 guidelines? | Application Guidelines for Graduate Degrees, p. 31–32; Application Guidelines for Graduate Degrees (Word), section 48; Application Guidelines for Graduate Degre |
| q24 | -0.33 | When does the GKS Embassy Track online application close? | Application Guidelines for Graduate Degrees, p. 24; Application Guidelines for Graduate Degrees, p. 25; Application Guidelines for Graduate Degrees, p. 26; Appl |

Gains: q04 (+0.20), q13 (+0.33), q15 (+0.50), q18 (+1.00), q19 (+0.20), q23 (+1.00), q39 (+0.50), q41 (+0.33), q42 (+0.50)

### Held-out set (full selected pipeline: rules rewrite + adaptive version filter + rerank): `reference_hybrid_no_rerank` → `selected_default`

* cases where reranking **lost** relevant pages from the top-5: 6
* cases where reranking **gained** relevant pages: 4
* unchanged recall: 20

| case | Δ recall | question | top-5 after rerank |
|---|---|---|---|
| t12 | -1.00 | What can GKS applicants recommended by UNHCR submit as proof of citizenship? | Application Guidelines for Graduate Degrees, p. 53; Application Guidelines for Graduate Degrees, p. 29–30; Application Guidelines for Graduate Degrees, p. 63; A |
| t22 | -1.00 | Which identification document should I select in the Stipendium Hungaricum application if  | Application Guide for the Stipendium Hungaricum Programme 2026/2027, p. 30; Call for Applications for doctoral programmes 2026/2027, p. 13; Call for Application |
| t06 | -0.50 | Will GKS tell applicants why they passed or failed a screening stage? | Application Guidelines for Graduate Degrees, p. 32; Application Guidelines for Graduate Degrees, p. 14–15; Application Guidelines for Graduate Degrees, p. 14; A |
| t13 | -0.50 | If a final GKS candidate renounces the scholarship before enrolment, how long are they bar | Application Guidelines for Graduate Degrees, p. 29; Application Guidelines for Graduate Degrees, p. 14; Application Guidelines for Graduate Degrees, p. 31–32; A |
| t16 | -0.50 | What is the e-mail address of the Korean Embassy in Brazil listed for GKS applicants? | Application Guidelines for Graduate Degrees, p. 29; Application Guidelines for Graduate Degrees, p. 39; Application Guidelines for Graduate Degrees, p. 39; Appl |
| t19 | -0.50 | Can I apply for GKS with a provisional graduation certificate? | Application Guidelines for Graduate Degrees, p. 54–55; Application Guidelines for Graduate Degrees, p. 54; Application Guidelines for Graduate Degrees, p. 55; A |

Gains: t10 (+1.00), t23 (+0.25), t26 (+0.25), t28 (+0.17)

Note: on the held-out set the two configurations differ in the adaptive version filter as well as the reranker, so a loss can come from either. Cases t06/t13/t16/t19 lose a labelled relevant page of the superseded 2025 document that the filter excludes (section 3).

## 2. Superseded (2025) evidence in the top-5

| set | config | 2025 citations / all top-5 citations | share |
|---|---|---|---|
| dev (questions not naming 2025) | hybrid|no_rerank | 68 / 240 | 0.28 |
| dev (questions not naming 2025) | hybrid|ms-marco-MiniLM-L-6-v2 | 84 / 240 | 0.35 |
| held-out (questions not naming 2025) | reference_hybrid_no_rerank | 15 / 120 | 0.12 |
| held-out (questions not naming 2025) | selected_default | 1 / 120 | 0.01 |

## 3. Version labels (post-hoc analysis on the held-out set; not used for selection)

| config | recall | nDCG | recall with current-version labels | nDCG with current-version labels |
|---|---|---|---|---|
| selected_default | 0.650 | 0.660 | 0.752 | 0.751 |
| reference_hybrid_no_rerank | 0.727 | 0.682 | 0.780 | 0.706 |
| reference_dense | 0.672 | 0.678 | 0.680 | 0.695 |

## 4. Latency (ms per query, retrieval only)

| set | config | mean | p50 | p95 |
|---|---|---|---|---|
| held-out | selected_default | 556 | 548 | 713 |
| held-out | reference_dense | 19 | 18 | 22 |
| held-out | reference_hybrid_no_rerank | 22 | 22 | 23 |
| dev | dense|no_rerank | 21 | — | — |
| dev | dense|bge-reranker-base | 2188 | — | — |
| dev | dense|ms-marco-MiniLM-L-6-v2 | 400 | — | — |
| dev | hybrid|no_rerank | 21 | — | — |
| dev | hybrid|bge-reranker-base | 2648 | — | — |
| dev | hybrid|ms-marco-MiniLM-L-6-v2 | 541 | — | — |

## 5. CRAG threshold trade-off

Calibration n = {'answerable': 42, 'out_of_scope': 8} (SFT validation split); evaluation n = {'answerable': 50, 'out_of_scope': 6} (questions.yaml).

| threshold | calib: abstain on OOS | calib: false abstain | eval: abstain on OOS | eval: false abstain | eval: balanced acc. |
|---|---|---|---|---|---|
| 0.005 | 0.0 | 0.0 | 0.0 | 0.0 | 0.5 |
| 0.01 | 0.0 | 0.0 | 0.0 | 0.0 | 0.5 |
| 0.02 | 0.0 | 0.0 | 0.0 | 0.0 | 0.5 |
| 0.05 | 0.0 | 0.0 | 0.0 | 0.0 | 0.5 |
| 0.1 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.15 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.2 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.3 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.4 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.5 | 0.0 | 0.0 | 0.1667 | 0.0 | 0.5833 |
| 0.6 | 0.0 | 0.0 | 0.5 | 0.0 | 0.75 |
| 0.7 | 0.375 | 0.0 | 0.5 | 0.0 | 0.75 |
| 0.8 | 0.375 | 0.0 | 0.6667 | 0.0 | 0.8333 |
| 0.9 | 0.5 | 0.0 | 0.6667 | 0.02 | 0.8233 |
| 0.95 | 1.0 | 0.0 | 0.6667 | 0.06 | 0.8033 |
| 0.98 | 1.0 | 0.0238 | 0.8333 | 0.12 | 0.8567 |
| 0.99 | 1.0 | 0.0952 | 0.8333 | 0.24 | 0.7967 |
| 0.995 | 1.0 | 0.1905 | 1.0 | 0.34 | 0.83 |

* selected_threshold: 0.95
* current_threshold: 0.15
