# ScholarAI 2.0 — final testing report (6 December 2026)

Every row below was executed; nothing is marked as passed without a recorded run. Staging = the
public free stack (Vercel preview of `generative-ai-final-project` → Render Free API → Neon
PostgreSQL/pgvector, private S3 bucket, models from Hugging Face). Production = 
https://scholarai-indol.vercel.app/ (Vercel Hobby → Render Free → Supabase Free, private bucket),
after the owner-approved cutover on 6 December 2026 (§8).

## 1. Automated test suites

| Suite | Where | Result |
|---|---|---|
| Backend pytest (6 files: `test_config.py`, `test_engine.py`, `test_flows.py`, `test_genai.py`, `test_proxy_identity.py`, `test_security_and_quality.py`) | CI `api` job and locally | 82 passed |
| Backend lint/format, Alembic `upgrade head` + `check` | CI `api` job | passed |
| Web unit tests (Vitest) + script tests (node:test) | CI `web` job | 13 + 3 passed |
| Web lint, format, production build | CI `web` job | passed |
| End-to-end (Playwright, local stack: upload real PDFs → analysis → simulation; seeded demo dashboard → compare → evidence → printable report) | CI `e2e` job | 2 passed |
| Docker images (API, web) and runtime connection; Docker Compose config | CI `docker-images`, `compose-config` | passed |
| Vercel preview build | Vercel check | passed |

CI is green on every job for the branch head (see `gh run list --branch generative-ai-final-project`).

## 2. Deployment acceptance on staging (`scripts/acceptance_2_0.py`)

Run through the public web origin, the same path as a browser. AI generation is real: each
generation request the API returns is executed by WebLLM on WebGPU in Chrome (Apple M2) through
`ml/webllm_bridge.py`, using the published Hugging Face models.

**41/41 required checks passed** (`docs/deployment/acceptance/staging-webgpu-2026-12-06.json`):
API readiness through the proxy; 8 pages; CSP `frame-ancestors 'none'`; HSTS; 5 unauthenticated
requests refused (401/403); registration; Secure + HttpOnly session cookie; logout; login; session
restore; CSRF wrong-token rejection; verified catalogue (4 programmes); opportunity watch;
scholarship detail with quoted requirements; deterministic eligibility; tracker; Frankfurter and
ROR/OpenAlex external APIs; Lab health, documents, evaluation results, fine-tuning view; RAG
inspector (hybrid retrieval + rerank + CRAG); **base model answer with citation**; **fine-tuned
model answer with citation**; out-of-scope question abstains (no admission prediction); **Lab live
comparison base vs fine-tuned**; assistant history persisted.

Extended privacy and capacity set (added to the same script, run without generation): **48/48**,
adding profile read/update persisted; private PDF upload; owner detail; download through a signed
private link returning identical bytes; a second account gets 404 for the first account's document
(read, download, delete) and sees none of its tracker; account data export; document deletion
(then 404); six simultaneous RAG requests all 200; both synthetic accounts deleted (then 401).

**Final combined run: 53/53** (`docs/deployment/acceptance/staging-webgpu-final-2026-12-06.json`,
13:48–13:57 UTC, after the rollback rehearsal): all of the above in one run, with real generation
by both models (base 123 s and fine-tuned 97 s per answer including the model switch in the
browser; Lab live comparison 218 s), six parallel RAG requests all 200 (slowest 53 s). API memory
peak during the run 361 MB of 512 MB.

## 3. Browser walkthrough of the staging UI

Headed Chromium with WebGPU (desktop 1366 px), headless Chromium with WebGPU disabled, and a
390 × 844 mobile viewport with touch (Android user agent):

| Check | Desktop (WebGPU) | No WebGPU | Mobile 390 px |
|---|---|---|---|
| Home, register → onboarding | pass | pass | pass |
| Dashboard, Discover, Scholarships, Tracker, Documents, Profile, AI Lab render (HTTP 200) | pass | pass | pass |
| No horizontal overflow | pass | pass | pass (0 px) |
| Consent gate before any model download | pass | pass | pass |
| Fine-tuned model selectable | pass | — | — |
| Real answer in the UI | pass — fine-tuned, "HUF 43,700" cited to S2 p. 6, "Structured output valid · 1 valid citations · No unmatched numbers", generated on device at 14 tokens/s, 21 s with the model already cached | — | — |
| Unsupported device explained (retrieval/evidence/eligibility still offered) | — | pass | pass |
| Console errors from the application | none | none | none |

The only console messages were Vercel's preview-only feedback toolbar script being blocked by the
application's Content Security Policy (expected; production deployments do not inject it).

Remote Playwright (`apps/web/playwright.remote.config.ts`) ran the CI end-to-end specs against
staging: the application flow (upload three real PDFs to the private bucket → evidence analysis →
simulation) **passed**. The seeded-demo spec cannot run on deployed sites by design: deployed
environments give the shared demo account a random, unknown password (it passes in CI, where the
demo password is configured).

## 4. AI components on the deployed stack

| Component | Result |
|---|---|
| Base model export (validation pack, 20 cases) | 11/20 (MLX reference 10/20) |
| Fine-tuned export (validation pack) | 10/20 (MLX reference 10/20) |
| Published files | anonymous download, every SHA-256 identical |
| int8 encoders vs PyTorch, frozen retrieval test (30) | precision 0.327 = 0.327, hit 0.833 = 0.833, recall 0.650 = 0.650, MRR 0.650 vs 0.648, nDCG@5 0.571 vs 0.570 |
| fp32 ONNX vs PyTorch | identical top-5 retrieval and rerank order on 30/30 |
| Base model in staging | answers cited; **repeats text until the 600-token cap** (finish_reason `length`, ~45–49 s); the server marks such output `json_valid: false`, `grounded: false` and flags unsupported numbers |
| Fine-tuned model in staging | answers cited, ends normally (`stop`); generation 15 s through the bridge, 21 s for a full UI answer |

## 5. Capacity, memory, restarts

| Measure | Result |
|---|---|
| API memory, Render metrics (limit 512 MB) | idle 217 MB; acceptance peak 430 MB; six parallel requests 458 MB; no OOM since the fix (two OOM kills before it) |
| Six simultaneous RAG requests | all 200; slowest 49 s (requests queue on 0.1 CPU) |
| Rollback (Render, staging) | previous deploy live in 156 s and forward again in 171 s, healthy both times (`/health`, `/ready` 200) |
| Backup and restore | staging dump + private files restored into a temporary database: 39/39 tables, identical row counts |
| Restart (Render) | no observed downtime; data persisted (login and tracker item after restart); first RAG request after restart 11.7 s (encoders load) |
| Cold start after 17 idle minutes | API asleep → first `/health` 200 after **138.5 s**; the next `/api/ready` through Vercel 1.3 s. The web client waits up to ~3 min (4 × 45 s) on sign-in/registration and the proxy allows 300 s, so the wake-up is covered; the first RAG request then loads the encoders (≈ 12 s) |

## 6. Security and privacy

| Check | Result |
|---|---|
| Secret values (20, including production credentials read in memory) searched in the whole git history and working tree | 0 occurrences |
| Pattern scan (OpenAI/HF/GitHub/AWS key formats) | 0 |
| Staging vs production data | separate database (Neon vs Supabase), separate bucket (`scholarai-staging` vs `scholarai-private`), separate secrets; production untouched |
| Browser-generated text | accepted only for server-issued SHA-256 keys; re-verified; runtime details displayed, never trusted |
| Model library integrity | pinned URL + SRI hash checked by WebLLM |
| Student data to AI providers | none: generation runs on the visitor's device |

## 7. Not tested / limits of this report

* Real phones and Safari (iOS/macOS 26) were not available; mobile was emulated in Chromium.
* Email delivery was not configured in 2.0.0; it was added in 2.0.1 (section 9).
* Vercel's instant rollback could not be rehearsed (preview deployments cannot be promoted on Hobby).

## 8. Production (after the approved cutover, 6 December 2026)

| Check | Result |
|---|---|
| Backup before any change | database (28 tables, 212 rows) and 5 private files with SHA-256; restored into a temporary database with identical row counts |
| Database preparation | Alembic 0001 → 0002 (additive), knowledge base imported: universities 8, catalogue 4/16/27, documents 6, chunks 4548, pages 223; existing data unchanged (5 users, 5 documents); database 34.6 MB of 500 MB |
| Release | PR #1 merged (merge commit `e3bd218`); Render deploy `dep-dcamvnu7bikc73d2egcg` live; Vercel production `dpl_vD17zvNh11w42SfyLRsy73fRordW` |
| Production acceptance with real generation | **53/53** (`docs/deployment/acceptance/production-webgpu-2026-12-06.json`): base and fine-tuned answers with citations, Lab live comparison, isolation, private documents, export, deletion, six parallel requests (slowest 47 s); both synthetic accounts deleted |
| Production UI, Chromium with WebGPU | register → all pages → fine-tuned answer "HUF 43,700" cited S2 p. 6, generated on the device (99 s including the first model download), no console errors; synthetic account deleted |
| API memory during the run | peak 428 MB of 512 MB |
| Keep-alive from GitHub's runners | run 47660981227: HTTP 200 from production (no dependency on the Mac) |
| CI and Pages on `main` | ScholarAI CI and Deploy GitHub Pages: success on `e3bd218` |

**Incident during the cutover.** The 1.x API runs `alembic upgrade head` whenever it starts
(`apps/api/start-free.sh`). After the additive migration the database was at revision `0002`,
which 1.x does not know, so when the sleeping 1.x instance woke it failed to start. Production was
unavailable from about 14:05 to 14:30 UTC, until 2.0 was deployed. The runbook said 1.x would keep
working; that was wrong. Corrected: the runbook and `cutover_2_0.py rollback` now set
`alembic_version` to `0001` before rolling back to 1.x. Render did not start the auto-deploy for
the merge, so the same commit was deployed through the Render API.

**Defect found by the production UI check and fixed:** in browser mode the answer footer and the
Lab named the local MLX model (`mlx-community/Qwen2.5-1.5B-Instruct-4bit`) instead of the WebLLM
build that ran. The label now names the published repository (`faresfadly/…-q4f16_1-MLC`); a
regression test covers it.

## 9. Version 2.0.1: password-reset and verification emails (6 December 2026)

**Defect.** In production, "Forgot password" answered success but sent nothing. The Render service
had no email provider, and Render Free blocks SMTP ports. Log at 15:13 UTC: the request returned
200 and no email was sent.

**Fix.** Account emails go through the Brevo HTTPS API (Free plan: 300 emails/day, no card). The
API key is restricted to *Transactional email* only. The sender is the verified ScholarAI Gmail
address, which Brevo sends from `brevosend.com` with the display name "ScholarAI". The token
design, enumeration protection and failure recording are described in `docs/deployment/render.md`
§4 and `apps/api/app/services/mail.py`. No database migration.

| Check | Result |
|---|---|
| Automated | 94 API tests (11 new in `tests/test_mail.py`); web format, ESLint, `tsc`, Vitest 13 |
| Brevo connectivity (local, real API) | 201 with message id; delivered to Gmail **Inbox** (not spam) |
| Staging, disposable mail.tm inbox (`docs/deployment/acceptance/staging-email-e2e-2026-12-06.txt`) | **38/38**: verification on registration (delivered in about 4 s), resend cooldown (429), resent link revokes the first, single use; identical answer for unknown and known addresses; reset delivered; tampered, made-up, malformed (422), superseded and expired links rejected; no second email inside the 60 s cooldown; the reset revokes both sessions, the old password fails and the new one works; reused link rejected; rate limit 3/min per client; account and inbox deleted |
| Staging, Gmail plus-address, real UI (Vercel preview of the fix branch) | email in Gmail Inbox; the tracked button link opens `/verify-email`, the page removes the token from the address bar and verifies the address; a reused link shows "invalid or has expired" with *Resend verification email*; the reset link opens the new-password form without the token in the address bar; reset through the API with the emailed token, then old session 401, old password 401, new password 200; a spent link shows *Request a new reset link* |
| Operational visibility | `audit_logs`: `email.verify.sent` / `email.reset.sent` with Brevo's message id; logs: `email_delivery` events; scan of the logs found no `token=` and no email address; `/ready` reports `"email_provider": "brevo"` |

**Production (release approved 6 December 2026).** PR #3 merged (merge commit `6074d53`, CI
12/12). `BREVO_API_KEY`, `MAIL_FROM_EMAIL` and `MAIL_FROM_NAME` were set on the production Render
service and the commit deployed through the Render API. The rollback target was the previous live
deploy `dep-dcanepojo6nc73c0ksh0` (`f04e27b`); it was not needed. The production domain serves
`6074d53` and `/api/ready` reports `"email_provider": "brevo"`. Tag `v2.0.1`.

| Check (production, through `https://scholarai-indol.vercel.app`) | Result |
|---|---|
| Disposable mail.tm inbox (`docs/deployment/acceptance/production-email-e2e-2026-12-06.txt`) | **36/36**: the staging set without the expired-link checks, which need a database change; emails arrive in about 4 s; account and inbox deleted |
| Gmail plus-address and real UI | verification email in Inbox, link to the production site, the page removes the token from the address bar, "Email verified"; reset email in Inbox, the form opens without the token in the address bar; reset with the emailed token, then old session 401, old password 401, new password 200; account deleted |
| Rate limit | a reset request within a minute of 4 others from the same client got 429 and succeeded after the window |
| Regression (`scripts/acceptance_2_0.py --skip-ai`, `docs/deployment/acceptance/production-2.0.1-2026-12-06.json`) | **48/48** functional, isolation, privacy and RAG checks; both synthetic accounts deleted. On-device generation was not re-run: 2.0.1 does not change AI code, and the 53/53 run with generation is in section 8 |
| Logs | `email_delivery` events with provider `brevo`; no `token=` and no email address in the logs |

**Known limitation.** Brevo Free rewrites links in the HTML part for click tracking (a
`sendibt2.com` redirect). The redirect keeps the `#token` fragment, so links work, and the
plain-text part has the direct link. Tracking cannot be switched off on the free plan; the tested
`X-Mailin-Track*` headers had no effect. The token stays single use, valid 1 hour and useless
without setting a new password on the site.

## 10. Version 2.0.2: CV-vs-scholarship analysis

**Defect.** Analysing a CV against a scholarship returned a Fit Score near 0. In production, a
realistic CV (Bachelor of Science in Computer Science, GPA 3.4 / 4.0, IELTS 7.0) scored **7.8** against a
typical master's scholarship and was wrongly flagged "Eligibility issue detected"; writing the
degree as "B.Sc." made the score 0.

**Causes.**

1. **Field of study:** the parser kept the institution and dates, so exact matching failed.
2. **Degree:** "B.Sc.", "BEng", "B.S." and "B.A." were not recognised as a bachelor's degree.
3. **GPA scale:** "on a 4.0 scale" was not read, so the GPA was never compared.
4. **Unused evidence:** IELTS/TOEFL in a CV, and the profile's GPA, degree, field and English score, were never used.
5. **Scoring:** criteria needing human review, and the overlap of mandatory qualitative criteria, counted as 0%.

**Fix (PR #5).**

- The parsers trim the field name, accept the bachelor spellings and the scale phrase, and read named IELTS/TOEFL scores in CVs.
- Profile values fill only facts that no document supplies.
- A listed field inside a longer name matches; "or a related field" mismatches go to review instead of failing.
- Mandatory qualitative criteria keep their overlap score, and their status stays UNCERTAIN.
- Criteria that need human review stay listed as "Review:" gaps but are left out of the Fit Score.
- Eligibility rules are otherwise unchanged. No migration.

| Check | Result |
|---|---|
| Automated | 15 new regression tests (`tests/test_analysis_scoring.py`), all failing before the fix; API suite 109 passed; ruff clean; CI 12/12 |
| Staging, real flow (PDF CV upload, scholarship, analysis) | score **50.0**, field, degree, GPA and language SATISFIED, "Manual review required" |
| Production after release (`docs/deployment/acceptance/production-analysis-e2e-2026-12-07.txt`) | before **7.8** with a false eligibility issue; after **50.0**, same criteria SATISFIED; remaining gaps are genuine (letters, transcript, statement of purpose, experience/research wording); account deleted |
| Regression (`scripts/acceptance_2_0.py --skip-ai`, `docs/deployment/acceptance/production-2.0.2-2026-12-07.json`) | **48/48**; both synthetic accounts deleted. On-device generation needs the WebGPU browser bridge and was not re-run: 2.0.2 does not change AI code |

**Release.** PR #5 merged (merge commit `7900dda`) and deployed to the production Render service
through the Render API; rollback target `dep-dcarg08u01pc73e6obhg` (`6074d53`) was not needed. Tag
`v2.0.2`. Analyses created before the release keep their stored result until rerun.

**Not verified.** With AI extraction enabled in Settings, Gemini extracts the requirements; that
path was not part of this check.

