"""Meaning of every sentence of the official calls, computed once on a developer machine.

``sentence_vectors.npz`` holds one int8 bge-small vector per sentence (about 0.7 MB), keyed by a
hash of its text, so the server only has to embed the question. A sentence without a vector (a call
that was updated) is simply found by its words until the file is rebuilt with
``python -m app.assistant.vectors``.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("sentence_vectors.npz")


def key(text: str) -> int:
    return int.from_bytes(hashlib.blake2b(text.encode(), digest_size=8).digest(), "big")


@lru_cache(maxsize=1)
def _stored():
    import numpy as np

    if not FILE.exists():
        return {}, None
    with np.load(FILE) as data:
        return {int(k): i for i, k in enumerate(data["keys"])}, data["vectors"]


def similarity(texts: list[str], question: str) -> list[float | None]:
    """Cosine similarity of each text to the question; None where no vector is stored."""
    import numpy as np

    from app.core.config import settings
    from app.genai.embeddings import get_embedder

    rows, vectors = _stored()
    places = [rows.get(key(t)) for t in texts]
    known = [p for p in places if p is not None]
    if not known:
        return [None] * len(texts)
    query = np.asarray(get_embedder(settings.kb_embedding_model).embed_query(question), np.float32)
    scores = iter((vectors[known].astype(np.float32) @ query / 127).tolist())
    return [None if p is None else next(scores) for p in places]


def build() -> int:
    import numpy as np
    from sqlalchemy import select

    from app.assistant.search import index_of
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.genai.embeddings import get_embedder
    from app.models.knowledge import KbDocument

    with SessionLocal() as db:
        names = db.scalars(select(KbDocument.source_key).where(KbDocument.is_current.is_(True)))
        found = [i for i in (index_of(db, k) for k in sorted(set(names))) if i]
        texts = list(dict.fromkeys(s.meaning for i in found for s in i.sentences))
    encoder = get_embedder(settings.kb_embedding_model)
    values = np.asarray(encoder.embed_passages(texts), np.float32)
    np.savez_compressed(
        FILE,
        keys=np.array([key(t) for t in texts], np.uint64),
        vectors=np.clip(np.rint(values * 127), -127, 127).astype(np.int8),
    )
    return len(texts)


if __name__ == "__main__":
    print(build(), "sentences,", FILE.stat().st_size, "bytes")
