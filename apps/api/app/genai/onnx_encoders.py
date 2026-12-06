"""PyTorch-free inference for the SAME encoder checkpoints (``KB_RUNTIME=onnx``).

The free public deployment runs the API on a 512 MB instance, where PyTorch plus three encoders
does not fit. Each model's publisher ships an fp32 ONNX export of the exact revision used in every
experiment, so the cloud API loads those with ``onnxruntime`` and the model's own ``tokenizer.json``
(Hugging Face ``tokenizers``). Pooling and normalisation follow the model's Sentence-Transformers
configuration (bge-small: CLS; e5-small: mean). Parity with the PyTorch path is measured by
``eval/onnx_parity.py`` (``eval/results/onnx_parity.json``).

Revisions are pinned: a silent upstream change would otherwise alter the vectors that are compared
with the stored (PyTorch-computed) passage embeddings.

``KB_ONNX_PRECISION=int8`` loads dynamic-int8 versions of the same exports (about a quarter of the
memory; ``ml/quantize_encoders.py``) from a pinned Hugging Face revision; their effect on retrieval
is measured in ``eval/onnx_parity.py`` like the fp32 path.
"""

from __future__ import annotations

import threading

import numpy as np

# model → (revision, onnx file, pooling)  — revisions are the ones cached for the experiments
ONNX_MODELS = {
    "BAAI/bge-small-en-v1.5": (
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "onnx/model.onnx",
        "cls",
    ),
    "intfloat/e5-small-v2": ("ffb93f3bd4047442299a41ebb6fa998a38507c52", "model.onnx", "mean"),
    "cross-encoder/ms-marco-MiniLM-L-6-v2": (
        "233902d25c440f23af6f7d6e94d2946bac0bee0a",
        "onnx/model.onnx",
        "logits",
    ),
}
MAX_LENGTH = 512


def _require():
    try:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError(
            "KB_RUNTIME=onnx needs onnxruntime and tokenizers: `uv sync --group onnx`."
        ) from exc


def int8_file(model_name: str) -> str:
    return f"{model_name.split('/')[1]}-int8.onnx"


def fetch(model_name: str, precision: str | None = None) -> tuple[str, str, str]:
    """Paths of (onnx model, tokenizer.json) for a pinned model; downloads once into the HF cache
    (the Docker image does this at build time, so a running server needs no network)."""
    from huggingface_hub import hf_hub_download

    from app.core.config import settings

    if model_name not in ONNX_MODELS:
        raise ValueError(f"No pinned ONNX export for {model_name}")
    revision, onnx_file, _ = ONNX_MODELS[model_name]
    tokenizer = hf_hub_download(model_name, "tokenizer.json", revision=revision)
    if (precision or settings.kb_onnx_precision) == "int8":
        if settings.kb_onnx_int8_dir:
            from pathlib import Path

            return str(Path(settings.kb_onnx_int8_dir) / int8_file(model_name)), tokenizer, "int8"
        if not settings.kb_onnx_int8_revision:
            raise RuntimeError("KB_ONNX_PRECISION=int8 needs KB_ONNX_INT8_REVISION (pinned)")
        path = hf_hub_download(
            settings.kb_onnx_int8_repo,
            int8_file(model_name),
            revision=settings.kb_onnx_int8_revision,
        )
        return path, tokenizer, f"int8@{settings.kb_onnx_int8_revision[:12]}"
    return hf_hub_download(model_name, onnx_file, revision=revision), tokenizer, revision


class _Session:
    def __init__(self, model_name: str, threads: int = 1):
        _require()
        import onnxruntime as ort
        from tokenizers import Tokenizer

        onnx_path, tokenizer_path, self.revision = fetch(model_name)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        # lower resident memory on the 512 MB instance: no arena, no pre-planned activation buffers
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        # basic (exact) graph rewrites only and no weight pre-packing: about 45 MB less per session
        # than the defaults (measured), with the same outputs (eval/onnx_parity.py)
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        options.add_session_config_entry("session.disable_prepacking", "1")
        self.session = ort.InferenceSession(
            onnx_path, sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.tokenizer = Tokenizer.from_file(tokenizer_path)
        self.tokenizer.enable_truncation(MAX_LENGTH)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("[PAD]") or 0)
        self.pooling = ONNX_MODELS[model_name][2]
        self._lock = threading.Lock()

    def run(self, encodings) -> np.ndarray:
        feed = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
        }
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.array([e.type_ids for e in encodings], dtype=np.int64)
        with self._lock:
            output = self.session.run(None, feed)[0]
        if self.pooling == "logits":
            return output.reshape(len(encodings), -1)[:, 0]
        if self.pooling == "cls":
            pooled = output[:, 0]
        else:
            mask = feed["attention_mask"][..., None].astype(output.dtype)
            pooled = (output * mask).sum(1) / np.clip(mask.sum(1), 1e-9, None)
        return pooled / np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)


class OnnxTextEncoder:
    """Bi-encoder: ``encode(texts) -> (n, d)`` L2-normalised float32 vectors."""

    def __init__(self, model_name: str, threads: int = 1):
        self._s = _Session(model_name, threads)
        self.revision = self._s.revision

    def encode(self, texts: list[str], batch_size: int = 16) -> np.ndarray:
        parts = [
            self._s.run(self._s.tokenizer.encode_batch(texts[i : i + batch_size]))
            for i in range(0, len(texts), batch_size)
        ]
        return np.concatenate(parts) if parts else np.zeros((0, 384), dtype=np.float32)


class OnnxCrossEncoder:
    """Cross-encoder: raw relevance logits for (query, passage) pairs."""

    def __init__(self, model_name: str, threads: int = 1):
        self._s = _Session(model_name, threads)
        self.revision = self._s.revision

    def predict(self, pairs: list[tuple[str, str]], batch_size: int = 1) -> list[float]:
        # One pair per run: attention activations grow with batch x padded length^2 (up to 512
        # tokens), so batches of 16 and then 4 pushed the 512 MB free instance over its limit
        # (OOM-killed). Measured on 30 of the longest KB passages: +53 MB instead of +240 MB at
        # batch 4, and no slower (2.9 s vs 3.1 s), since nothing is padded.
        scores: list[float] = []
        for i in range(0, len(pairs), batch_size):
            batch = pairs[i : i + batch_size]
            scores.extend(float(x) for x in self._s.run(self._s.tokenizer.encode_batch(batch)))
        return scores
