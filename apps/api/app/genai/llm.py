"""Local generative model client.

ScholarAI's generator is ``Qwen2.5-1.5B-Instruct`` (Apache-2.0) served on Apple Silicon by
``mlx_lm.server`` (OpenAI-compatible HTTP API). The *same* server process serves both variants:

* ``base``      — the pretrained instruction model, unchanged;
* ``finetuned`` — the same weights plus ScholarAI's LoRA adapter, selected per request through
                  the server's ``adapters`` field.

This keeps base-vs-fine-tuned comparisons controlled (identical quantisation, decoding settings
and prompts). Start the server with ``ml/serve.sh``.

Cloud CPU deployment (``LLM_BACKEND=llamacpp``): two ``llama-server`` processes serve GGUF Q8_0
exports of the same weights — the dequantized base and the base with checkpoint 500 fused in
(``ml/export_gguf_q8.sh``; parity in ``eval/results/gguf/parity_scores.md``). ``LLM_LOCAL_URL`` is
the base server and ``LLM_FINETUNED_URL`` the fine-tuned one.

Free public deployment (``LLM_BACKEND=browser``): no server can host the model at $0, so the SAME
two models (base, and checkpoint 500 fused; WebLLM q4f16_1 exports, ``ml/export_webllm.py``) run
in the visitor's browser on WebGPU. The server still builds every prompt and verifies every answer:
when the pipeline needs a generation, ``generate`` records the exact request and raises
``ClientGenerationRequired``; the API returns those requests, the browser runs them, and the client
repeats the call with the outputs keyed by a hash of (model, messages, decoding settings). An output
is used only for a request the server itself built, then parsed and verified exactly as before.
The server cannot attest which model produced client-supplied text; answers are labelled as
generated on the user's device, and the evaluation numbers come from controlled runs.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import settings

API_ROOT = Path(__file__).resolve().parents[2]


class LLMUnavailable(RuntimeError):
    pass


class ClientGenerationRequired(LLMUnavailable):
    """Browser backend: this generation must be run by the client (see module docstring)."""


# Per-request state for the browser backend (set by the API layer, see ``client_generation``).
_client_outputs: ContextVar[dict | None] = ContextVar("client_outputs", default=None)
_pending: ContextVar[list | None] = ContextVar("pending_generations", default=None)


def _browser() -> bool:
    return settings.llm_backend == "browser"


def browser_model(variant: str) -> dict:
    """Where the browser loads each variant from (public model repositories, WebLLM format)."""
    if variant == "finetuned":
        return {
            "model_id": settings.webllm_finetuned_id,
            "url": settings.webllm_finetuned_url,
            "model_lib": settings.webllm_model_lib_url,
            "model_lib_sri": settings.webllm_model_lib_sri,
            "label": settings.llm_finetuned_label,
        }
    return {
        "model_id": settings.webllm_base_id,
        "url": settings.webllm_base_url,
        "model_lib": settings.webllm_model_lib_url,
        "model_lib_sri": settings.webllm_model_lib_sri,
        "label": settings.llm_local_model,
    }


def browser_model_name(variant: str) -> str:
    """The model the browser actually runs: its Hugging Face repository, else its WebLLM id."""
    spec = browser_model(variant)
    found = re.match(r"https://huggingface\.co/([^/]+/[^/]+)/", spec["url"] or "")
    return found.group(1) if found else spec["model_id"]


def generation_key(variant: str, messages: list[dict], max_tokens: int, temperature: float) -> str:
    payload = {
        "model": browser_model(variant)["model_id"],
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


class client_generation:  # noqa: N801 - used as a context manager
    """Bind the client's outputs for one API call and collect the requests it still needs."""

    def __init__(self, outputs: list[dict] | None):
        self.outputs = {o["key"]: o for o in outputs or []}
        self.pending: list[dict] = []

    def __enter__(self):
        self._tokens = (_client_outputs.set(self.outputs), _pending.set(self.pending))
        return self

    def __exit__(self, *exc):
        _client_outputs.reset(self._tokens[0])
        _pending.reset(self._tokens[1])

    def required(self) -> list[dict]:
        """Requests to run now. A rewrite must run before retrieval, so when one is pending only
        it is returned (the answer prompt depends on its output)."""
        unique = list({r["key"]: r for r in self.pending}.values())
        rewrites = [r for r in unique if r["purpose"] == "rewrite"]
        return rewrites or unique


@dataclass
class Generation:
    text: str
    model: str
    variant: str
    adapter: str | None
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    runtime: dict | None = None  # browser backend: client-reported runtime details

    def info(self):
        extra = {"runtime": self.runtime} if self.runtime else {}
        return {
            **extra,
            "model": self.model,
            "variant": self.variant,
            "adapter": self.adapter,
            "provider": _provider(),
            "latency_ms": self.latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


def _llamacpp() -> bool:
    return settings.llm_backend == "llamacpp"


def _provider() -> str:
    if _browser():
        return "WebLLM on WebGPU in the user's browser (q4f16_1)"
    if _llamacpp():
        return "llama.cpp server (CPU, GGUF Q8_0)"
    return "mlx_lm.server (local, Apple Silicon)"


def _online(url: str) -> bool:
    try:
        return httpx.get(url.rstrip("/") + "/models", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def adapter_path() -> str | None:
    if _browser():
        return settings.llm_finetuned_label if settings.webllm_finetuned_url else None
    if _llamacpp():
        return settings.llm_finetuned_label if settings.llm_finetuned_url else None
    if not settings.llm_finetuned_adapter:
        return None
    path = (API_ROOT / settings.llm_finetuned_adapter).resolve()
    return str(path) if (path / "adapters.safetensors").exists() else None


def model_status() -> dict:
    if _browser():
        return {
            "base_model": browser_model_name("base"),
            "backend": "browser",
            "provider": _provider(),
            "endpoint": "visitor's browser (WebGPU)",
            "adapter_path": adapter_path(),
            "finetuned_available": adapter_path() is not None,
            # Generation availability is decided by the visitor's device, not by this server.
            "server_online": bool(settings.webllm_base_url),
            "runs_in_browser": True,
            "models": {v: browser_model(v) for v in ("base", "finetuned")},
        }
    status = {
        "base_model": settings.llm_local_model,
        "backend": settings.llm_backend,
        "provider": _provider(),
        "endpoint": settings.llm_local_url,
        "adapter_path": adapter_path(),
        "finetuned_available": adapter_path() is not None,
        "server_online": _online(settings.llm_local_url),
    }
    if _llamacpp():
        status["finetuned_endpoint"] = settings.llm_finetuned_url or None
        status["finetuned_online"] = bool(settings.llm_finetuned_url) and _online(
            settings.llm_finetuned_url
        )
    return status


def generate(
    messages: list[dict],
    variant: str = "base",
    max_tokens: int = 600,
    temperature: float = 0.0,
    timeout: float | None = None,
    purpose: str = "answer",
) -> Generation:
    if _browser():
        return _browser_generate(messages, variant, max_tokens, temperature, purpose)
    body = {
        "model": settings.llm_local_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "seed": 7,
    }
    adapter = None
    url = settings.llm_local_url
    if variant == "finetuned":
        adapter = adapter_path()
        if adapter is None:
            raise LLMUnavailable("Fine-tuned adapter not found — train it with ml/train.sh first")
        if _llamacpp():
            url = settings.llm_finetuned_url  # fused model: no per-request adapter field
        else:
            body["adapters"] = adapter
    started = time.perf_counter()
    try:
        response = httpx.post(
            url.rstrip("/") + "/chat/completions",
            json=body,
            timeout=timeout or settings.llm_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMUnavailable(
            f"Model server unavailable at {url} ({type(exc).__name__}). "
            "Start it with ml/serve.sh (local) or check the llama.cpp services (cloud)."
        ) from exc
    data = response.json()
    usage = data.get("usage") or {}
    return Generation(
        text=data["choices"][0]["message"]["content"] or "",
        model=settings.llm_local_model,
        variant=variant,
        adapter=(adapter if _llamacpp() else Path(adapter).name) if adapter else None,
        latency_ms=round((time.perf_counter() - started) * 1000),
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
    )


def _browser_generate(messages, variant, max_tokens, temperature, purpose) -> Generation:
    if variant == "finetuned" and adapter_path() is None:
        raise LLMUnavailable("Fine-tuned model is not configured for browser inference")
    key = generation_key(variant, messages, max_tokens, temperature)
    supplied = (_client_outputs.get() or {}).get(key)
    if supplied is None:
        pending = _pending.get()
        if pending is not None:
            pending.append(
                {
                    "key": key,
                    "purpose": purpose,
                    "variant": variant,
                    "model": browser_model(variant),
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
            )
        raise ClientGenerationRequired("This answer is generated in your browser")
    runtime = supplied.get("runtime") or {}
    return Generation(
        text=supplied["text"],
        model=browser_model_name(variant),
        variant=variant,
        adapter=settings.llm_finetuned_label if variant == "finetuned" else None,
        latency_ms=int(runtime.get("latency_ms") or 0),
        prompt_tokens=runtime.get("prompt_tokens"),
        completion_tokens=runtime.get("completion_tokens"),
        runtime={
            **runtime,
            "generated_on": "client",
            "model_id": browser_model(variant)["model_id"],
        },
    )
