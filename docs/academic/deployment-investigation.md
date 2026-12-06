# Zero-cost online deployment — investigation

Goal: host ScholarAI 2.0 (Next.js web, FastAPI API, PostgreSQL + pgvector, bge-small embedder,
MiniLM cross-encoder, Qwen2.5-1.5B + QLoRA adapter) online at no cost, without touching the existing
production site (`https://scholarai-indol.vercel.app`, built from `main`) and without exposing the
student's laptop to the internet. Provider facts below were read from the providers' own pages on
**2026-12-06**; they change often and must be re-checked before any action.

## 1. Provider limits (official documentation)

| Option | What the official page states | Consequence for ScholarAI 2.0 |
|---|---|---|
| Hugging Face Spaces — Docker / Gradio on CPU Basic | CPU Basic is 2 vCPU, 16 GB RAM, 50 GB non-persistent disk, no hourly cost — **but "creating a Space that runs on compute (Gradio or Docker) requires a paid plan"** (PRO for personal accounts); free Spaces sleep when unused (`huggingface.co/docs/hub/spaces-overview`) | Not zero-cost for the full stack: needs HF PRO. Excluded without the student's explicit approval of a paid plan. |
| Hugging Face Spaces — ZeroGPU (Gradio only) | Free personal accounts in good standing (verified e-mail, account older than 30 days) can host up to 2 ZeroGPU Spaces; ZeroGPU works only with the Gradio SDK and PyTorch; daily GPU quota is charged to the *visitor*: 2 min unauthenticated, 5 min free account (`huggingface.co/docs/hub/spaces-zerogpu`) | Could host **only the model** (fused base + adapter, PyTorch/transformers instead of MLX). The API, database and retrieval models still need another host, and a few minutes of GPU per visitor per day limits a public demo. |
| Render — Free web service | 512 MB RAM, 0.1 CPU ([Render compute plans](https://render.com/docs/compute-plans)); spins down after 15 min without traffic; ephemeral filesystem; free Postgres expires after 30 days (`render.com/docs/free`) | The cached Qwen weight artifact by itself is larger than this allowance. Render Free remains a candidate only for a smaller API separated from inference. The current production API already uses this tier for the v1 app. |
| Oracle Cloud — Always Free | Ampere A1 (Arm): 1 500 OCPU-hours and 9 000 GB-hours per month, equivalent to 2 OCPUs and 12 GB for Always Free tenancies; idle instances (95th-percentile CPU, network and memory < 20 % over 7 days) may be reclaimed ([OCI Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [identity verification FAQ](https://www.oracle.com/cloud/free/faq/)) | A candidate based on specifications. Actual regional capacity, ARM dependencies, service reliability and end-to-end latency are unverified. Oracle requires credit/debit card identity verification and may place a temporary hold. |

## 2. Observed limits and portable export

On the Apple M2 (8 GiB), the base plus adapter are loaded by a single loopback MLX server.
Independent E7d decoding averaged 4.96 s base and 3.85 s adapted; a full browser request
with retrieval, reranking and generation took 14.576 s. These are local measurements.
They do not estimate CPU-only Linux throughput. The local browser and grader shared the
same model process while the evaluation was running.

The installed `mlx-lm 0.32.2` can fuse the selected adapter into a dequantized
Hugging Face model. Its built-in GGUF exporter supports Llama, Mistral and Mixtral, so Qwen2
requires a separate converter. After the evaluation processes release the model and memory,
run the following in a work directory with enough space for the intermediate FP16/BF16 weights
and the exported file. Use a known, pinned release of [llama.cpp](https://github.com/ggml-org/llama.cpp)
and its documented Python conversion requirements.

```bash
# Run from the repository root with an empty export destination.
HF_HUB_OFFLINE=1 ml/.venv/bin/mlx_lm.fuse \
  --model mlx-community/Qwen2.5-1.5B-Instruct-4bit \
  --adapter-path "$LLM_FINETUNED_ADAPTER" --dequantize --save-path "$FUSED_DIR"
python "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" "$FUSED_DIR" --outfile "$OUT_F16" --outtype f16
"$LLAMA_CPP_DIR/build/bin/llama-quantize" "$OUT_F16" "$OUT_Q4" Q4_K_M
```

Compare the original base, original adapted, fused F16 and Q4 variants on the same saved
prompts and labels. Record cold-start time, peak RSS, input/output tokens, wall latency,
structured output, citation and grounding checks. Use the same prompt template and decoding
limits. The CPU candidate must demonstrate a difference from the base caused by its learned
adapter and pass paired inference before staging. Do not publish a model repository or upload
these artifacts before the owner chooses a destination.

### Export and parity results (6 Dec 2026, Apple M2)

`ml/export_gguf.sh` ran the commands above with llama.cpp b12977 (converter commit 1579b02).
Outputs are outside the repository (`~/dev/scholarai-gguf/`, not committed); sizes, SHA-256 and
per-step `/usr/bin/time -l` records are in `apps/api/eval/results/gguf/export_manifest.json`.
Fuse peaked at 5.18 GB RSS; conversion took 16 s; quantization 23 s (peak 1.69 GB).
F16 is 3.09 GB, Q4_K_M 0.99 GB. `ml/gguf_parity.py` ran the first 12 E7d independent prompts
through MLX base, MLX + adapter and each GGUF in `llama-server` (greedy, same template and
limits; MLX and GGUF phases run separately to stay within 8 GB):

| Variant | Ready | RSS | Identical to MLX + adapter | Same citations | Task success | Citation F1 | Mean latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| F16, Metal | 3.27 s | 3.2 GB | 11/12 | 12/12 | 2/12 | 0.556 | 5 866 ms |
| Q4_K_M, Metal | 1.68 s | 1.2–1.8 GB | 1/12 | 9/12 | 3/12 | 0.556 | 4 045 ms |
| Q4_K_M, CPU only (4 threads) | 1.37 s | 2.2–2.8 GB | 0/12 | 7/12 | 2/12 | 0.306 | 8 391 ms |

The F16 export reproduces the adapter (and never matched the base outputs), so the fusion and
conversion are correct. Q4_K_M on Metal kept the scored quality. **CPU-only Q4_K_M lowered
citation F1 from 0.56 to 0.31** on these 12 prompts and took ≈ 8.4 s per answer on an M2 CPU;
an Arm server CPU was not measured. Twelve prompts are a smoke test, not an evaluation: a CPU
deployment would need its own E8-style run before release. Because E8 selected the **base**
model as the default, a CPU deployment could also serve a base-model GGUF; that file was not
exported or measured.

## 3. Deployment and acceptance boundaries

- **Local academic deployment:** Apple Silicon MLX, loopback PostgreSQL and locally cached
  model weights through the [demo guide](live-demo-guide.md).
- **Staging candidate:** OCI A1 home region, separate PostgreSQL database and object storage,
  a private inference port, and public HTTPS only through an authenticated reverse proxy.
  Pin API, web, converter and model revisions. Validate Linux ARM package resolution,
  Tesseract, pgvector schema and document workflows on the candidate itself. Test with
  synthetic users, monitor CPU and memory during worst-case prompts and check provider limits.
- **Public production:** requires staging acceptance and owner approval before a cutover.
  Keep research controls private, verify user isolation and storage access, and account for the
  load and inactivity policies. [Vercel Hobby](https://vercel.com/docs/plans/hobby) limits use to
  personal non-commercial projects. [Supabase Free](https://supabase.com/pricing) pauses idle
  projects and limits DB/storage. This remains a reliability limitation for a public product.

No new infrastructure was activated. The only external dependency for the local demo is
optional fresh public-data API access. Provider-side provisioning and billing are outside
the verified local rehearsal.

## 4. Feasibility conclusion (6 Dec 2026)

- **Zero-cost public hosting of the full 2.0 stack: not achieved.** Hugging Face compute Spaces
  need a paid plan, ZeroGPU covers only a Gradio model endpoint with per-visitor minutes, and
  Render Free (512 MB) cannot hold the model. Oracle Always Free A1 (≈ 2 OCPU / 12 GB) is the only
  candidate large enough on paper; it requires the owner's card-verified Oracle account, and
  the Linux/Arm stack, CPU latency and CPU-quantized quality have not been staged or accepted.
- **Cost incurred: $0.** No provider account, instance, model repository or paid plan was
  created; nothing was uploaded.
- **Existing production (`https://scholarai-indol.vercel.app`, from `main`) is unchanged.**
- **Recommended path:** academic demonstration on the local stack; optional OCI A1 staging only
  after the owner creates the account and approves it, followed by an E8-style evaluation on the
  staged CPU model before any public cutover.
