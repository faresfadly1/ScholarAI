"""Okapi BM25 sparse retrieval over knowledge-base chunks.

Implemented directly (≈40 lines) so its behaviour is transparent for the course: tokens keep
exact numeric values such as ``2.64``, ``80%`` and ``43,700`` and acronyms such as ``TOPIK``,
which dense embeddings tend to blur. Indexes are built lazily per (strategy, embedding model)
and cached in memory; ingestion invalidates the cache.
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter
from dataclasses import dataclass

TOKEN = re.compile(r"\d+(?:[.,]\d+)*%?|[a-zA-ZÀ-ÿ]+(?:['’][a-z]+)?")
STOPWORDS = set(
    "a an and are as at be by can do does for from has have how i if in is it its me my of on or "
    "our should so that the their them then there these this to was we were what when where "
    "which who will with would you your".split()
)


def tokenize(text: str) -> list[str]:
    out = []
    for raw in TOKEN.findall(text.lower()):
        token = raw.replace(",", "") if raw[0].isdigit() else raw
        if token in STOPWORDS or len(token) < 2 and not token.isdigit():
            continue
        if token.isalpha() and len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]  # crude plural folding: requirements → requirement
        out.append(token)
    return out


@dataclass
class BM25Index:
    ids: list[str]
    doc_tokens: list[Counter]
    lengths: list[int]
    idf: dict[str, float]
    avgdl: float
    k1: float = 1.5
    b: float = 0.75

    @classmethod
    def build(cls, ids: list[str], texts: list[str], k1=1.5, b=0.75):
        tokens = [Counter(tokenize(t)) for t in texts]
        lengths = [sum(c.values()) for c in tokens]
        df = Counter(term for c in tokens for term in c)
        n = len(texts)
        idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        return cls(ids, tokens, lengths, idf, (sum(lengths) / n) if n else 0, k1, b)

    def search(self, query: str, k: int = 30, allowed: set[str] | None = None):
        terms = tokenize(query)
        scores = []
        for i, counts in enumerate(self.doc_tokens):
            if allowed is not None and self.ids[i] not in allowed:
                continue
            score = 0.0
            for term in terms:
                tf = counts.get(term)
                if not tf:
                    continue
                denom = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avgdl)
                score += self.idf[term] * tf * (self.k1 + 1) / denom
            if score > 0:
                scores.append((self.ids[i], score))
        scores.sort(key=lambda x: -x[1])
        return scores[:k]


_cache: dict[tuple[str, str], BM25Index] = {}
_lock = threading.Lock()


def invalidate_bm25():
    with _lock:
        _cache.clear()


def get_bm25(db, strategy: str, model: str) -> BM25Index:
    from sqlalchemy import select

    from app.models.knowledge import KbChunk

    key = (strategy, model)
    with _lock:
        if key in _cache:
            return _cache[key]
    rows = db.execute(
        select(KbChunk.id, KbChunk.context_header, KbChunk.text).where(
            KbChunk.strategy == strategy, KbChunk.embedding_model == model
        )
    ).all()
    index = BM25Index.build([r.id for r in rows], [f"{r.context_header}\n{r.text}" for r in rows])
    with _lock:
        _cache[key] = index
    return index
