"""Compare only matched section and semantic questions from E7 and E7b outputs."""

import json
from collections import Counter

from app.genai.evaluation import RESULTS, _summarize_sft


def key(row):
    return row["variant"], row["family"], row["fact_id"], row["question"]


def main():
    paths = {
        "section": RESULTS / "e7_base_vs_finetuned_rescored.json",
        "semantic": RESULTS / "e7b_context_mismatch_semantic_rescored.json",
    }
    cases = {name: json.loads(path.read_text())["cases"] for name, path in paths.items()}
    counts = {name: Counter(key(row) for row in rows) for name, rows in cases.items()}
    pairs = {
        k for k, count in counts["section"].items() if count == 1 and counts["semantic"][k] == 1
    }
    summary = {}
    for name, rows in cases.items():
        for variant in ("base", "finetuned"):
            selected = [row for row in rows if key(row) in pairs and row["variant"] == variant]
            summary[f"{name}|{variant}"] = _summarize_sft(selected)
    output = {
        "arm_files": {name: path.name for name, path in paths.items()},
        "match": "unique identical question, fact ID and family; paired within model",
        "unmatched_or_ambiguous": {name: len(rows) - len(pairs) for name, rows in cases.items()},
        "summary": summary,
    }
    (RESULTS / "paired_context_study.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
