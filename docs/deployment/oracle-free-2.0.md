> **Superseded (6 Dec 2026).** Not used: Oracle asks for a payment card for identity
> verification, which the project's zero-cost rules exclude. The deployment that was built and
> tested is [free-webgpu-2.0.md](free-webgpu-2.0.md) (Vercel + Render Free + Hugging Face +
> generation in the visitor's browser). This file is kept as a record of the investigation.

# ScholarAI 2.0 public deployment at $0 — Oracle Cloud Always Free + existing Vercel/Supabase

Goal: the complete 2.0 application at the existing URL `https://scholarai-indol.vercel.app`,
running without the owner's Mac, with existing accounts and files preserved.

## 1. Architecture and why

```
browser ──HTTPS──▶ Vercel Hobby (Next.js, same project and URL; /api proxy, 300 s limit)
                       │  HTTPS + shared proxy secret
                       ▼
        Oracle Always Free VM — Ampere A1, 2 OCPU / 12 GB, Ubuntu 24.04 aarch64
        ┌───────────────────────────────────────────────────────────────────────────┐
        │ Caddy (TLS, rejects calls without the proxy secret)                       │
        │ FastAPI 2.0 + CPU PyTorch: bge-small / e5-small embeddings, MiniLM rerank │
        │ llama.cpp b12977 ×2: base Q8_0  |  checkpoint-500 fused Q8_0              │
        └───────────────────────────────────────────────────────────────────────────┘
                       │
                       ▼
        Supabase Free (existing project): PostgreSQL + pgvector, private file bucket
```

Why these choices (official documentation, read 6 Dec 2026):

| Option | Fact | Verdict |
|---|---|---|
| Oracle Always Free A1 | "1,500 OCPU hours and 9,000 GB hours per month … equivalent to 2 OCPUs and 12 GB of memory"; 200 GB block storage; 10 TB/month egress | Only free host with enough memory for two models + encoders |
| Hugging Face Spaces | "Gradio and Docker Spaces run on compute and require a paid plan to create" (free accounts: ZeroGPU Gradio only, 5 GPU-min/day per visitor) | Not free for this stack |
| Render Free | 512 MB RAM, 0.1 CPU, sleeps after 15 min | Cannot hold the model (stays as rollback API) |
| Google Cloud Run | 180,000 free vCPU-seconds a month, "aggregated across projects by billing account"; usage beyond it is billed | Risk of charges; not used |
| Vercel Hobby | functions: 300 s default and maximum with Fluid compute; 4.5 MB request bodies | Keeps the URL; proxy `maxDuration` raised to 300 s |

Idle reclamation: Oracle may reclaim an Always Free A1 instance only if, over 7 days, CPU (95th
percentile), network **and** memory utilisation are all below 20 %. The two resident models use
well above 20 % of 12 GB, so the VM is not idle by that rule.

### Model serving on CPU — measured before deployment

`ml/export_gguf_q8.sh` produces two Q8_0 GGUF files from the same 4-bit weights used in every
evaluation. CPU-only parity, 12 E7d prompts, 2 threads on an Apple M2 (`eval/results/gguf/`):

| Variant | Citation F1 | Same cited ids as MLX | Identical text | Mean latency |
|---|---:|---:|---:|---:|
| MLX base / MLX + adapter (reference) | 0.256 / 0.556 | — | — | 5.2 / 4.5 s |
| Q8_0 base, CPU 2 threads | 0.264 | 11/12 (vs base) | 2/12 | 15.9 s |
| **Q8_0 fine-tuned, CPU 2 threads** | **0.639** | 10/12 (vs adapter) | 7/12 | 12.9 s |
| Q4_K_M fine-tuned, CPU 4 threads (rejected) | 0.306 | 7/12 | 0/12 | 8.4 s |

Q8_0 keeps the fine-tuned behaviour on CPU; Q4_K_M did not. Ampere cores are slower than M2
performance cores, so expect higher latency on the VM; it is measured during staging.

### Local rehearsal of this topology (6 Dec 2026)

Scratch PostgreSQL migrated exactly as production will be (v1 schema 0001 + demo data →
0002 → knowledge-base import), two CPU llama.cpp servers (2 threads each), API with
`LLM_BACKEND=llamacpp`, the production web build, and `scripts/acceptance_2_0.py` through the
web proxy: **all functional, security and AI checks passed** (base answer 15.8 s, fine-tuned
21.3 s, Lab base-vs-fine-tuned comparison 34.3 s, abstention 2.1 s, RAG inspector 7.7 s;
`acceptance/local-cloud-rehearsal-2026-12-06.json`). The users table was unchanged by the
migration and import.

## 2. What the owner must create (Claude cannot create accounts or enter card details)

1. **Oracle Cloud account** — <https://signup.cloud.oracle.com>.
   - Account type: *Free Tier*. Use your own name, e-mail and phone.
   - **Home region**: treat it as permanent. Choose an EU region near the Supabase database
     (eu-central-1, Frankfurt), e.g. *Germany Central (Frankfurt)*; if A1 capacity is
     unavailable there, *Netherlands Northwest (Amsterdam)* is the next closest.
   - Oracle asks for a card for identity verification. Enter it yourself. **Do not** click
     *Upgrade to Pay As You Go*; nothing in this plan needs it.
2. **SSH key on your Mac** (so Claude can run the setup from your Mac; nothing on the Mac is
   exposed):
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/scholarai_oci -C scholarai-oci
   ```
3. **Create the VM** — Console → Compute → Instances → *Create instance*:
   - Name `scholarai-2`; Image: *Canonical Ubuntu 24.04* (aarch64 build).
   - Shape: *Ampere* → `VM.Standard.A1.Flex`, **2 OCPUs, 12 GB memory** (shows "Always Free-eligible").
   - Networking: create a new VCN with a **public subnet**, *Assign a public IPv4 address* = yes.
   - SSH keys: *Paste public key* → contents of `~/.ssh/scholarai_oci.pub`.
   - Boot volume: 100 GB (Always Free covers 200 GB in total).
   - If you see "Out of capacity", retry later or pick another availability domain.
4. **Open HTTPS** — Networking → Virtual cloud networks → your VCN → the public subnet's
   *Default Security List* → *Add Ingress Rules*: source `0.0.0.0/0`, TCP, destination ports
   `80` and `443` (two rules). Port 22 is already open; optionally restrict its source to your
   own IP address.
5. **Supabase** (existing ScholarAI project) → Storage → *New bucket* `scholarai-staging`,
   **private**. It isolates staging uploads from production files.
6. **Vercel** (existing project) → Settings:
   - *Functions* → confirm **Fluid compute** is enabled (needed for the 300 s limit).
   - *Deployment Protection* → *Protection Bypass for Automation* → generate a secret (used
     only to run the acceptance script against the preview deployment).
7. Send Claude: the VM's public IPv4 address. Keep secrets out of chat; Section 3 says where
   they go.

## 3. Staging (production untouched)

Claude runs these from your Mac over SSH (`ssh -i ~/.ssh/scholarai_oci ubuntu@<IP>`):

1. `infra/oracle/bootstrap.sh` on the VM (Docker, firewall, repository, hourly ready check).
2. Copy the two model files and verify SHA-256 against `eval/results/gguf/export_manifest_q8.json`:
   `scp ~/dev/scholarai-gguf/*Q8_0.gguf ubuntu@<IP>:/opt/scholarai/models/`.
3. `vm.env` on the VM (`chmod 600`), from `vm.env.example`, in **staging** form:
   - `API_DOMAIN=<ip-with-dashes>.sslip.io`
   - `DATABASE_URL=postgresql://scholarai:<random>@db:5432/scholarai` and `STAGING_DB_PASSWORD`
   - `S3_BUCKET=scholarai-staging`; other S3 values, `GEMINI_API_KEY`, `RESEND_API_KEY` as on Render
   - a **new random** `INTERNAL_PROXY_SECRET` and `JWT_SECRET` (staging must not share
     production secrets).
   You paste the Render-copied values yourself (`nano vm.env` over SSH); Claude fills only the
   generated values and never prints the file.
4. `docker compose --env-file vm.env --profile staging up -d --build` (first build compiles
   llama.cpp and installs CPU PyTorch: expect 15–30 min).
5. Load the reference data into the staging database:
   `infra/oracle/kb_export.sh` (Mac) → `ssh … 'cd /opt/scholarai/app/infra/oracle && docker compose exec -T db psql -U scholarai scholarai' < scholarai-kb-data.sql`.
6. Vercel → Settings → Environment Variables, **Preview** scope, branch
   `generative-ai-final-project`: `API_INTERNAL_URL=https://<API_DOMAIN>`,
   `INTERNAL_PROXY_SECRET=<staging secret>`, `TRUSTED_CLIENT_IP_HEADER=x-vercel-forwarded-for`,
   `NEXT_PUBLIC_FREE_DEPLOYMENT_MODE=true`; redeploy the branch's preview.
7. Acceptance through the preview URL:
   `VERCEL_AUTOMATION_BYPASS_SECRET=… apps/api/.venv/bin/python scripts/acceptance_2_0.py <preview-url> --out docs/deployment/acceptance/staging-<date>.json`,
   plus a browser walkthrough on desktop and 390 px mobile, and VM memory/latency under load
   (`docker stats`, two concurrent assistant questions).

**Staging passes** only if every required check passes, no response exceeds 240 s, the VM
stays under 11 GB in use, and the browser walkthrough has no blocking defect.

## 4. Production cutover (only after staging passes and the owner approves)

1. **Backup** the production database from your Mac:
   `pg_dump "<supabase URL>" -Fc -f ~/Documents/scholarai-prod-<date>.dump` (stays on your Mac).
2. On the VM, switch `vm.env` to production values copied from Render: Supabase
   `DATABASE_URL`, `S3_BUCKET=scholarai-private`, Render's `JWT_SECRET` (existing sessions stay
   valid) and Render's `INTERNAL_PROXY_SECRET` (already set in Vercel Production). Then
   `docker compose --env-file vm.env up -d` (no staging profile). On start the API runs
   `alembic upgrade head` — migration 0002 **only creates new tables**; no existing table,
   account or file is modified.
3. Import the reference data into production: `psql "<supabase URL>" -v ON_ERROR_STOP=1 -f scholarai-kb-data.sql`.
4. Vercel → Production environment: `API_INTERNAL_URL=https://<API_DOMAIN>` (other variables unchanged).
5. Merge `generative-ai-final-project` into `main` (owner's explicit approval). Vercel builds
   the production deployment with the new value; Render also redeploys from `main` and stays
   as a standby API (its migration step is then a no-op).
6. Acceptance against `https://scholarai-indol.vercel.app` with the script, an existing-account
   login check (your own account), the demo, and a browser walkthrough on desktop and mobile.
   Public deployment is complete only when these pass.

## 5. Rollback

Vercel → Deployments → previous production deployment → *Instant Rollback*, and set
`API_INTERNAL_URL` back to the Render URL. The database keeps the additive 0002 tables, which
v1 code ignores. Do not restart an old Render image built before the merge: its migration step
does not know revision 0002 and would stop the service; Render redeployed from the merged
`main` does.

## 6. Limits that remain

- One VM, two CPU cores: answers take tens of seconds and requests queue (one generation per
  model at a time). It suits a course demonstration and light public use, not heavy traffic.
- `sslip.io` resolves the API host name; if that public DNS service fails, Vercel cannot reach
  the API until it recovers (a domain you own would remove this dependency).
- Free tiers can change. Supabase Free pauses after 7 inactive days (the hourly ready check
  prevents this); Oracle may still reclaim capacity under its terms.
- Model files and the knowledge-base export are copied only to your VM; nothing is uploaded to
  a model hub.
