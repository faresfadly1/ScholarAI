# Final submission checklist — due 27 December 2026, demo 29–30 December 2026

Tick each item only after doing it yourself. Items marked *(owner)* need the student's own account,
decision or hardware and cannot be done by the assistant.

## Repository

- [ ] Branch `generative-ai-final-project` pushed; CI green on the last commit (`gh run list --branch generative-ai-final-project`).
- [ ] `main` untouched; rollback tag `pre-genai-final-project` exists on origin.
- [ ] *(owner)* Decide whether to merge into `main` after review (open a PR; do not force-push).
- [ ] No secrets committed: `git grep -nE "(sk-|api_key|SECRET|PASSWORD)=" -- ':!*.example'` returns nothing sensitive.
- [ ] `README.md` "Generative AI final project" section links every document below.

## Required deliverables (specification p. 1)

| Deliverable | Location |
|---|---|
| Complete source code | repository (branch above), or a ZIP from `git archive` |
| README with setup instructions | `README.md`, `docs/academic/live-demo-guide.md` |
| Technical report (5–8 pages) | `docs/academic/technical-report.md` — export to PDF and check the page count |
| Evaluation results | `apps/api/eval/results/` (JSON, CSV, `tables.md`, `charts/`), `docs/academic/evaluation-report.md` |
| Fine-tuning code and artifacts | `apps/api/app/genai/sft_dataset.py`, `ml/` (config, scripts, data, `runs/<id>/`, adapter) |
| Application demo instructions | `docs/academic/live-demo-guide.md` |

- [ ] *(owner)* Export `technical-report.md` to PDF (e.g. VS Code “Markdown PDF” or Pandoc) and confirm 5–8 pages including the architecture diagram.
- [ ] *(owner)* Submit through the course channel the instructor specified, before 27 Dec 2026.
- [ ] Adapter file `ml/adapters/qwen2.5-1.5b-scholarai-lora/adapters.safetensors` present in the submission (or, *(owner)* uploaded to a Hugging Face model repo and linked — optional, needs the student's HF account).

## Results integrity

- [ ] `grep -rn "TBD-RESULT" docs/` returns nothing.
- [ ] Every number in the reports appears in `apps/api/eval/results/tables.md` or `ml/runs/<id>/metrics.json`.
- [ ] Charts regenerated after the last evaluation run (`cd ml && uv run python plot_results.py`).

## Demo readiness (rehearse at least twice)

- [ ] Follow `live-demo-guide.md` T-60 steps on the presentation laptop; AI Lab → System health all green.
- [ ] Run the minute-by-minute script within 20 minutes.
- [ ] Practise the viva questions in `student-study-guide.md`.
- [ ] Offline fallback tested: stop Wi-Fi, confirm stale-cache labels and local generation still work.
- [ ] Laptop charged; other heavy apps closed (8 GB RAM).
