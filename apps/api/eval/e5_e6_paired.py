"""Paired per-case comparison of the E5/E6 arms (reads the committed result file only).

    cd apps/api && uv run python eval/e5_e6_paired.py > eval/results/e5_e6_paired.md
"""

import collections
import json
from math import comb
from pathlib import Path

RES = Path(__file__).resolve().parent / "results"
ARMS = ["basic_rag", "advanced_rag|base_model", "advanced_rag|finetuned_model"]


def mcnemar(b, c):
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2**n) if n else 1.0


def main():
    d = json.loads((RES / "e5_e6_basic_vs_advanced_rag_end_to_end.json").read_text())
    rows = collections.defaultdict(dict)
    for r in d["cases"]:
        rows[r["id"]][r["config"]] = r
    print(f"# E5/E6 paired comparison\n\nSource: e5_e6_basic_vs_advanced_rag_end_to_end.json (ran_at {d['ran_at']}), n = {len(rows)}\n")
    for a, b in [(ARMS[0], ARMS[1]), (ARMS[1], ARMS[2]), (ARMS[0], ARMS[2])]:
        for key in ("correct", "behavior_ok"):
            only_a = sorted(i for i, v in rows.items() if v[a].get(key) == 1 and v[b].get(key) != 1)
            only_b = sorted(i for i, v in rows.items() if v[b].get(key) == 1 and v[a].get(key) != 1)
            print(f"## `{a}` vs `{b}` — {key}\n")
            print(f"* only `{a}`: {len(only_a)} {only_a}")
            print(f"* only `{b}`: {len(only_b)} {only_b}")
            print(f"* exact McNemar p = {mcnemar(len(only_a), len(only_b)):.4f}\n")
    print("## Fine-tuned losses against the advanced base arm (answer excerpts)\n")
    print("| case | type | base answer (start) | fine-tuned answer (start) |\n|---|---|---|---|")
    for i, v in sorted(rows.items()):
        b, f = v[ARMS[1]], v[ARMS[2]]
        if b.get("correct") == 1 and f.get("correct") == 0:
            clip = lambda s: (s or "")[:150].replace("|", "/").replace("\n", " ")  # noqa: E731
            print(f"| {i} | {f['type']} | {clip(b.get('answer') or b['raw_output'])} | {clip(f.get('answer') or f['raw_output'])} |")


if __name__ == "__main__":
    main()
