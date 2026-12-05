"""Recompute duplicate-aware ranking scores from preserved ranked citation records."""

import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

import yaml

from app.genai.evaluation import retrieval_metrics

EVAL = Path(__file__).resolve().parent
RESULTS = EVAL / "results"
PRIMARY = yaml.safe_load((EVAL / "questions.yaml").read_text())["cases"]
INDEPENDENT = yaml.safe_load((EVAL / "retrieval_test.yaml").read_text())["cases"]
SOURCES = {
    source["title"]: source["key"]
    for source in yaml.safe_load((EVAL.parent / "knowledge/sources.yaml").read_text())["documents"]
}
PAGE = re.compile(r"^(.*), (?:p\.|section) (\d+)(?:[–-](\d+))?$")
EXPERIMENTS = (
    "e1_chunking_embeddings",
    "e1_chunking_embeddings_bge_reranker",
    "e2_reranking",
    "e2_reranking_section_strategy",
    "final_retrieval_test",
)


def decode(citation):
    match = PAGE.fullmatch(citation)
    if not match or match[1] not in SOURCES:
        raise ValueError(f"Cannot identify ranked citation: {citation}")
    return {
        "source_key": SOURCES[match[1]],
        "page_start": int(match[2]),
        "page_end": int(match[3] or match[2]),
    }


def main():
    summaries, rows = {}, []
    for name in EXPERIMENTS:
        data = json.loads((RESULTS / f"{name}.json").read_text())
        labels = {c["id"]: c for c in (INDEPENDENT if name.startswith("final") else PRIMARY)}
        revised = defaultdict(list)
        for row in data["cases"]:
            case = labels[row["id"]]
            relevant = case["relevant"]
            if "post_hoc_current_labels" in row["config"] and "2025" not in case["question"]:
                relevant = [item for item in relevant if item["source"] != "gks-g-2025"]
            ranked = [decode(citation) for citation in row["top_citations"]]
            score = retrieval_metrics(ranked, relevant, data["config"]["k"])["ndcg"]
            revised[row["config"]].append(score)
            rows.append(
                {
                    "experiment": name,
                    "id": row["id"],
                    "config": row["config"],
                    "old_ndcg": row["ndcg"],
                    "ndcg": score,
                }
            )
        summaries[name] = {
            config: round(statistics.mean(scores), 4) for config, scores in revised.items()
        }
    output = {
        "definition": "novel relevant page per ranked chunk",
        "summary": summaries,
        "cases": rows,
    }
    (RESULTS / "rescored_ndcg.json").write_text(json.dumps(output, indent=1) + "\n")
    print(json.dumps(summaries["final_retrieval_test"], indent=2))


if __name__ == "__main__":
    main()
