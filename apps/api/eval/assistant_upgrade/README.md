# Assistant upgrade: frozen question set

* `cases.json` (128 questions) was written on 2026-12-29 from the official documents and the
  discovery records, before any upgrade code existed on this branch. `cases.sha256` pins it.
* `score.py` holds the scoring rules. They were committed together with the questions.
* `check_labels.py` proves that each expected value stands on the cited page or record.
* The questions were written by the same developer who built the upgrade. They are frozen and unseen
  by the tuning, but they are not a third-party benchmark.
* Development questions for tuning are kept apart in `eval/assistant_v3`.
