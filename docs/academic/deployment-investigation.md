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
adapter and pass paired inference before staging. The export and parity measurements remain
unverified. Do not publish a model repository or upload these artifacts before the owner chooses a destination.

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
