"""Train/test overlap analysis for the SFT splits (written after the QLoRA run started).

    cd apps/api && uv run python eval/leakage_analysis.py

For every held-out test example (and every E7d independent example) it records:
* exact_question   — identical question text in train
* max_cosine       — highest bge-small cosine similarity to any train question (paraphrase check)
* fact_in_train    — the same catalog fact is the subject of at least one training example
* identical_target — the full target JSON occurs verbatim in train
and assigns one category (first match wins):
  near_duplicate   exact question, or cosine >= 0.92 to a train question about the same fact
  shared_fact      the fact (and therefore the answer string) was trained on with other wording
  shared_template  identical target only because the response is a fixed template (refusals)
  clean            none of the above
Writes eval/results/leakage_analysis.json.
"""

import json
from collections import Counter
from pathlib import Path

import numpy as np

from app.genai.embeddings import get_embedder

ROOT = Path(__file__).resolve().parents[3] / "ml"
OUT = Path(__file__).resolve().parent / "results" / "leakage_analysis.json"
THRESHOLD = 0.92


def load(path: Path, split: str):
    ex = [json.loads(x) for x in (path / f"{split}.jsonl").read_text().splitlines()]
    me = [json.loads(x) for x in (path / f"{split}.meta.jsonl").read_text().splitlines()]
    return ex, me


def question(ex):
    return ex["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip()


def main():
    tr, trm = load(ROOT / "data", "train")
    emb = get_embedder()
    train_q = [question(e) for e in tr]
    train_vecs = np.array(emb.embed_passages(train_q))
    train_targets = {e["messages"][-1]["content"] for e in tr}
    train_facts = Counter(m.get("fact_id") for m in trm)
    report = {"threshold": THRESHOLD, "embedding_model": emb.model_name, "sets": {}}
    for name, path in [
        ("test", ROOT / "data"),
        ("independent_e7d", ROOT / "data_independent_test"),
        ("valid", ROOT / "data"),
    ]:
        ex, me = load(path, "valid" if name == "valid" else "test")
        vecs = np.array(emb.embed_passages([question(e) for e in ex]))
        sims = vecs @ train_vecs.T
        rows = []
        for i, (e, m) in enumerate(zip(ex, me, strict=True)):
            j = int(sims[i].argmax())
            same_fact = trm[j].get("fact_id") == m.get("fact_id")
            row = {
                "index": i,
                "family": m["family"],
                "kind": m["kind"],
                "fact_id": m.get("fact_id"),
                "question": question(e),
                "nearest_train_question": train_q[j],
                "max_cosine": round(float(sims[i, j]), 4),
                "exact_question": question(e).lower() in {q.lower() for q in train_q},
                "fact_in_train": bool(m.get("fact_id")) and train_facts[m.get("fact_id")] > 0,
                "identical_target": e["messages"][-1]["content"] in train_targets,
            }
            if row["exact_question"] or (row["max_cosine"] >= THRESHOLD and same_fact):
                row["category"] = "near_duplicate"
            elif row["fact_in_train"] and m["family"] in {"fact", "conflict"}:
                row["category"] = "shared_fact"
            elif row["identical_target"]:
                row["category"] = "shared_template"
            else:
                row["category"] = "clean"
            rows.append(row)
        report["sets"][name] = {
            "n": len(rows),
            "categories": dict(Counter(r["category"] for r in rows)),
            "by_family": {
                f: dict(Counter(r["category"] for r in rows if r["family"] == f))
                for f in sorted({r["family"] for r in rows})
            },
            "max_cosine_mean": round(float(np.mean([r["max_cosine"] for r in rows])), 4),
            "rows": rows,
        }
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    for name, s in report["sets"].items():
        print(name, s["n"], s["categories"], "mean max-cos", s["max_cosine_mean"])
        for f, c in s["by_family"].items():
            print("   ", f, c)


if __name__ == "__main__":
    main()
