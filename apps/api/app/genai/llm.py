"""Local generative model client.

ScholarAI's generator is ``Qwen2.5-1.5B-Instruct`` (Apache-2.0) served on Apple Silicon by
``mlx_lm.server`` (OpenAI-compatible HTTP API). The *same* server process serves both variants:

* ``base``      — the pretrained instruction model, unchanged;
* ``finetuned`` — the same weights plus ScholarAI's LoRA adapter, selected per request through
                  the server's ``adapters`` field.

This keeps base-vs-fine-tuned comparisons controlled (identical quantisation, decoding settings
and prompts). Start the server with ``ml/serve.sh``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import settings

API_ROOT = Path(__file__).resolve().parents[2]


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class Generation:
    text: str
    model: str
    variant: str
    adapter: str | None
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    def info(self):
        return {
            "model": self.model,
            "variant": self.variant,
            "adapter": self.adapter,
            "provider": "mlx_lm.server (local, Apple Silicon)",
            "latency_ms": self.latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


def adapter_path() -> str | None:
    if not settings.llm_finetuned_adapter:
        return None
    path = (API_ROOT / settings.llm_finetuned_adapter).resolve()
    return str(path) if (path / "adapters.safetensors").exists() else None


def model_status() -> dict:
    status = {
        "base_model": settings.llm_local_model,
        "endpoint": settings.llm_local_url,
        "adapter_path": adapter_path(),
        "finetuned_available": adapter_path() is not None,
    }
    try:
        r = httpx.get(settings.llm_local_url.rstrip("/") + "/models", timeout=3)
        status["server_online"] = r.status_code == 200
    except httpx.HTTPError:
        status["server_online"] = False
    return status


def generate(
    messages: list[dict],
    variant: str = "base",
    max_tokens: int = 600,
    temperature: float = 0.0,
    timeout: float | None = None,
) -> Generation:
    body = {
        "model": settings.llm_local_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "seed": 7,
    }
    adapter = None
    if variant == "finetuned":
        adapter = adapter_path()
        if adapter is None:
            raise LLMUnavailable("Fine-tuned adapter not found — train it with ml/train.sh first")
        body["adapters"] = adapter
    started = time.perf_counter()
    try:
        response = httpx.post(
            settings.llm_local_url.rstrip("/") + "/chat/completions",
            json=body,
            timeout=timeout or settings.llm_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMUnavailable(
            f"Local model server unavailable at {settings.llm_local_url} ({type(exc).__name__}). "
            "Start it with ml/serve.sh."
        ) from exc
    data = response.json()
    usage = data.get("usage") or {}
    return Generation(
        text=data["choices"][0]["message"]["content"] or "",
        model=settings.llm_local_model,
        variant=variant,
        adapter=Path(adapter).name if adapter else None,
        latency_ms=round((time.perf_counter() - started) * 1000),
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
    )
