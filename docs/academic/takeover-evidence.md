# ScholarAI 2.0 takeover evidence

Observed on the local Apple M2 (8 GiB RAM) on 5–6 December 2026. The university specification
contains 12 pages. Its seven published grading categories total 90 points. The accepted
demonstration can run locally.

| Check | Evidence |
|---|---|
| Original checkout | `~/dev/ScholarAI`, feature branch `generative-ai-final-project`. Takeover HEAD `4fe7447`, 12 commits ahead of the remote `9b46808`. Recovery branch `codex/scholarai-takeover-20261205` and a local copy of logs, adapters, and the deployment draft. |
| Existing training | Training log ends at iteration 670 of 900, no active training process and no terminal error recorded. Checkpoints 100–600 were present. The original adapter and all checkpoints were preserved. |
| Selected checkpoint | 500, earliest checkpoint at the lowest validation loss printed (0.009, tied with 600 at three decimals). Selected before held-out inference. SHA-256 `1b422dacdc60820aaa81aaad930b93e8227104f3f8f6035a0f9df9db819ca8ed`. |
| Local relational and vector store | PostgreSQL 18.4, pgvector 0.8.7, Alembic revision 0002, HNSW cosine index. 6 documents, 223 pages/sections, 210 meaningful: 162 PDF pages and 48 DOCX sections. 4,548 chunks across five strategy/model combinations, 27 rules and 16 funding items. |
| Migration verification | Created a separate scratch PostgreSQL database. Both PostgreSQL 18/pgvector and a fresh SQLite database reached the migration head and passed `alembic check`. PostgreSQL vector cosine-distance query returned the expected 1. |
| Browser walkthrough | Registered a synthetic student through the web UI, then opened Discover, GKS detail, Tracker, Assistant and AI Lab. Tracking a historical GKS application produced an Interested entry with Closed deadline status. Lab showed live PostgreSQL, pgvector, model and adapter and the observed loss curve. |
| Fine-tuned browser answer | GKS minimum GPA question returned a real QLoRA response in 14.576 s citing the 2026 guideline, p. 13. It stated the four GPA scales. The heuristic flagged the page number as an unsupported number. Source markers and original evidence remained visible. |
| Local multi-source and privacy check | Authenticated requests returned ROR and OpenAlex institution data and Frankfurter FX data from fresh local cache. A real funding answer cited A1 and received all three source types (S/D/A). Answer latency was 13.259 s. In a two-account test, the persisted assistant question appeared only in the submitting account's history. An unauthenticated request to Lab returned 401. |
| Independent retrieval | Original recall@5 was 0.650 selected, 0.672 dense, 0.727 hybrid. MRR was 0.648, 0.619 and 0.644 respectively. Duplicate-aware nDCG re-scoring was 0.570, 0.567 and 0.584. See `rescored_ndcg.json`; no model or retrieval parameters were selected using these test scores. |
| Independent generation | E7d compared both models on 37 frozen questions, using identical prompts and decoding. Corrected automated task success was 4/37 base and 17/37 adapted. Citation F1 0.221 → 0.721, valid JSON 31/37 → 36/37, exact fact quotation 4/20 → 3/20 and key-term coverage 16/20 → 8/20. These are automatic proxies, with visible regressions. |
| CI at `70c72f1` | All five jobs passed. API, web, E2E, Compose configuration, and Docker images. Local tests returned 72 backend, 13 web unit and 2 Playwright workflow passes. |
| Current public site | Vercel homepage returned 200. Its `/api/ready` returned 504 on one request and then 200 after direct Render `/health` and `/ready` each returned 200 in 9.4 s. Warm Vercel readiness took 0.56 s. This was the earlier release. No cloud resources were provisioned or reconfigured. |

An additional live check matched all 27 eligibility quotes and all 16 funding quotes against
their extracted source pages. With real PostgreSQL and separate synthetic accounts, the owner
uploaded and downloaded a PDF (exact bytes and `Cache-Control: no-store`). A second user received
404 on read, download and delete, a signed-out user received 401 on download, and invalid PDF
content was rejected at upload with 415. The synthetic file was deleted after the check. All five
GitHub jobs passed on `393b552`; the current local backend suite had 73 passes.

The initial E7d scorer searched the raw JSON for the word “insufficient”, inadvertently matching the
required key `insufficient_evidence` even when false. `e7d_independent_test_rescored.json` uses the
actual boolean (or stated abstention for invalid JSON), and matches an eligibility verdict against the
opening answer instead of mixing it with individual rule descriptions. Original measured responses
and scoring are preserved. This is a post-hoc measurement correction; it was not used to select or
tune the model. Strict quotation can reject a correct paraphrase and term coverage can reward a
partially correct answer, so both numbers are reported alongside examples. For example, the base
model asserted a deadline for an out-of-corpus scholarship, and the adaptation explicitly abstained
on the same question. On another question it attributed an unrelated GKS language requirement to a
different programme. The independent split remains an evaluation set.

The original nDCG counted every matching chunk even when several chunks covered the same labelled
page, allowing scores above 1. The revised ranking metric discounts by rank, gives credit only if a
chunk introduces a newly covered relevant page, and caps the ideal ranking length by distinct
labelled pages. The original results remain available and precision, recall, hit rate, MRR, and
latency values are untouched.


On the updated build, Discover showed an open Euroculture 2027–2029 scholarship application and
the January RELIC opening with direct provider links and funding. Discover, Tracker, Lab and Assistant
had no horizontal page overflow at a 390 px device viewport. A second GKS response rendered as
valid structured output in 12.278 s with an official page citation. The exact cached base-model
revision was `8b403126fc14f14cfc99bb4cfa72ecbc129ea677`; its local model weight file was 868,628,559 bytes.

The extended audit checked validation as well as training. The original validation split reused
41 of 50 normalized questions and 38 of 50 target answers from training. This limits the
checkpoint-selection evidence. The 20-case isolated validation pack uses two unseen programmes
and is reserved for future selection. Inspect the linked fine-tuning report for limitations.
