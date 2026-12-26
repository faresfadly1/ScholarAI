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
| Cold start after 17 idle minutes | API asleep → first `/health` 200 after **138.5 s**; the next `/api/ready` through Vercel 1.3 s. The web client waits up to ~3 min (4 × 45 s) on sign-in/registration and the proxy allows 300 s, so the wake-up is covered (superseded on 16 December: see §12); the first RAG request then loads the encoders (≈ 12 s) |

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


## 11. Version 2.0.3: accurate extraction, evidence-aware Fit Score, mobile layout (7 December 2026)

**Scope (PR #7, merge commit `fb15918`).** Requirement extraction from several official sources
(web pages and PDFs) with exact citations; completed vs in-progress degrees and conditional graduation;
official certificates kept apart from self-reported language levels (a CV saying "C1" is not an IELTS
or TOEFL certificate); a Fit Score computed only from decided evidence, with coverage, a possible range
and the published formula on the page; mobile layouts from 320 to 1920 px. No migration. The GenAI
components (retrieval, RAG, prompts, fine-tuned model, evaluation results) are unchanged by this release.

**Fit Score rules.** Only requirements decided as Met / Not met, plus document readiness, are scored.
Coverage = decided ÷ applicable. Unknown evidence is never scored as a failure: it widens the range
(open items counted at 0 and at 100). The score is shown as *provisional* while coverage is below 100%,
and as *insufficient evidence* (no number) only when nothing is decided. Weights are unchanged
(academic 25, research 20, technical 20, language 15, experience 10, documents 10). A verified
deterministic eligibility decision is never overridden by a language model.

### 11.1 Accuracy

| Evaluation | Blind run (first run, before fixes) | After general fixes (in-sample) |
|---|---|---|
| 56 hand-labelled cases (8 synthetic CVs × 7 texts, 232 requirement labels, 77 CV facts; `apps/api/eval/labelled_cases/`) | status 77.2%, eligibility 75.0%, Fit Score 78.6%, CV extraction 92.2%, requirement recall 93.1%, precision 100% | 100% on every metric; 0 false critical gaps, 0 false "not eligible", 0 open requirements decided as Not met |
| 7 official sources, live fetch (`apps/api/eval/real_sources/`) | requirement precision 97.4%, recall 100%, metadata 92.9% | requirement precision / recall 100% (38/38), documents 20/20, citations 84/84 exact, metadata 14/14, page type 7/7 |
| Scoring maths re-implemented independently | 100% | 100% (56/56) |

The 100% figures are measured on the cases that revealed the defects; the blind-run column is the
honest estimate for unseen texts. Every fix was a general rule (listed in the two READMEs); 12 labels were
corrected as annotator errors, each with its reason in `cases.json`. CI requires every labelled-case
metric to stay at 100% and every safety count at 0.

**Owner's real CV (private).** The owner's CV was checked locally against the seven official sources,
and every decision was compared by hand with the CV. The CV was not committed, uploaded to an external
AI provider or kept as a fixture, and the temporary copies were deleted. Only aggregate results are
recorded: 3 provisional scores (each with a range and coverage), 1 complete score, 3 "insufficient
evidence", 2 sources with a mandatory requirement genuinely Not met. No qualification was invented and
no weight was changed.

### 11.2 Staging (commit `f2c2c34`, Render staging + Neon, Vercel preview behind a temporary protection bypass)

| Check | Result |
|---|---|
| Acceptance (`scripts/acceptance_2_0.py`, `docs/deployment/acceptance/staging-2.0.3-2026-12-07.json`) | **53/53**, including the base model and the fine-tuned model answering on WebGPU |
| Real analysis flow (synthetic CV, 7 official sources, deployed decisions vs local engine) | **16/16** |
| Responsive sweep (4 browser configurations × public pages, signed-in pages, provisional Fit Score with an overlap check) | **12/12** |
| SSRF probe (8 internal or unsafe URLs submitted as scholarship sources) | **8/8 refused** |
| Account e-mails with a real inbox (auth and e-mail code unchanged since `bece973`) | **38/38** |
| Synthetic staging accounts | 10 deleted; staging Render service suspended afterwards |

### 11.3 Production (after approval; `fb15918`, Render deploy `dep-dcb93vnlk1mc73cp3ohg`, rollback target `dep-dcat7nu7bikc73dmlhf0` not needed)

| Check | Result |
|---|---|
| Acceptance (`docs/deployment/acceptance/production-2.0.3-2026-12-07.json`) | **53/53**: auth, CSRF, upload, scholarships, analysis, export, both synthetic accounts deleted; base model answered with citations (116 s) and fine-tuned model answered (94 s) on WebGPU in the browser |
| Real analysis flow on production | **16/16**: deployed decisions and Fit Scores equal to the local engine for every source; numerical provisional scores with range and coverage (e.g. 77.1, range 54–84, coverage 67%); Chevening's refusal of automated readers explained to the user, nothing invented |
| Responsive sweep (`docs/deployment/acceptance/production-responsive-2.0.3-2026-12-07.txt`) | **12/12**: 4 configurations × public pages, signed-in pages and the provisional Fit Score with the overlap check. In the first run three signed-in sweeps exceeded the 10-minute test timeout (about 7 s per page on the free tier, no layout failure); rerun per configuration with a 60-minute timeout, all passed. Every throwaway account deleted (checked: its session returns 401) |
| SSRF probe | **8/8 refused** |
| Account e-mails with a real inbox (`docs/deployment/acceptance/production-email-e2e-2.0.3-2026-12-07.txt`) | **36/36**: verification, resend cooldown, superseded and single-use links, no enumeration, reset revokes both sessions, rate limit; test account and inbox deleted |
| CI | PR #7: 11/11 checks green; `main` at `fb15918`: CI green |

### 11.4 Mobile layout

Fixed: Fit Score category rows overlapped at 320–375 px; chart axis labels collided at small widths;
padding of the chart note, open-requirements list and sources panel; dashboard and analysis counters
showed "00" (now plain numbers); the dashboard banner now counts Critical and High items as
"high-priority items". Overflow is never hidden globally: the sweep fails if `<html>` or
`<body>` has `overflow-x: hidden`, and only tables and code blocks scroll inside their own container.
The overlap check measures the rendered text, not the grid cell, and failed on the old CSS.

**Emulation, not real devices.** All mobile results come from Playwright device emulation (Chromium
and WebKit, iPhone 13 and Pixel 7 profiles). Emulation reproduces layout, not every mobile-browser
quirk; no physical phone was used.

### 11.5 Limitations

- Accuracy after fixes is in-sample; the blind-run figures are the estimate for unseen texts.
- Some official sites (e.g. Chevening) refuse automated readers from cloud IPs; the user is asked to paste
  the requirements or upload the official PDF instead.
- Residence history, "related field" and declarations are left to a human (Manual review).
- With only a CV, sources whose requirements are mostly documents or nominations give "insufficient
  evidence" rather than a number, by design.
- Generation on the free stack runs in the user's browser (WebGPU); an answer takes about 1.5–2 minutes
  on the test machine.
- Scanned CVs without a text layer are not supported.

## 12. Start-up fix after v2.0.3 (16 December 2026, PR #14)

**Problem.** Signing in after the API had slept took almost two minutes, and some visitors left before
the login was sent: the API log showed readiness checks arriving after a wake-up but no login.

**Cause.** The API image contained no Python bytecode, so every start compiled about 1,700 modules
again, in three separate processes, on 0.1 CPU.

**Fix.** The image is compiled at build time, the demo-account check runs one query before loading the
document pipeline, and the sign-in page waits up to 330 s and shows the seconds waited. No model,
prompt, retrieval, scoring or database change.

| Measured on the public site | Before (12 Dec) | After (16 Dec) |
|---|---|---|
| API start-up, from the first migration log line to ready | 108 s | 26 s |
| Sign-in on a sleeping API, from the click to the dashboard | 109 s | 28 s |

Each value is one measurement with the shared demo account in a desktop browser. After the fix the page
had been open for 9 s before the click, and opening it already wakes the API, so the whole wake-up took
about 36 s. CI now fails if the image compiles any application module at start-up (0 found). The full
acceptance run of §11 was not repeated after this change.

## 13. Version 2.1.0: scholarship discovery with verified official data (22 December 2026)

**Scope (PR #17, merge commit `55ff7dd`).** "Add a scholarship" opens a search over real scholarships
from official sources, with filters, sorting and pages; a result can be saved to the tracker or added to
the account, where the existing extraction, CV analysis and Fit Score run on it. Import by URL, PDF, Word
and pasted text is unchanged. Migration `0003` only adds the `discovery_*` tables. The GenAI components
(corpus, retrieval, RAG, prompts, fine-tuned model, evaluation sets and results) and the Fit Score weights
are unchanged. Rules and data files: [`docs/discovery.md`](../discovery.md).

### 13.1 Data (all last verified 22 December 2026)

| Source | Scholarships |
|---|---|
| Official provider and university pages, read by hand (Chevening, Stipendium Hungaricum, Türkiye Bursları, Global Korea Scholarship, DAAD and others) | 45 |
| Erasmus Mundus Catalogue (European Commission, EACEA) and each programme's own site | 191 |
| EURAXESS calls for students | 5 |
| **Total** | **241** |

What could not be verified is shown as "Unknown" or "Not available": the funding class is known for 140 of
241 (93 full, 47 partial), the deadline for 144, the university list for 105 and eligibility text for 160.
Nine catalogue programmes whose own page says there is no scholarship for the coming intake were left out,
with the quote. The status is computed on the day of the search, so a past deadline is always "Closed".

### 13.2 Accuracy on independent cases

19 official pages and 15 fictional CVs in three sets (98 pairs) were labelled by hand and committed before
the program first read them (`apps/api/eval/independent_catalog/`). They were not used to build the engine.

| Metric | Blind run | After general fixes (in-sample) |
|---|---|---|
| CV facts read correctly | 70/74 (94.6%) | – |
| Requirements turned into a rule | 50/72 (69.4%) | 69/72 (95.8%); found or shown as "to check" 72/72 |
| Requirement decisions equal to the label | 188/368 (51.1%) | 317/368 (86.1%) |
| Eligibility outcome equal to the label | 60/98 (61.2%) | 88/98 (89.8%) |
| Fit Score equal to the label | – | 67/98 (68.4%) |
| False "eligible" / false "not eligible" | 4 / 5 | 0 / 0 |
| Citations that are exact excerpts; Fit Score arithmetic | 100% | 100% |

The blind column is the estimate for a new page. The fixes are general rules found on these same cases, so
the second column is not an estimate for new pages. The older 56-case set stays at 100% (§11.1).

### 13.3 Staging (commit `9711910`, Render staging + Neon)

The saved Vercel token had expired, so the web app was a production build of the same commit on the test
machine, served over HTTPS against the real staging API, database, storage and e-mail service. The Vercel
build of the commit passed in the pull request.

| Check | Result |
|---|---|
| Acceptance (`scripts/acceptance_2_0.py` with `scripts/acceptance_discovery.py`, `docs/deployment/acceptance/staging-2.1.0-2026-12-22.json`) | **93/94**, including search, filters, add, tracker, analysis and both models on WebGPU. The one miss is the HSTS header, which Vercel adds and the local HTTPS front does not |
| 28 scholarships chosen at random (seed fixed) and added | 27 read; 1 official site (Global Korea Scholarship) did not answer in time and the page says so |
| Automatic refresh | completed in 5 min 21 s: 17 records verified again, 1 unreadable, 2 skipped; a second call is "not due"; a call from another origin is refused |
| Account e-mails with a real inbox | **36/36** |
| Responsive sweep (4 browser configurations) | **16/16** |
| API memory and start-up | peak 373 MB of 512 MB; 27 s from the first migration log line to ready |

### 13.4 Production

Merge `55ff7dd`, Render deploy `dep-dcl6m0ks728c73a6l9lg`, web built by Vercel from the same commit.

| Check | Result |
|---|---|
| Existing data | row counts of all 39 tables equal to the backup taken before the release; 241 scholarships loaded |
| Acceptance (`docs/deployment/acceptance/production-2.1.0-2026-12-22.json`) | **94/94**: accounts, isolation, search and every filter, add, tracker, extraction, analysis, What-If, comparison, export, deletion, retrieval and both models (base 152 s, fine-tuned 123 s including loading the model) |
| No expired scholarship shown as open; private and local addresses as sources | none; all refused |
| Account e-mails with a real inbox (`docs/deployment/acceptance/production-email-e2e-2.1.0-2026-12-22.txt`) | 33/34 in the first run; the rate-limit check met the script's own earlier request and passed when repeated after a clean minute. Two expired-link checks need database access and ran on staging only |
| Responsive sweep (`docs/deployment/acceptance/production-responsive-2.1.0-2026-12-22.txt`) | **16/16**: 4 configurations × public pages, signed-in pages, Fit Score card and filter sheet, 10 widths from 320 to 1920 px |
| Automatic refresh, started by the daily GitHub workflow | completed in 5 min 17 s: 17 records verified again, 1 unreadable, 2 skipped; both lists read; nothing changed |
| Afterwards | every synthetic account of the run deleted; the 39 earlier tables again equal to the backup; peak API memory 355 MB of 512 MB |
| CI | PR #17: 12/12 checks green; `main` at `55ff7dd`: green |

### 13.5 Found and fixed before the release

- Sites with both IPv6 and IPv4 addresses failed on the free API host, which has no IPv6 route. The reader
  now tries IPv4 first and then every validated address. Found by the staging acceptance run.
- A sentence that no rule can read is listed as "to check" instead of being left out, and blocks "eligible".
- The Assistant page was wider than the screen at 320 px.
- Known vulnerabilities in dependencies were patched (`npm audit`: 0). One Pillow advisory remains; it
  concerns `ImageMath`, which the application does not use.

### 13.6 Limitations

- The catalogue holds selected sources, not every scholarship. The official page decides.
- On new pages about half of the single requirement decisions differ from a human label, mostly because they
  stay open. The labels come from one annotator and the CVs are fictional.
- Complete partner lists were read for 73 of the 191 Erasmus Mundus programmes; the catalogue site limits
  automated reading, so the others show "Not available".
- DAAD's sites have been offline since 17 December 2026; its entries are "Unknown".
- Some official sites refuse or do not answer cloud servers; the student is asked to paste the text or upload
  the PDF.
- Mobile results come from emulation (Chromium and WebKit), not from physical phones.

## 14. Audit before submission (26 December 2026, no code change in the application)

| Check | Result |
|---|---|
| Installation from the submitted source ZIP in an empty folder (API, ML, web) | worked; 229 API tests, 26 web tests and 3 script tests passed; web build and Alembic check passed |
| Rebuild of the knowledge base from the six source files | 6 documents, 223 pages or sections, 210 meaningful; 1,754 semantic chunks with the ONNX encoder (1,774 with PyTorch) |
| Reported metrics recomputed from the raw result files | 265 retrieval values: 0 differences; end-to-end, prompt and fine-tuning tables: equal |
| Acceptance test on the public site without the language model (`docs/deployment/acceptance/production-2.1.0-2026-12-26.json`) | **89/89** |
| Account e-mails with a temporary inbox (`production-email-2.1.0-2026-12-26.txt`) | **13/13** |
| Responsive sweep on the public site (`production-responsive-2.1.0-2026-12-26.txt`) | **14/14** in Chrome (desktop and Android emulation); WebKit not repeated (last passed on 22 December) |
| Assistant and Lab with both models on WebGPU | 42 answers recorded in `demo-evidence/`; 15 correct and complete, see the notes there |

Since 20 December a scheduled job in the production database (`pg_cron` and `pg_net`, every five minutes) requests the health
page of the API, so the free server does not fall asleep. On 26 December the last 72 stored replies were all HTTP 200.

Corrected in the documentation:

- McNemar p-values for E5/E6 now use only the 50 answerable cases (0.021 and 0.064). Before, they included the 6 unanswerable
  cases. No conclusion changed.
- The few-shot example of the advanced prompt can leak its invented values into answers (6 of 56 in E4). This was not reported.
- LoRA alpha, epochs and the revision of the base weights were added to the fine-tuning report.
- Four source PDFs did not open because the publisher's website is closed from 23 December to 4 January. `source-documents.md` gives
  archive links with the same checksums and the current official documents, and the submission package contains the files.
- The demo guide sent the first presenter to the wrong page for the 241 scholarships. The new steps were tested on the site.
- The setup guide pinned the model revision in the download command. The model server then did not find the files offline. The
  guide now has the commands that we tested, also for the two retrieval models.

Final checks on the same day:

| Check | Result |
|---|---|
| Local version with outside internet blocked (3 questions, Lab comparison) | started in 8 s, no contact with other servers; 2 of 3 answers correct (GPA rule with page 13, refusal to predict), the eligibility answer left out the stipend; in the Lab the fine-tuned answer was correct |
| Local version from empty model cache: downloads without an account, adapter from the submission ZIP | worked after the correction above; same checksums as before |
| Both browser models in a new Chrome profile, public site | downloaded without an account and answered (first answer 121 s including the download) |
| One answer that cites PDF, database and API | found and repeated once with the same result; 1 of 12 wordings (13 attempts), see `demo-evidence/` section 0 |

The last two model checks used a new profile and an empty cache on the same Mac, not a second physical laptop.

Known limits seen again: the base model often repeats itself on WebGPU and then returns no valid JSON, and answers to long
questions with several parts are unreliable with both models. The rule check, the citation check and the number check run on
every answer, but they do not find every mistake.
