"""Runs a question set through the upgraded assistant (evidence answers, no language model):

python -m eval.assistant_upgrade.run_upgraded dev|frozen|holdout|final [-v] [--save name]
"""

import json
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.assistant.engine import compose
from app.db.session import SessionLocal
from app.discovery import store
from app.genai import catalog, external
from app.genai.profiles import eligibility_profile, target_level
from app.models.knowledge import CatalogScholarship
from eval.assistant_upgrade.score import numbers, score

HERE = Path(__file__).parent
TODAY = date(2026, 12, 29)
DOCUMENT_OF = {
    "gks-graduate-2026": "gks-g-2026",
    "stipendium-hungaricum-2026-27": "sh-ba-ma-2026-27",
    "stipendium-hungaricum-phd-2026-27": "sh-phd-2026-27",
}


def given(db, answer: dict, fx) -> str:
    """Everything the assistant had: quotes, the cited records and conversions recomputed here."""
    parts = [f"{s['title']} {s['quote']} {s['cycle']}" for s in answer["sources"]]
    slugs = {s["key"].split(":", 1)[1] for s in answer["sources"]}
    parts += [json.dumps(r, default=str) for r in store.rows(db) if r["slug"] in slugs]
    for row in db.scalars(select(CatalogScholarship).where(CatalogScholarship.slug.in_(slugs))):
        parts.append(json.dumps(catalog.serialize_scholarship(db, row, detail=True), default=str))
    text = " ".join(parts)
    if fx:
        rate = rate_for(db, fx)
        text += " ; " + " ; ".join(
            f"{float(n) * rate:.0f} ; {float(n) * rate:.2f}" for n in numbers(text)
        )
    # "[48]" in a record is a list, not a citation, and "752 751" is not 752,751.
    return text.replace("[", "( ").replace("]", " )")


def visible(answer: dict, context: str) -> dict:
    cited = []
    for s in answer["sources"]:
        slug = s["key"].split(":", 1)[1]
        cited.append({"key": DOCUMENT_OF.get(slug, slug)})
    return {
        "text": answer["text"],
        "cited": cited,
        "context": context,
        "abstained": answer["kind"] in ("none", "clarify"),
        "overall": answer.get("overall"),
        "ms": answer["ms"],
        "kind": answer["kind"],
    }  # fmt: skip


def rate_for(db, fx):
    if not fx:
        return None
    return external.fx_rates(db, fx[1], [fx[2]])["data"]["rates"][fx[2]]


def main():
    which, verbose = sys.argv[1], "-v" in sys.argv
    if which == "dev":
        from eval.assistant_upgrade.dev_cases import CASES as cases
    elif which in ("holdout", "final", "last"):
        cases = json.loads((HERE / f"{which}.json").read_text())["cases"]
    else:
        cases = json.loads((HERE / "cases.json").read_text())["cases"]
    outputs, by = {}, defaultdict(list)
    for case in cases:
        with SessionLocal() as db:
            context = None
            if case["after"]:
                context = compose(db, case["after"], today=TODAY)["context"]
            profile = eligibility_profile(case["profile"]) if case["profile"] else None
            started = time.perf_counter()
            answer = compose(
                db, case["question"], profile=profile, target_level=target_level(case["profile"]),
                context=context, today=TODAY,
            )  # fmt: skip
            wall = round((time.perf_counter() - started) * 1000)
            out = visible(answer, given(db, answer, case["fx"]))
            out["wall_ms"] = wall
            result = score(case, out, rate_for(db, case["fx"]))
        outputs[case["id"]] = out
        by[case["category"]].append(result["correct"])
        flags = [k for k in ("hallucinated", "repeats") if result[k]]
        if result["cited_right"] is False:
            flags.append("citation")
        if verbose and (not result["correct"] or flags):
            print(f"\n{case['id']} [{case['category']}] {case['question']}\n  "
                  f"{result['problems']} {flags} {result['invented']}\n  {out['text'][:700]}")  # fmt: skip
    times = sorted(o["wall_ms"] for o in outputs.values())
    print("\n" + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by.items()))
    print(f"{which}: {sum(map(sum, by.values()))}/{len(cases)}; median {times[len(times) // 2]} ms, "
          f"slowest {times[-1]} ms")  # fmt: skip
    if which != "dev" and "--save" in sys.argv:
        name = sys.argv[sys.argv.index("--save") + 1]
        (HERE / "results" / name).write_text(json.dumps(outputs, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
