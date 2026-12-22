# Final submission checklist — due 27 December 2026, demo 29–30 December 2026

Items marked [x] have recorded evidence. Items marked *(owner)* are the student's to do. The
student owns the submission and every production approval.

## Package

Build the folder, ZIP and checksums from a clean checkout of the release commit:

```bash
apps/api/.venv/bin/python scripts/build_submission.py      # → ~/ScholarAI-final-submission/
```

It writes `ScholarAI-2.0-<commit>/` (sections 01–08 plus `INDEX.md` and `SHA256SUMS.txt`),
`ScholarAI-2.0-<commit>.zip` and `ScholarAI-2.0-<commit>.zip.sha256`. The report PDF is rendered
from `docs/academic/technical-report.md`; the source ZIP is `git archive` of the commit.

## Required deliverables (specification p. 1)

| Deliverable | Location in the package |
|---|---|
| Complete source code | `01-source/ScholarAI-source-<commit>.zip`; repository https://github.com/faresfadly1/ScholarAI |
| README with setup instructions | `07-documentation/README.md`, `07-documentation/live-demo-guide.md` |
| Technical report (5–8 pages) | `02-technical-report/ScholarAI-2.0-Technical-Report.pdf` |
| Evaluation results | `03-evaluation/` (`evaluation-report.md`, `results/` JSON/CSV, `tables.md`, charts) |
| Fine-tuning code and artifacts | `04-fine-tuning/` (report, config, run `20261205-214928`, `scholarai-checkpoint-500.zip`, `MODELS.md` with pinned Hugging Face revisions) |
| Application demo instructions | `07-documentation/live-demo-guide.md` (minute-by-minute 20-minute script, public site and local fallback) |

Also included: architecture diagrams (`05-architecture/`), database documentation
(`06-database/schema.md`), compliance matrix and testing report (`07-documentation/`), deployment,
backup and rollback runbooks and acceptance evidence (`08-deployment/`).

## Repository and CI

- [x] Work on `generative-ai-final-project`; merged into `main` (merge commit, no force push) after the owner approved the cutover.
- [x] No secrets in the tree or history (20 secret values and key patterns searched: 0 hits; `testing-report-2.0.md` §6).
- [x] README links every document above.
- [x] Release: pull request merged into `main` with a merge commit, all checks green, tag `v2.0.0` (`docs/deployment/cutover-2.0.md`); fix release `v2.0.1` (account emails, PR #3, `testing-report-2.0.md` §9); fix release `v2.0.2` (CV-vs-scholarship analysis score, PR #5, §10); release `v2.0.3` (accurate extraction, evidence-aware Fit Score, mobile layout, PR #7, §11); release `v2.1.0` (scholarship discovery with verified official data, independent accuracy test, PR #17, §13).

## Results integrity

- [x] Every mandatory experiment (E1–E8) has a result file in `apps/api/eval/results/` and is reported in the technical report.
- [x] Limitations reported as measured: base-model repetition, small fine-tuning gain, free-tier capacity.

## Demo readiness

- [x] Public staging: real base and fine-tuned answers in a WebGPU browser; mobile and no-WebGPU paths checked.
- [x] Local fallback rehearsed earlier: real fine-tuned answer and Lab health (`./scripts/academic-demo.sh`).
- [ ] *(owner)* Run the 20-minute script twice; practise the viva questions in `student-study-guide.md`.
- [ ] *(owner)* On demo day: warm up the public site and cache both models at T-30 min; keep the local stack ready.
- [ ] *(owner)* Laptop charged; other heavy applications closed.
- [ ] *(owner)* Submit the ZIP (and its `.sha256`) through the course channel before 27 Dec 2026.
