"""Compares saved runs under the same scoring rules:

python -m eval.assistant_upgrade.report cases original-base upgraded-first upgraded-final
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from app.db.session import SessionLocal
from eval.assistant_upgrade.run_upgraded import rate_for
from eval.assistant_upgrade.score import score

HERE = Path(__file__).parent


def load(name: str) -> dict:
    path = HERE / "results" / name
    return json.loads((path if path.exists() else path.with_suffix(".json")).read_text())


def summary(cases: list[dict], outputs: dict, rates: dict) -> dict:
    rows, by = [], defaultdict(list)
    for case in cases:
        row = score(case, outputs[case["id"]], rates[case["id"]])
        rows.append(row)
        by[case["category"]].append(row["correct"])

    def share(key):
        known = [r[key] for r in rows if r[key] is not None]
        return f"{sum(known)}/{len(known)} ({100 * sum(known) / max(1, len(known)):.0f}%)"

    times = sorted(o["wall_ms"] for o in outputs.values())
    return {
        "correct": share("correct"),
        "cites a right source": share("cited_right"),
        "hallucination": share("hallucinated"),
        "abstains when it should": share("abstained_right"),
        "abstains when it should not": share("false_abstention"),
        "repetition": share("repeats"),
        "median time": f"{times[len(times) // 2] / 1000:.2f} s",
        "95th percentile": f"{times[int(len(times) * 0.95)] / 1000:.2f} s",
        **{f"  {k}": f"{sum(v)}/{len(v)}" for k, v in by.items()},
    }


def main():
    questions, names = sys.argv[1], sys.argv[2:]
    cases = json.loads((HERE / f"{questions}.json").read_text())["cases"]
    with SessionLocal() as db:
        rates = {c["id"]: rate_for(db, c["fx"]) for c in cases}
    found = [summary(cases, load(n), rates) for n in names]
    print(f"{'':30}" + "".join(f"{n:>20}" for n in names))
    for key in found[0]:
        print(f"{key:30}" + "".join(f"{f[key]:>20}" for f in found))


if __name__ == "__main__":
    main()
