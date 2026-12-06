# Local acceptance record — 6 December 2026

Machine: Apple M2, 8 GiB unified memory, macOS. Branch `generative-ai-final-project`.
Selected adapter: `ml/adapters/scholarai-qlora-checkpoint-500` (SHA-256 `1b422dac…ca8ed`).
Production default model after E8: **base** (fine-tuned selectable).

## One-command start (`./scripts/academic-demo.sh`)

| Stage (launcher stamps) | Run 1 | Run 2 | Run 3 | Run 4 |
|---|---:|---:|---:|---:|
| Database + knowledge base checked | 1 s | 1 s | 1 s | 2 s |
| Model server ready (MLX, Qwen2.5-1.5B 4-bit) | 3 s | 2 s | 4 s | 4 s |
| API ready | 6 s | 5 s | 5 s | 6 s |
| Web ready (`next start`) | 7 s | 6 s | 6 s | 7 s |

These are *warm-disk* starts: the model weights (≈ 0.84 GB) were already in the macOS file cache
from the evaluation runs. A start after a reboot reads the weights from SSD and will take longer;
it was not measured. The first assistant request after a start loads the embedder and cross-encoder
and took **9.4 s** (run 1) and **16.4 s** (run 3, eligibility question, 600 generated tokens);
warm requests took 6.3–6.7 s (fine-tuned) and 12.1 s (base, eligibility, hit the 600-token limit).
A CRAG abstention returns in 1.9 s. Peak resident memory of model server + API + web during
run 1, sampled every second: **2.09 GB** (lower bound: Metal allocations of the MLX server are not
fully reflected in RSS).

## Browser checks (built-in browser, `http://127.0.0.1:3300`)

| Area | Result |
|---|---|
| Registration of a synthetic local account (`@example.com`, e2e fixture password) and onboarding profile | Pass |
| Discover: verified catalog (4 programmes, 27 requirements, 16 funding rows) and watch list `v2026-12-06.2` | Pass — Euroculture computed **Open** (15 Oct 2026 – 15 Jan 2027), RELIC **Upcoming**, SH 2027/28 Upcoming without dates, GKS-G Unknown, GKS-U Closed, Türkiye Unknown; every card quotes its official page |
| GKS detail: requirements with page quotes, funding with live Frankfurter conversion (rates of 2026-12-04) | Pass |
| Deterministic eligibility check | Pass — 4 met / 0 not met / 6 unknown, each with page and quote; "does not predict or guarantee selection" |
| Tracker: start tracking from detail page, item appears on `/tracker` | Pass |
| Host university lookup (ROR + OpenAlex, live) | Pass — KAIST record and research output; "context, not a ranking of your chances" |
| Assistant, base (default): GKS minimum GPA | Pass — cited GKS 2026 p. 13; number check flagged 2.64 for manual verification |
| Assistant, fine-tuned: SH master's monthly stipend | Pass — HUF 43,700 (S1, p. 6) |
| Assistant: "Will I get the Chevening scholarship?" | Pass — corrective-RAG abstention, no prediction |
| Assistant with profile: "Am I eligible for GKS 2026 as a master's applicant?" | **Defect found and fixed** — both models' narratives contradicted the rule engine (base: "You are eligible"; fine-tuned: "You do not meet …"; engine: "More information is needed"). Commit `0c7b549` adds a deterministic contradiction check; re-test shows the red warning "The generated text contradicts the rule-based check — rely on the rule-based check". The model text is not rewritten. The base answer also exceeded 600 tokens (free-text fallback, flagged). |
| AI Lab: documents (6 docs, 223 pages, 210 meaningful, 4 548 chunks), system health, fine-tuning lab, live base-vs-fine-tuned comparison (18.8 s) | Pass |
| AI Lab: Evaluation tab | **Defect found and fixed** — failed after the E8 freeze manifest was added (`KeyError: 'experiment'`); commit `6aa41cd`; now lists E1–E8c |
| Mobile 390 × 844: assistant, discover, dashboard, compare, profile, scholarships, roadmap, documents, tracker, lab | Pass; **defect fixed** on the scholarship detail page (456 px wide), commit `a1dfbb9` |
| Security headers | `frame-ancestors 'none'` blocked an iframe probe |

Not exercised in this browser session: document upload/extraction and analysis simulation (no
file-upload tool in the built-in browser and no local Playwright browser); they are covered by
`tests/e2e/application.spec.ts`, which runs in GitHub CI. Offline (Wi-Fi off) fallback was not
re-tested.
