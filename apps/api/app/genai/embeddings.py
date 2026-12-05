"""Pretrained semantic embedding models (Sentence-Transformers).

Default: ``BAAI/bge-small-en-v1.5`` (MIT, 33M params, 384-d). Compared against
``intfloat/e5-small-v2`` (MIT, 384-d) in the retrieval experiment. Both need model-specific
query/passage instructions, which this wrapper applies so callers never mix them up.
Vectors are L2-normalised, so cosine similarity == dot product.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from functools import lru_cache

PREFIXES = {
    "BAAI/bge-small-en-v1.5": (
        "Represent this sentence for searching relevant passages: ",
        "",
    ),
    "intfloat/e5-small-v2": ("query: ", "passage: "),
}


class Embedder:
    def __init__(self, model_name: str, device: str = "cpu"):
        from app.genai import require_ml_stack

        require_ml_stack()
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device=device)
        get_dim = getattr(self.model, "get_embedding_dimension", None) or getattr(
            self.model, "get_sentence_embedding_dimension"
        )
        self.dimensions = get_dim()
        self.query_prefix, self.passage_prefix = PREFIXES.get(model_name, ("", ""))
        revision = getattr(self.model, "model_card_data", None)
        self.revision = getattr(revision, "base_model_revision", None) or "hub-default"
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def version(self) -> str:
        return f"{self.model_name}@{self.revision}"

    def embed_passages(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        vectors = self.model.encode(
            [self.passage_prefix + t for t in texts],
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        with self._lock:
            if text in self._cache:
                self._cache.move_to_end(text)
                return self._cache[text]
        vector = self.model.encode(
            self.query_prefix + text, normalize_embeddings=True, convert_to_numpy=True
        ).tolist()
        with self._lock:
            self._cache[text] = vector
            if len(self._cache) > 512:
                self._cache.popitem(last=False)
        return vector


@lru_cache(maxsize=3)
def get_embedder(model_name: str | None = None) -> Embedder:
    from app.core.config import settings

    return Embedder(model_name or settings.kb_embedding_model, device=settings.kb_device)
