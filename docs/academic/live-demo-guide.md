# Live demo guide (20 minutes, 29–30 December 2026)

Structure required by the specification: problem and value → technical architecture → live
demonstration → fine-tuning and evaluation → questions. Everything below runs locally on the
presenter's laptop (no internet needed except for the three external APIs, which fall back to cached
responses if the network fails).

## T-60 min: start the stack

```bash
brew services start postgresql@18          # PostgreSQL 18 + pgvector 0.8.7
```

```bash
cd ~/dev/ScholarAI/ml && ./serve.sh        # Qwen2.5-1.5B-Instruct-4bit on :8088 (base + QLoRA adapter)
```

```bash
cd ~/dev/ScholarAI/apps/api && APP_URL=http://127.0.0.1:3300 LAB_OPEN_TO_ALL=true uv run uvicorn app.main:app --host 127.0.0.1 --port 8300
```

```bash
cd ~/dev/ScholarAI/apps/web && API_INTERNAL_URL=http://127.0.0.1:8300 npx next dev --webpack --hostname 127.0.0.1 -p 3300
```

Warm-up (loads embedder, reranker, BM25 indexes and the model, so the first live question is fast):

```bash
cd ~/dev/ScholarAI/apps/api && uv run python -c "from app.db.session import SessionLocal; from app.genai.pipeline import run; db=SessionLocal(); print(run(db,'What is the GKS age limit?')['latency_ms'])"
```

Pre-flight checks: open **AI Lab → System health**. All four indicators must be green (PostgreSQL,
pgvector, local LLM server, QLoRA adapter). Close other heavy apps — the laptop has 8 GB RAM.

Sign in at `http://127.0.0.1:3300/login` with a personal account (the shared demo account is
read-only and cannot save tracker items).

## Minute-by-minute script

| Time | Show | Say (key points) |
|---|---|---|
| 0–2 | Discover page (verified catalog + “Next application cycles” watch list) | Problem: scholarship calls are 30–70-page PDFs, rules change yearly, students misread GPA/age rules and miss deadlines. ScholarAI turns official calls into verified, cited data and a grounded assistant that never predicts admission. The watch list shows the next cycles only as the official sites state them (e.g. Stipendium Hungaricum 2027/28: announced, dates not yet published) and never marks a cycle Open without a published opening date and deadline. |
| 2–5 | AI Lab → Document processing; open a chunk viewer on GKS p. 13 | 6 official documents (223 pages, 210 meaningful; 162 meaningful PDF pages), sha256-pinned. Cleaning, header removal, superseded 2025 version kept for conflict questions. Three chunking strategies side by side. |
| 5–8 | AI Lab → RAG pipeline inspector, question “What is the minimum GPA for GKS graduate applicants?” | Walk through rewrite → metadata filter → dense vs BM25 vs hybrid RRF → cross-encoder rerank (before/after lists) → CRAG gate → context with S/D/A source ids. |
| 8–11 | Discover → GKS detail → Check my profile; Funding table (live FX); Host university lookup (ROR + OpenAlex) | Structured PostgreSQL data + deterministic eligibility with page quotes; three external APIs, cached with stale fallback. |
| 11–14 | Assistant: (1) stipend question, (2) “Am I eligible…” with profile toggle, (3) “Will I get Chevening?” | Cited answer + evidence panel + automatic checks (valid citations, numbers found in sources). Eligibility comes from rules, not the model. Out-of-scope / prediction questions are refused. |
| 14–18 | AI Lab → Fine-tuning lab (loss curve, base vs fine-tuned chart, live comparison) and Evaluation tab | Dataset construction and leakage controls, QLoRA hyper-parameters, held-out results; then E1–E7 headline numbers including where the fine-tuned model did *not* improve. |
| 18–20 | Tracker | Product value: track status, checklist and deadlines. Close with limitations and next steps. |

## Where the demo runs

The demo runs **locally** (the stack above). The public site `https://scholarai-indol.vercel.app` is
the earlier version built from `main` and is deliberately left untouched; it does not contain the
fine-tuned model. No zero-cost host that can run the full stack with the fine-tuned model was
verified (see `deployment-investigation.md`), so the local laptop is the primary demo environment.
Fallback if the laptop fails: the committed result files and charts in `apps/api/eval/results/`
and a screen recording of the full script, which the student should record during the rehearsal.

## Questions to rehearse

See `student-study-guide.md` (section “Likely viva questions”).

## If something fails live

| Failure | Recovery |
|---|---|
| Model server down | The assistant still retrieves and shows evidence and explains that generation is offline; restart `ml/serve.sh` (≈10 s). |
| External API timeout | Cached response shown and marked *stale*; continue. |
| Laptop memory pressure | Stop the web dev server and use the production build (`npm run build && npm start`), or close the browser tabs not in use. |
| Wi-Fi unavailable | Everything except fresh ROR/OpenAlex/FX calls works offline (`HF_HUB_OFFLINE=true`). |
