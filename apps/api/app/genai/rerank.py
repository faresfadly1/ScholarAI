"""Cross-encoder reranking (default ``cross-encoder/ms-marco-MiniLM-L-6-v2``, Apache-2.0;
``BAAI/bge-reranker-base`` is the comparison model in experiment E2).

A bi-encoder embeds query and passage independently; a cross-encoder reads them *together* and
outputs a relevance logit, which is slower but much more precise. We therefore rerank only the
top ``candidate_k`` fused results and keep the best ``context_k`` for generation. Scores are
mapped through a sigmoid to a 0–1 relevance value (used by the corrective-RAG sufficiency gate).
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import OrderedDict
from functools import lru_cache

from app.genai.retrieval import Candidate


class Reranker:
    def __init__(self, model_name: str, device: str = "cpu", runtime: str = "torch"):
        self.model_name = model_name
        self.runtime = runtime
        # (query, passage) → logit. Scores are deterministic, so a repeated pair (the CRAG retry,
        # or the second round of browser-side generation) is not scored twice on a slow CPU.
        self._cache: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.Lock()
        if runtime == "onnx":  # same checkpoint, PyTorch-free (see onnx_encoders.py)
            from app.genai.onnx_encoders import OnnxCrossEncoder

            self.model = OnnxCrossEncoder(model_name)
            return
        from app.genai import require_ml_stack

        require_ml_stack()
        import torch
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name, device=device, max_length=512)
        self._identity = torch.nn.Identity()

    def _predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        if self.runtime == "onnx":
            return self.model.predict(pairs)  # its own memory-bounded batch size
        logits = self.model.predict(
            pairs,
            batch_size=16,
            show_progress_bar=False,
            activation_fn=self._identity,  # raw logits; sigmoid applied below
        )
        return [float(x) for x in logits]

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        keys = [hashlib.sha256(f"{query}\x00{p}".encode()).hexdigest() for p in passages]
        with self._lock:
            known = {k: self._cache[k] for k in keys if k in self._cache}
        todo = [i for i, k in enumerate(keys) if k not in known]
        if todo:
            fresh = self._predict([(query, passages[i]) for i in todo])
            with self._lock:
                for i, logit in zip(todo, fresh, strict=True):
                    known[keys[i]] = logit
                    self._cache[keys[i]] = logit
                while len(self._cache) > 4096:
                    self._cache.popitem(last=False)
        return [known[k] for k in keys]

    def rerank(self, query: str, candidates: list[Candidate], top_k: int) -> list[Candidate]:
        logits = self.score(query, [f"{c.context_header}\n{c.text}" for c in candidates])
        for cand, logit in zip(candidates, logits, strict=True):
            cand.scores["rerank_logit"] = round(logit, 4)
            cand.scores["rerank"] = round(1 / (1 + math.exp(-logit)), 4)
        ordered = sorted(candidates, key=lambda c: -c.scores["rerank_logit"])
        for rank, cand in enumerate(ordered, 1):
            cand.ranks["rerank"] = rank
        return ordered[:top_k]


def get_reranker(model_name: str | None = None) -> Reranker:
    from app.core.config import settings

    return _load_reranker(
        model_name or settings.kb_reranker_model, settings.kb_device, settings.kb_runtime
    )


@lru_cache(maxsize=2)
def _load_reranker(model_name: str, device: str, runtime: str = "torch") -> Reranker:
    return Reranker(model_name, device=device, runtime=runtime)
