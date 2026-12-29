"""Page retrieval on the frozen questions that have labelled pages (59 of 128).

python -m eval.assistant_upgrade.retrieval

Original: the chunks its pipeline selected (saved with its answers). Upgrade: the distinct pages of
its sentence search, inside the documents of the scholarships it recognised. Labelled pages are
binary relevance. The upgrade takes most of these facts from structured records instead, so this
measures the search component, not the answers.
"""

import json
import math
import sys
from datetime import date
from pathlib import Path

from app.assistant.engine import PROGRAMME_NAMES, QUERY_WORDS, _apply_context, compose, targets_for
from app.assistant.search import english_query, search
from app.assistant.understand import understand
from app.db.session import SessionLocal
from app.discovery import store

HERE = Path(__file__).parent
TODAY = date(2026, 12, 29)


def upgraded(db, case, records) -> list[tuple[str, int]]:
    q = understand(case["question"], records, TODAY)
    if case["after"]:
        _apply_context(q, compose(db, case["after"], today=TODAY)["context"])
    targets, _ = targets_for(db, q, {r["slug"]: r for r in records})
    keys = list(dict.fromkeys(k for t in targets if t.variant for k in t.variant["kb"]))
    words = " ".join(QUERY_WORDS.get(x, "") for x in q.topics)
    plain = PROGRAMME_NAMES.sub("the scholarship", q.folded) if q.lang == "en" else ""
    query = english_query(plain or q.folded, q.lang, words)
    found = search(db, plain or query, query, keys, 8)
    return list(dict.fromkeys((s["key"].split(":", 1)[-1], s["page"]) for s in found))[:5]


def measures(ranked: list[list[bool]], labelled: list[int]) -> dict:
    n = len(ranked)
    hit = sum(any(r) for r in ranked) / n
    recall = sum(sum(r) / min(5, k) for r, k in zip(ranked, labelled, strict=True)) / n
    mrr = sum(next((1 / (i + 1) for i, x in enumerate(r) if x), 0) for r in ranked) / n
    gain = [sum(1 / math.log2(i + 2) for i, x in enumerate(r) if x) for r in ranked]
    best = [sum(1 / math.log2(i + 2) for i in range(min(5, k))) for k in labelled]
    ndcg = sum(g / b for g, b in zip(gain, best, strict=True)) / n
    return {"found in top 5": hit, "Recall@5": min(recall, 1), "MRR": mrr, "nDCG@5": ndcg}


def main():
    cases = [c for c in json.loads((HERE / "cases.json").read_text())["cases"] if c["pages"]]
    old = json.loads((HERE / "results" / "original-base.json").read_text())
    first, second, sizes = [], [], []
    with SessionLocal() as db:
        records = store.rows(db)
        for c in cases:
            pages = {tuple(p) for p in c["pages"]}
            sizes.append(len(pages))
            left, marks = set(pages), []
            for key, start, end in old[c["id"]]["retrieved"][:5]:
                got = {p for p in left if p[0] == key and start <= p[1] <= end}
                marks.append(bool(got))
                left -= got
            first.append(marks)
            second.append([p in pages for p in upgraded(db, c, records)])
            if "-v" in sys.argv and not any(second[-1]):
                print(c["category"], pages)
    print(f"{len(cases)} questions with labelled pages")
    for name, ranked in (("original", first), ("upgraded", second)):
        print(name, {k: round(v, 3) for k, v in measures(ranked, sizes).items()})


if __name__ == "__main__":
    main()
