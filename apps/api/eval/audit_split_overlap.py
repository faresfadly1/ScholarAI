"""Check question, answer, evidence, and fact overlap against train and validation."""

import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

EVAL = Path(__file__).resolve().parent
ML = EVAL.parents[2] / "ml"


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.findall(r"\w+", value))


def examples(directory, split):
    inputs = directory / f"{split}.jsonl"
    metadata = directory / f"{split}.meta.jsonl"
    rows = []
    for input_line, meta_line in zip(
        inputs.read_text().splitlines(), metadata.read_text().splitlines(), strict=True
    ):
        messages = json.loads(input_line)["messages"]
        meta = json.loads(meta_line)
        prompt = messages[-2]["content"]
        context, _, question = prompt.rpartition("QUESTION:")
        sources = context.partition("STUDENT PROFILE:")[0]
        rows.append(
            {
                "question": question.strip(),
                "question_normalized": normalize(question),
                "answer": messages[-1]["content"],
                "sources": hashlib.sha256(normalize(sources).encode()).hexdigest(),
                "fact_id": meta.get("fact_id"),
                "family": meta["family"],
            }
        )
    return rows, hashlib.sha256(inputs.read_bytes()).hexdigest()


def compare(query, reference):
    seen = {
        field: {row[field] for row in reference}
        for field in ("question", "question_normalized", "answer", "sources", "fact_id")
    }
    overlaps = []
    for index, row in enumerate(query):
        overlaps.append(
            {
                "position": index,
                "family": row["family"],
                **{field: bool(row[field]) and row[field] in seen[field] for field in seen},
            }
        )
    return {
        "counts": {k: sum(row[k] for row in overlaps) for k in seen},
        "identical_answers_by_family": dict(Counter(r["family"] for r in overlaps if r["answer"])),
        "rows": overlaps,
    }


def main():
    train, train_hash = examples(ML / "data", "train")
    valid, valid_hash = examples(ML / "data", "valid")
    result = {"train_sha256": train_hash, "validation_sha256": valid_hash, "sets": {}}
    for name, directory, split in (
        ("original", ML / "data", "test"),
        ("independent", ML / "data_independent_test", "test"),
        ("semantic", ML / "data_semantic_study", "test"),
        ("validation", ML / "data", "valid"),
    ):
        queries, digest = examples(directory, split)
        result["sets"][name] = {
            "n": len(queries),
            "sha256": digest,
            "train": compare(queries, train),
        }
        if name != "validation":
            result["sets"][name]["validation"] = compare(queries, valid)
    (EVAL / "results" / "split_overlap_audit.json").write_text(json.dumps(result, indent=1) + "\n")
    for name, record in result["sets"].items():
        print(
            name,
            record["n"],
            {k: record[k]["counts"] for k in ("train", "validation") if k in record},
        )


if __name__ == "__main__":
    main()
