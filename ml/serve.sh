#!/usr/bin/env bash
# Serve the 4-bit base model through mlx_lm's OpenAI-compatible server (Apple Silicon).
# ScholarAI selects base vs fine-tuned per request by sending the LoRA adapter path in the
# request's "adapters" field, so a single server process serves both variants.
set -euo pipefail
cd "$(dirname "$0")"
MODEL="${MODEL:-mlx-community/Qwen2.5-1.5B-Instruct-4bit}"
PORT="${PORT:-8088}"
exec uv run mlx_lm.server --model "$MODEL" --host 127.0.0.1 --port "$PORT"
