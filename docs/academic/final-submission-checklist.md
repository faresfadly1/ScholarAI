# Final submission checklist — due 27 December 2026, demo 29–30 December 2026

Items listed as verified have recorded evidence. The student owns submission and any release approval.

## Repository

- [ ] Branch `generative-ai-final-project` pushed; CI green on the last commit (`gh run list --branch generative-ai-final-project`).
- [x] Work and CI run on `generative-ai-final-project`; production remains on the earlier release.
- [ ] *(owner)* Decide whether to merge into `main` after review (open a PR; do not force-push).
- [ ] No secrets committed: `git grep -nE "(sk-|api_key|SECRET|PASSWORD)=" -- ':!*.example'` returns nothing sensitive.
- [ ] `README.md` "Generative AI final project" section links every document below.

## Required deliverables (specification p. 1)

| Deliverable | Location |
|---|---|
| Complete source code | repository (branch above), or a ZIP from `git archive` |
| README with setup instructions | `README.md`, `docs/academic/live-demo-guide.md` |
| Technical report (5–8 pages) | `docs/academic/technical-report.md` and the 7-page PDF `~/Documents/ScholarAI-final-artifacts/ScholarAI-2.0-Technical-Report.pdf` (SHA-256 `5ccf276a…4937e`, not committed) |
| Evaluation results | `apps/api/eval/results/` (JSON, CSV, `tables.md`, `charts/`), `docs/academic/evaluation-report.md` |
| Fine-tuning code and artifacts | `apps/api/app/genai/sft_dataset.py`, `ml/` (config, scripts, data, `runs/<id>/`, adapter) |
| Application demo instructions | `docs/academic/live-demo-guide.md` |

- [x] PDF rendered and inspected page by page. Regenerate from its Markdown source with `python ml/render_report.py /path/to/report.pdf` using Pandoc and WeasyPrint (7 pages, 6 Dec 2026; the renderer repairs a WeasyPrint 66/pydyf 0.12 trailer defect and validates the file with pypdf).
- [ ] *(owner)* Submit through the course channel the instructor specified, before 27 Dec 2026.
- [x] Selected checkpoint 500 tested and packaged separately as `scholarai-checkpoint-500.zip`.
- [ ] *(owner)* Include the checkpoint archive with the source, report and evaluation evidence.

## Results integrity

- [ ] Every mandatory experimental arm has a complete result file and its findings are included in the report.
- [ ] Every number in the reports appears in `apps/api/eval/results/tables.md` or `ml/runs/<id>/metrics.json`.
- [ ] Charts regenerated after the last evaluation run (`cd ml && uv run python plot_results.py`).

## Demo readiness (rehearse at least twice)

- [x] Local rehearsal verified a real fine-tuned answer and Lab health. Use the demo guide for presentation startup.
- [ ] Run the minute-by-minute script within 20 minutes.
- [ ] Practise the viva questions in `student-study-guide.md`.
- [ ] Offline fallback tested: stop Wi-Fi, confirm stale-cache labels and local generation still work.
- [ ] Laptop charged; other heavy apps closed (8 GB RAM).
