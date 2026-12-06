# ScholarAI 2.0 — final handover, 6 December 2026

Branch `generative-ai-final-project` (never merged into `main`; no force-push). Every number below
is read from a committed result file or the acceptance record; nothing was re-trained.

## Who did what

| Phase | Commits | Work |
|---|---|---|
| Claude, first pass (5 Dec, 22:09–23:43) | `e425015` … `4fe7447` | Ingestion, three chunking strategies, hybrid retrieval with RRF, reranking, CRAG, verified catalog with deterministic eligibility, ROR/OpenAlex/Frankfurter clients, grounded generation, web Discover/Tracker/Assistant/AI Lab, 56-case evaluation set, SFT dataset, QLoRA run (stopped at 670/900), E1/E2/E3b/E4/E7, independent retrieval and E7d test sets |
| Codex (6 Dec, 00:09–00:30) | `f7de160` … `6408a2b` | Takeover audit (`takeover-evidence.md`), checkpoint 500 packaging, leakage/isolation audit, resumable evaluation, E7d re-scoring, duplicate-aware nDCG, opportunity filtering, first PDF render |
| This continuation (6 Dec, 02:25–03:45) | `386b120` … this file | E3 ablation, E5/E6 with McNemar, E7b/E7c, regression diagnosis, SFT-validation audit (46/50 near-duplicates → excluded), checkpoints 300–600 on an isolated pack, pre-registered routing study, freeze, E8b/E8c, default model → base, GGUF export + parity, cold-start and browser acceptance (3 defects fixed), report/doc updates, valid 7-page PDF, CI |

## Architecture, model and checkpoint

Next.js 16 → FastAPI → PostgreSQL 18/pgvector + local `mlx_lm.server` (Qwen2.5-1.5B-Instruct 4-bit).
Retrieval: semantic chunks, BGE-small embeddings, BM25 + dense with RRF, MiniLM cross-encoder,
CRAG gate at 0.95. Structured D# records (catalog + deterministic eligibility) and A# API records.
**Default model: base.** Fine-tuned adapter `ml/adapters/scholarai-qlora-checkpoint-500`
(SHA-256 `1b422dac…ca8ed`) remains selectable. Routing configuration frozen in
`apps/api/app/genai/routing_rules.json` (not adopted). The rule engine's verdict is authoritative;
`verdict_conflict` flags contradicting narratives.

## Metrics

| Experiment | Result |
|---|---|
| E1/E2 retrieval (50) | semantic hybrid + MiniLM recall@5 0.641, corrected nDCG 0.516 |
| E3 ablation (50) | full pipeline recall@5 0.718, hit 0.82, nDCG 0.621, 525 ms; LLM rewriting hurt |
| E3b CRAG (56) | 4/6 out-of-scope rejected, 3/50 false abstentions |
| E4 prompts (56) | valid JSON 0/56 → 50/56; correctness 62 % vs 64 % |
| E5/E6 end-to-end (56) | basic 0.40, advanced + base 0.60 (McNemar p = 0.012), advanced + fine-tuned 0.42 (vs base p = 0.29) |
| E7d independent (37) | task success 4 → 17, citation F1 0.221 → 0.721, key-term coverage 16/20 → 8/20 |
| Checkpoint pack (20, isolated) | base 10, ckpt 300 6, 400 3, **500 10**, 600 6 |
| E8b dev (56) | correctness base 0.60 / fine-tuned 0.48 / routed 0.56 |
| **E8c held-out (30, frozen)** | **base 17/30, fine-tuned 11/30 (p = 0.031), routed 17/30 = base** |
| GGUF parity (12) | F16 identical to MLX + adapter 11/12; Q4_K_M Metal citation F1 0.556; Q4_K_M CPU 0.306 |

## Acceptance, tests and CI

- One command, `./scripts/academic-demo.sh` → `http://127.0.0.1:3300`: web ready in 6–7 s over
  four warm-disk runs; first answer 9.4–16.4 s, later 6.3–12.1 s; peak RSS ≥ 2.09 GB
  (`acceptance-2026-12-06.md`).
- Browser (desktop + 390 px mobile): all areas pass; 3 defects found and fixed (eligibility
  narrative contradiction, Lab evaluation tab, mobile overflow). Upload flow covered by CI e2e.
- Local: backend 77 passed; ruff check + format clean; web lint/tsc, 13 unit tests, 3 script
  tests, production build; Alembic upgrade + check on fresh SQLite.
- GitHub CI on `c5fdb36` ([run 47589262292](https://github.com/faresfadly1/ScholarAI/actions/runs/47589262292)):
  all five jobs passed — api, web, e2e (Playwright, including document upload), compose-config,
  docker-images.

## Artifacts

| Item | Location |
|---|---|
| Technical report PDF, 7 pages | `~/Documents/ScholarAI-final-artifacts/ScholarAI-2.0-Technical-Report.pdf` (SHA-256 `5ccf276a…4937e`) |
| Checkpoint 500 archive | `~/Documents/Codex/2026-12-01/deploy-4-trigger-duration-deploy-use/scholarai-artifacts/scholarai-checkpoint-500.zip` (SHA verified) |
| GGUF F16 / Q4_K_M | `~/dev/scholarai-gguf/` (not committed; manifest in `apps/api/eval/results/gguf/`) |
| Results | `apps/api/eval/results/` |
| Recovery tag | `recovery-claude-takeover-20261206` → `6408a2b` |

## Deployment

No zero-cost host runs the full 2.0 stack; Oracle Always Free A1 is the only candidate and needs
the owner's card-verified account plus staging and an E8-style CPU evaluation. **Cost: $0.** No
resources created. `https://scholarai-indol.vercel.app` (from `main`) is unchanged.

## Decisions

| Decision | Verdict | Basis |
|---|---|---|
| Academic submission | **GO** | Every mandatory requirement has committed evidence (`requirements-matrix.md`); 7-page PDF verified; negative results reported honestly |
| Live demonstration | **GO (local laptop)** | Cold start 6–7 s, browser acceptance passed, fallback = committed results + a screen recording the owner should make at rehearsal |
| Public production deployment of 2.0 | **NO-GO** | No staged zero-cost host; CPU-quantized quality lower on parity prompts; existing production kept |

## Owner actions

1. Submit the PDF, a source archive (`git archive` of this branch) and the checkpoint ZIP through
   the course channel before 27 Dec 2026.
2. Rehearse with `live-demo-guide.md` and record a fallback screen capture.
3. If the deployed v1 demo account uses the same password as the local seed value written in the
   README/CI, change it in the deployed app (the value has been public since the first commit).
4. Optional: create an Oracle Cloud account yourself (card verification) if you want a staging
   attempt; nothing was created on your behalf.
5. Optional: `npx playwright install chromium` locally (a browser download) to run e2e on the Mac.
6. Merging into `main` is your decision; it was not done.
