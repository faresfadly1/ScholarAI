"""Generative AI final-project modules: knowledge base, advanced RAG, local LLMs, evaluation."""

import os

from app.core.config import settings

if settings.hf_hub_offline:
    # Use only locally cached model weights (no network calls at request time).
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def require_ml_stack():
    """The embedding/reranking stack (PyTorch) is an opt-in dependency group so that CI and the
    free-tier web deployment stay small. Install it with ``uv sync --group genai``."""
    try:
        import sentence_transformers  # noqa: F401
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError(
            "The ScholarAI ML stack is not installed. Run `uv sync --group genai` in apps/api."
        ) from exc
