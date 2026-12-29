"""Score the assistant on the labelled questions: python -m eval.assistant_v3.evaluate [dev|test|all]

A case passes only if the behaviour, every required fact, every forbidden fact, the cited source and
the answer language are right. Dates are fixed to the labelling day, so a later run is comparable.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

from app.assistant.engine import compose
from app.db.session import SessionLocal
from app.genai.profiles import eligibility_profile

HERE = Path(__file__).parent
TODAY = date(2026, 12, 29)
KINDS = {"answer": {"facts", "passages"}, "list": {"list"}, "clarify": {"clarify"},
         "abstain": {"none"}, "refuse": {"refuse"}}  # fmt: skip


def score(case: dict, out: dict) -> list[str]:
    wrong = []
    text = out["text"]
    cited = " ".join(s["key"] for s in out["sources"])
    if out["kind"] not in KINDS[case["behaviour"]]:
        wrong.append(f"behaviour {out['kind']}")
    if out["lang"] != case["lang"]:
        wrong.append(f"language {out['lang']}")
    body = text + " " + " ".join(s["quote"] for s in out["sources"])
    wrong += [f"missing {p}" for p in case["must"] if not re.search(p, body)]
    wrong += [f"forbidden {p}" for p in case["must_not"] if re.search(p, text, re.I)]
    if case["cite"] and not re.search(case["cite"], cited):
        wrong.append(f"citation {cited[:80] or 'none'}")
    if case["cite_not"] and re.search(case["cite_not"], cited):
        wrong.append("cites the wrong degree")
    return wrong


def run(split: str) -> list[dict]:
    name = "unseen2.json" if split == "unseen2" else "cases.json"
    cases = json.loads((HERE / name).read_text())
    rows = []
    with SessionLocal() as db:
        for case in cases:
            if split not in ("all", case["split"]):
                continue
            context = None
            if case.get("context_question"):
                context = compose(db, case["context_question"], today=TODAY)["context"]
            profile = eligibility_profile(case["profile"]) if case.get("profile") else None
            out = compose(db, case["question"], profile=profile, context=context, today=TODAY)
            rows.append({"id": case["id"], "split": case["split"], "lang": case["lang"],
                         "behaviour": case["behaviour"], "question": case["question"],
                         "wrong": score(case, out), "ms": out["ms"], "kind": out["kind"],
                         "text": out["text"], "cites": [s["key"] for s in out["sources"]]})  # fmt: skip
    return rows


def main():
    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    rows = run(split)
    show_all = "-v" in sys.argv
    for r in rows:
        if r["wrong"] or show_all:
            print(
                f"\n{'FAIL' if r['wrong'] else 'ok'} {r['id']} {r['question']}\n  {r['wrong']}\n  {r['text'][:900]}"
            )
    good = sum(not r["wrong"] for r in rows)
    ms = sorted(r["ms"] for r in rows)
    print(
        f"\n{split}: {good}/{len(rows)} correct; median {ms[len(ms) // 2]} ms, slowest {ms[-1]} ms"
    )
    for lang in ("en", "ar", "tr"):
        own = [r for r in rows if r["lang"] == lang]
        if own:
            print(f"  {lang}: {sum(not r['wrong'] for r in own)}/{len(own)}")
    if "--save" in sys.argv:
        name = sys.argv[sys.argv.index("--save") + 1]
        (HERE / name).write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
