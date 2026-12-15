# Live demo guide (20 minutes, 29–30 December 2026)

Structure required by the specification: problem and value → technical architecture → live
demonstration → fine-tuning and evaluation → questions. Everything below runs locally on the
presenter's laptop (no internet needed except for the three external APIs, which fall back to cached
responses if the network fails).

## One-time setup on Apple Silicon

Use Python 3.12, Node.js 24, uv, PostgreSQL 18 with pgvector, and the local checkpoint
archive. Start PostgreSQL with `brew services start postgresql@18`. Create a dedicated
local database (for example `createdb scholarai_academic`). Set `DATABASE_URL` in
`apps/api/.env` to a loopback PostgreSQL connection for that database. Use a separate
database from production.

From the repository root:

```bash
npm ci
npm run build
(cd ml && uv sync --frozen)
(cd apps/api && uv sync --frozen --group genai)
(cd apps/api && uv run alembic upgrade head)
(cd apps/api && uv run python -m app.genai.ingest --fetch)
```

The ingestion command pins official files by SHA-256, builds the default semantic BGE index
and loads the verified catalog. For the full comparison indexes use the commands and model
identifiers in the evaluation report. Run the model server and send one Assistant request while
online during rehearsal to cache Qwen, BGE and MiniLM. The checked-in benchmark targets are synthetic
or drawn from the labelled public corpus. Never use a student's private application in the demo.

Extract the supplied checkpoint ZIP into a local folder. Set `LLM_FINETUNED_ADAPTER` to the
absolute `checkpoint-500` directory containing `adapter_config.json` and `adapters.safetensors`.
The expected adapter SHA-256 is listed in the [takeover evidence](takeover-evidence.md).
Keep the original training checkpoints separately.

## T-60 min: run the local rehearsal

```bash
export LLM_FINETUNED_ADAPTER="/absolute/path/to/checkpoint-500"
./scripts/academic-demo.sh
```

The launcher verifies loopback PostgreSQL, runs pending migrations, checks the expected vector
index and catalog, and starts the cached model, API and production web build on 8088, 8300 and
3300 respectively. Override ports with `MODEL_PORT`, `API_PORT` and `WEB_PORT`. It prints the
log directory and stops the services it started on Ctrl-C. The desktop is never exposed publicly.
Provide a local `DEMO_PASSWORD` when starting the launcher if the database needs the shared
synthetic seed. Sign in at [localhost](http://127.0.0.1:3300/login) with a synthetic personal
account to demonstrate saving tracker items. The shared demo account is read-only.

Open AI Lab → System health and verify PostgreSQL, pgvector, the model server and the adapter.
Warm up with “What is the minimum GPA for GKS graduate applicants?” Verify the answer shows
the 2026 guide and page 13. Rehearse a funding question and an out-of-scope question as well.
Local inference uses cached weights. External API results retain their provider timestamp and
display a stale label after a provider failure.

## Minute-by-minute script

| Time | Show | Say (key points) |
|---|---|---|
| 0–2 | Discover page (verified catalog + “Next application cycles” watch list) | Problem: scholarship calls are 30–70-page PDFs, rules change yearly, students misread GPA/age rules and miss deadlines. ScholarAI turns official calls into verified, cited data and a grounded assistant that never predicts admission. The watch list shows the next cycles only as the official sites state them (e.g. Stipendium Hungaricum 2027/28: announced, dates not yet published) and never marks a cycle Open without a published opening date and deadline. |
| 2–5 | AI Lab → Document processing; open a chunk viewer on GKS p. 13 | 6 official documents (223 pages, 210 meaningful; 162 meaningful PDF pages), sha256-pinned. Cleaning, header removal, superseded 2025 version kept for conflict questions. Three chunking strategies side by side. |
| 5–8 | AI Lab → RAG pipeline inspector, question “What is the minimum GPA for GKS graduate applicants?” | Walk through rewrite → metadata filter → dense vs BM25 vs hybrid RRF → cross-encoder rerank (before/after lists) → CRAG gate → context with S/D/A source ids. |
| 8–11 | Discover → GKS detail → Check my profile; Funding table (live FX); Host university lookup (ROR + OpenAlex) | Structured PostgreSQL data + deterministic eligibility with page quotes; three external APIs, cached with stale fallback. |
| 11–14 | Assistant: (1) stipend question, (2) “Am I eligible…” with profile toggle, (3) “Will I get Chevening?” | Cited answer + evidence panel + automatic checks (valid citations, numbers found in sources). Eligibility comes from rules, not the model. Out-of-scope / prediction questions are refused. The base model is the default; switch the *Model* selector to fine-tuned for one question to show the adapter is live. If a narrative contradicts the rule verdict, a red badge says so — explain that the rule engine is authoritative. Expect ≈ 6–12 s per answer, 9–16 s for the first. |
| 14–18 | AI Lab → Fine-tuning lab (loss curve, base vs fine-tuned chart, live comparison) and Evaluation tab | Dataset construction and leakage controls, QLoRA hyper-parameters, held-out results; then E1–E8 headline numbers including where the fine-tuned model did *not* improve, and why the base model is the default (E8c 17/30 vs 11/30, routing tied base). |
| 18–20 | Tracker | Product value: track status, checklist and deadlines. Close with limitations and next steps. |

## Where the demo runs

**Primary, once the owner-approved production cutover is done:** the public site
`https://scholarai-indol.vercel.app` (ScholarAI 2.0) in Chrome on the laptop. It runs on free
hosted services and the laptop's own GPU (WebGPU); nothing depends on the local stack.

* T-30 min: open the site and sign in (this wakes the sleeping API, ≈ 36 s measured); ask one question with
  each model so both are downloaded (≈ 0.9 GB each, once) and cached by the browser; use Wi-Fi.
* Expect ≈ 15–25 s per answer with the fine-tuned model on an M2. The **base** model on WebGPU
  sometimes repeats text until the 600-token limit (≈ 45–50 s); the server then marks the answer
  *not valid / not grounded*. Show that honestly (it is the measured limitation in the model card)
  and use the fine-tuned model for the live assistant questions; the base model appears in the
  Lab's side-by-side comparison.
* The Lab is visible to every signed-in user only if `LAB_OPEN_TO_ALL=true` was chosen at cutover;
  otherwise sign in with an admin account.

**Fallback:** the local stack above (MLX models, no internet needed except for fresh external-API
calls). Before the cutover, or if the public services are unavailable (Render free hours, Supabase
pause, Wi-Fi), the demo runs locally exactly as scripted. Last resort: the committed result files
and charts in `apps/api/eval/results/` and a screen recording of the full script made during the
rehearsal.

## Questions to rehearse

See `student-study-guide.md` (section “Likely viva questions”).

## If something fails live

| Failure | Recovery |
|---|---|
| Model server down | The assistant still retrieves and shows evidence and explains that generation is offline; restart `ml/serve.sh` (≈10 s). |
| External API timeout | Cached response shown and marked *stale*; continue. |
| Laptop memory pressure | Stop the web dev server and use the production build (`npm run build && npm start`), or close the browser tabs not in use. |
| Wi-Fi unavailable | Everything except fresh ROR/OpenAlex/FX calls works offline (`HF_HUB_OFFLINE=true`). |
