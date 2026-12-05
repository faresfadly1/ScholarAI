"""Cross-encoder reranking (default ``BAAI/bge-reranker-base``, MIT licence).

A bi-encoder embeds query and passage independently; a cross-encoder reads them *together* and
outputs a relevance logit, which is slower but much more precise. We therefore rerank only the
top ``candidate_k`` fused results and keep the best ``context_k`` for generation. Scores are
mapped through a sigmoid to a 0–1 relevance value (used by the corrective-RAG sufficiency gate).
"""

from __future__ import annotations

import math
from functools import lru_cache

from app.genai.retrieval import Candidate


class Reranker:
    def __init__(self, model_name: str, device: str = "cpu"):
        from app.genai import require_ml_stack

        require_ml_stack()
        from sentence_transformers import CrossEncoder

        self.model_name = model_name
        import torch

        self.model = CrossEncoder(model_name, device=device, max_length=512)
        self._identity = torch.nn.Identity()

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        logits = self.model.predict(
            [(query, p) for p in passages],
            batch_size=16,
            show_progress_bar=False,
            activation_fn=self._identity,  # raw logits; sigmoid applied below
        )
        return [float(x) for x in logits]

    def rerank(self, query: str, candidates: list[Candidate], top_k: int) -> list[Candidate]:
        logits = self.score(query, [f"{c.context_header}\n{c.text}" for c in candidates])
        for cand, logit in zip(candidates, logits, strict=True):
            cand.scores["rerank_logit"] = round(logit, 4)
            cand.scores["rerank"] = round(1 / (1 + math.exp(-logit)), 4)
        ordered = sorted(candidates, key=lambda c: -c.scores["rerank_logit"])
        for rank, cand in enumerate(ordered, 1):
            cand.ranks["rerank"] = rank
        return ordered[:top_k]


@lru_cache(maxsize=2)
def get_reranker(model_name: str | None = None) -> Reranker:
    from app.core.config import settings

    return Reranker(model_name or settings.kb_reranker_model, device=settings.kb_device)
