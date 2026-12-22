# ScholarAI 2.0 production cutover, backup and rollback

Status: **executed 6 December 2026, approved by the owner** (record in §8). Before the cutover,
production was ScholarAI 1.x: Vercel deployment `dpl_6VCDU7riayrsNzDNb9UU7MGpyfWa` and Render deploy
`dep-dc7j030n74is73bclceg`, both `main @ 2470eb2`; these are the rollback targets.

Tools: `scripts/prod_backup.py`, `scripts/cutover_2_0.py`, `scripts/acceptance_2_0.py`. They read
credentials from `~/.config/scholarai/` (0600) and never print secret values.

## 0. Preconditions (met on 6 Dec 2026)

| Gate | Evidence |
|---|---|
| Staging acceptance with real in-browser generation | final combined run 53/53 (`docs/deployment/acceptance/staging-webgpu-final-2026-12-06.json`); earlier 41/41 and 48/48 |
| Memory on the 512 MB instance | peak 430 MB (acceptance), 458 MB (6 parallel requests); no OOM |
| UI on desktop (WebGPU) and 390 px mobile; unsupported-device path | `docs/academic/testing-report-2.0.md` |
| CI on the branch head | all jobs green (api, web, e2e, docker-images, compose-config, Vercel) |
| Backup script rehearsed | staging: dump + 5 files, restored into a temporary database, 39/39 tables with identical row counts |
| Render rollback rehearsed (same API call as `rollback`) | staging: back to the previous deploy (`1b2b86f`) live and healthy in 156 s, forward again (`6184b54`) in 171 s; `/health` and `/ready` 200 both times. The rehearsal caught a wrong endpoint path, now fixed |
| Vercel rollback | not rehearsable on a preview; endpoint and Hobby rule checked in Vercel's documentation |

## 1. Back up production (read-only)

```bash
apps/api/.venv/bin/python scripts/prod_backup.py            # → ~/ScholarAI-backups/<UTC time>/
```

Proceed only if `manifest.json` shows `"restore_check": {"ok": true, ...}`. The backup holds every
row of the application schema and every uploaded file (private, mode 0700/0600, outside iCloud).

## 2. Inspect, then prepare the database (additive)

```bash
apps/api/.venv/bin/python scripts/cutover_2_0.py plan
apps/api/.venv/bin/python scripts/cutover_2_0.py prepare-db --yes
```

`prepare-db` runs Alembic `0001 → 0002` (creates the knowledge-base, catalogue, trace and cache
tables and the pgvector index; it changes no existing table), then imports the same data dump as staging
(`~/dev/scholarai-gguf/scholarai-kb-data.sql`, SHA-256 `0e048e5c…a1426f`) in one transaction.
It refuses to import into non-empty tables.

**Correction (learned during the cutover):** the 1.x API runs `alembic upgrade head` whenever it
starts (`apps/api/start-free.sh`) and fails on the unknown revision `0002`. A sleeping 1.x instance
therefore cannot wake after this step. Run steps 2–4 back to back, or set `alembic_version` to
`0001` if the release has to wait. Expected counts: universities 8, catalog_scholarships
4, catalog_funding 16, catalog_requirements 27, kb_documents 6, kb_chunks 4548, kb_pages 223.
Supabase Free allows 500 MB; staging's whole database is 30 MB.

## 3. Production settings

```bash
apps/api/.venv/bin/python scripts/cutover_2_0.py apply-env --yes [--lab-open true|false]
```

* Render production: `KB_RUNTIME=onnx`, `KB_ONNX_PRECISION=int8`, `LLM_BACKEND=browser`, the two
  pinned `WEBLLM_*` URLs, `LLM_FINETUNED_LABEL`, `HF_HUB_OFFLINE=true`, `MALLOC_ARENA_MAX=2`, and
  `LAB_OPEN_TO_ALL` (**owner's decision**: `true` lets every signed-in user open the AI Lab, as in
  staging and the demo guide; `false` keeps it for admin accounts only).
* Vercel production: adds the missing `INTERNAL_PROXY_SECRET` (same value as Render production).
  Pre-existing finding: production currently runs without it.

The 1.x code ignores these settings.

## 4. Release

1. Open a pull request `generative-ai-final-project → main`; wait for CI; merge with a merge commit
   (no force push, no history rewrite).
2. Render production auto-deploys `main` (Docker build ≈ 3–4 min; migrations already applied).
   Vercel builds the production deployment from `main`. For a few minutes the new web app may talk
   to the old API; AI answers fail with a message during that window, everything else works.
3. The keep-alive workflow starts running daily from `main`.

## 5. Verify (smoke tests)

```bash
apps/api/.venv/bin/python scripts/acceptance_2_0.py https://scholarai-indol.vercel.app \
    --webllm-bridge http://127.0.0.1:8095 --out docs/deployment/acceptance/production-<date>.json
```

Creates two synthetic accounts, exercises every flow including base and fine-tuned generation,
then deletes both accounts. Also: open the site in a WebGPU browser, ask one question with each
model; trigger *Free-tier keep-alive* from GitHub Actions (runs on GitHub's machines, not the Mac).

## 6. After verification

* Suspend the Render staging service (`scholarai-staging-api`) to save free hours; keep Neon
  staging until the course is graded (free, no inactivity pause), then delete it.
* Delete the Vercel *Protection Bypass for Automation* secret and the local copy
  `~/.config/scholarai/vercel_bypass_secret`.
* Tag the release on `main`: `git tag -a v2.0.0 -m "ScholarAI 2.0 final project release"`.

## 7. Rollback (any time)

```bash
apps/api/.venv/bin/python scripts/cutover_2_0.py rollback --yes
```

0. Database: `update alembic_version set version_num = '0001'` (the script does this). Without it
   1.x cannot start (see step 2). The 2.0 tables stay; to return to 2.0 later, `alembic stamp 0002`.
1. Render: rollback to `dep-dc7j030n74is73bclceg` (≈ 3 min; rehearsed on staging).
2. Vercel: production alias back to `dpl_6VCDU7riayrsNzDNb9UU7MGpyfWa` (seconds; no rebuild). On the
   Hobby plan this works only while it is the *immediately previous* production deployment, i.e.
   before anything else is merged into `main`. If Vercel refuses, step 3 alone restores 1.x.
3. Revert the merge on `main` (`git revert -m 1 <merge>`): Render rollbacks leave auto-deploy on,
   so this stops the next push from redeploying 2.0. After a Vercel rollback, production domains
   are no longer assigned automatically; promote the reverted build in Vercel.
4. Database: apart from step 0 nothing to undo; the new tables are unused by 1.x. Full restore from step 1 only if
   data were damaged: `pg_restore --clean --if-exists --no-owner -d "$URL" db.dump` and re-upload
   `storage/` objects.
5. Added environment variables are ignored by 1.x; remove them if desired.

## 8. Execution record (6 December 2026, approved by the owner)

| Step | Result |
|---|---|
| 1 Backup | `~/ScholarAI-backups/20261206T140409Z/` (outside iCloud, 0700): `db.dump` SHA-256 `22c4b734…77913026`, 212 rows, 5 files; restore check ok (28 tables match) |
| 2 Plan, prepare-db | alembic 0002, pgvector 0.8.2, KB counts as expected; user data unchanged |
| 3 apply-env | Render: 9 settings incl. `LAB_OPEN_TO_ALL=true` (owner's choice); Vercel: `INTERNAL_PROXY_SECRET` added |
| 4 Release | PR #1 merged as `e3bd218`; Render auto-deploy did not trigger, deployed through the API (`dep-dcamvnu7bikc73d2egcg`, live in 216 s); Vercel `dpl_vD17zvNh11w42SfyLRsy73fRordW` |
| 5 Verify | production acceptance 53/53; UI check with WebGPU passed; keep-alive run 47660981227 HTTP 200; CI and Pages green on `main` |
| 6 After | Render staging suspended; Vercel bypass secret revoked and the local copy deleted; Neon staging and bucket `scholarai-staging` kept until grading (owner's choice) |
| Incident | production unavailable ≈ 14:05–14:30 UTC between steps 2 and 4 (see the correction in §2) |

Rollback targets after the release: Render `dep-dc7j030n74is73bclceg`; Vercel
`dpl_6VCDU7riayrsNzDNb9UU7MGpyfWa` only while no later production deployment exists (Hobby);
otherwise `git revert -m 1 e3bd218` (and later merges) on `main`.

## 9. Release v2.1.0 (22 December 2026)

| Step | Record |
|---|---|
| Recovery point | tag `recovery/pre-discovery-2026-12-22` (`858a405`); production backup taken before the merge, restored into a temporary database: 39/39 tables match |
| Release | PR #17 merged as `55ff7dd`; Vercel production built from `main`; Render `dep-dcl6m0ks728c73a6l9lg` started through the API |
| Migration `0003` | adds `discovery_scholarships`, `discovery_sources` and `discovery_tracking`; row counts of all 39 existing tables unchanged |
| Rollback | Render `dep-dcgs38on74is73fpqldg` (`c9816e3`) after setting `alembic_version` back to `0002` (the new tables can stay); web: `git revert -m 1 55ff7dd` |
