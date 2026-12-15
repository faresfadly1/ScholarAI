# ScholarAI 2.0 public deployment at $0 — Vercel + Render Free + Hugging Face + in-browser generation

Public URL (unchanged): <https://scholarai-indol.vercel.app>. No payment card, paid plan, trial or
paid API is used anywhere. Nothing runs on the owner's Mac.

## 1. Architecture

```
visitor's browser ───────────────────────────────────────────────────────────────────────────
  Next.js UI  ── /api/* ──▶ Vercel Hobby (same project, same URL) ── proxy secret ──▶ Render Free
  WebLLM 0.2.89 in a Web Worker (WebGPU, shader-f16)                                (FastAPI, 512 MB)
     ▲ downloads once, cached by the browser                                         │
     │                                                                                ├─ PostgreSQL + pgvector
  Hugging Face (public, pinned commits)                                               │   (Supabase Free in
     • base      faresfadly/scholarai-qwen2.5-1.5b-base-q4f16_1-MLC   @ 7e9156b        │    production, Neon
     • fine-tuned faresfadly/scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC @ b3b5033       │    Free in staging)
     • model library: prebuilt WebLLM wasm, pinned URL + SRI hash                     ├─ private S3 bucket
                                                                                      │   (Supabase Storage)
  int8 encoders faresfadly/scholarai-onnx-int8-encoders @ 9fbfcfe ── baked into ──▶ ├─ ROR / OpenAlex /
                                                                     the API image      Frankfurter APIs
```

Division of work for one question:

1. The **server** rewrites the query (rules or LLM), runs hybrid BM25 + dense retrieval (bge-small,
   pgvector HNSW), reranks with the MiniLM cross-encoder, applies the CRAG gate, adds structured
   catalogue rows (`D#`) and external API facts (`A#`), and builds the prompt.
2. If text must be generated, it replies `{"status": "generation_required", "requests": [...]}`.
   Each request names the model, pinned URL, messages and limits, and carries a key that is a
   SHA-256 of what the server built.
3. The **browser** runs the request with WebLLM (`apps/web/lib/browser-llm.ts`) after the visitor
   has agreed to the download (about 880 MB per model, once). It posts the text back.
4. The server accepts only outputs whose key it issued, then verifies them as before: JSON
   validity, citations that exist, numbers supported by evidence, abstention gate. Nothing the
   browser sends is trusted for scoring; the runtime details it reports are only displayed.

Why this design (all alternatives were checked against the zero-cost rules, 6 Dec 2026):

| Option | Fact | Verdict |
|---|---|---|
| Server-side LLM on Render Free | 512 MB RAM, 0.1 CPU | Cannot hold a 1.5B model |
| Oracle Always Free | asks for a payment card at sign-up | Rejected (card) — see the superseded [oracle-free-2.0.md](oracle-free-2.0.md) |
| Hugging Face Spaces (CPU/GPU) | Docker/Gradio compute needs a paid plan beyond ZeroGPU quotas | Rejected |
| **WebLLM in the visitor's browser** | Free, the visitor's GPU, same fine-tuned weights | **Chosen** |

## 2. What was converted and how it was validated

| Artifact | How | Validation |
|---|---|---|
| Base and checkpoint-500 models → MLC `q4f16_1` | `ml/export_webllm.py` (max-abs scales; least-squares variant rejected) | Isolated 20-case validation pack: base 11/20, fine-tuned 10/20 vs MLX reference 10/20 and 10/20 (`apps/api/eval/results/webllm_validation/`) |
| Publication | `ml/hf_publish.py` | Public Apache-2.0 repos; every file SHA-256 checked after an anonymous download |
| Encoders (bge-small, e5-small, MiniLM) → ONNX, then dynamic int8 (per-channel) | `ml/quantize_encoders.py`, `ml/hf_publish_encoders.py` | Choice made on the 50 development questions only (`eval/onnx_int8_select.py`); held-out test: precision/hit/recall equal to PyTorch, nDCG@5 0.5708 vs 0.5699 (`eval/results/onnx_parity_int8.json`) |

Known limitation (published in the model card): the **base** export repeats text until the
600-token cap on some prompts with greedy decoding (5 of 12 test prompts; observed again in
staging). The server marks such answers `json_valid: false, grounded: false` and the UI shows the
failed checks. In the staging runs the fine-tuned model's answers ended normally (`finish_reason: stop`).

## 3. Memory on the 512 MB Render instance (measured)

| Configuration | Peak memory | Result |
|---|---:|---|
| fp32 ONNX encoders, reranker batch 16 (as first deployed) | — | OOM-killed twice on Render |
| fp32 ONNX, reranker one pair per run (local, macOS RSS) | 544 MB | too close to the limit |
| **int8 encoders, one pair per run** (local, macOS RSS) | **419 MB** | chosen |
| **int8, on Render staging, during the acceptance run** (Render metrics) | **430 MB** | no OOM; 82 MB headroom |

Cause of the OOM: `rerank.py` passed `batch_size=16` to the ONNX cross-encoder, overriding its
memory-bounded default. One pair per run uses +53 MB instead of +240 MB and is not slower,
because nothing is padded (commit `6184b54`).

## 4. Staging (built and tested; production untouched)

| Piece | Value |
|---|---|
| API | Render Free `scholarai-staging-api` (Frankfurt), branch `generative-ai-final-project`, auto-deploy off |
| Database | Neon Free, PostgreSQL 18.7 + pgvector 0.8.7, Alembic `0002`, KB imported with `scripts/neon_bootstrap.sh` (kb_chunks 4548, kb_pages 223, kb_documents 6, universities 8, catalog rows 4/16/27), 30 MB |
| Files | private bucket `scholarai-staging` (separate from production's `scholarai-private`) |
| Web | Vercel preview for the branch, environment variables scoped to that branch only, protected by Vercel Deployment Protection |
| Acceptance | `scripts/acceptance_2_0.py` with real WebGPU generation through `ml/webllm_bridge.py`; results in `docs/deployment/acceptance/staging-webgpu-2026-12-06.json` |

## 5. Free-tier limits and the 30-day assessment (to 5 January 2027)

Read from the providers' pages on 6 December 2026:

| Provider | Free limit that matters | What happens at the limit | Expected use |
|---|---|---|---|
| Render Free | 512 MB, 0.1 CPU; sleeps after 15 idle min (~1 min to wake); **750 instance-hours per workspace per month**, shared | All free services in the workspace are **suspended until the next month** | The workspace has 6 free services (4 unrelated projects). ScholarAI sleeps when idle; the daily keep-alive adds ~8 h/month. Staging is suspended after cutover. |
| Supabase Free | 500 MB database, 1 GB files, 5 GB egress; **paused after ~7 days of low activity** | Project paused (owner restores it in the dashboard, kept for 1 year) | `.github/workflows/keepalive.yml` makes one database-backed `/api/ready` request a day |
| Vercel Hobby | 1M function invocations, 4 active-CPU hours, 100 GB transfer per month | Feature unavailable until the 30-day window passes (not billed) | Generation runs in the browser; the proxy only forwards short requests |
| Hugging Face | Public storage "best-effort"; no per-repo limit | — | ~1.8 GB of public model files; downloads go to the visitor's browser |
| Neon Free (staging only) | 1 GB/project, 100 CU-hours/month, no inactivity pause | compute suspended until next period; no deletion | Staging only |

Assessment: the stack can stay up through 5 January 2027 **at no cost** with these limits, but
uninterrupted availability **cannot be guaranteed**:

* Render may restart or briefly suspend free services; the first request after 15 idle minutes waits
  about 36 s (one measurement on 16 December 2026; 138 s before the start-up fix). The UI waits,
  retries and shows the seconds waited.
* If the other free services in the same Render workspace use most of the 750 hours, Render would
  suspend all of them, including ScholarAI, until 1 January (and again in January). The owner can
  check usage on the Render dashboard → Billing → Free usage.
* Supabase pausing is mitigated by the keep-alive, which itself depends on GitHub's scheduler.
* In-browser generation requires WebGPU with 16-bit shaders (current Chrome/Edge on desktop, Chrome
  on Android, Safari on iOS/macOS 26) and ~1 GB of free storage. Other devices still get
  retrieval, citations, catalogue, eligibility and Lab views, and an explicit message instead of an
  answer.
* Local fallback for the live demo: `docs/academic/live-demo-guide.md` (runs entirely on the
  laptop, including the MLX models).

## 6. Production cutover (executed 6 December 2026 with the owner's approval)

See [cutover-2.0.md](cutover-2.0.md) for the exact checklist, backup and rollback commands.
