#!/usr/bin/env bash
# Fine-tune Qwen2.5-1.5B-Instruct with QLoRA on Apple Silicon (MLX). Usage: ./train.sh [config]
set -euo pipefail
cd "$(dirname "$0")"
CONFIG="${1:-config/qlora_qwen2.5_1.5b.yaml}"
RUN="runs/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$RUN"
cp "$CONFIG" "$RUN/config.yaml"
cp data/dataset_card.json "$RUN/dataset_card.json"
shasum -a 256 data/*.jsonl > "$RUN/data.sha256"
uv run python -c "import mlx_lm, mlx.core as mx, platform; print({'mlx_lm': mlx_lm.__version__, 'mlx': mx.__version__, 'device': str(mx.default_device()), 'machine': platform.machine()})" > "$RUN/environment.txt"
echo "run dir: $RUN"
# caffeinate keeps the Mac awake for the duration of training.
caffeinate -i uv run mlx_lm.lora --config "$CONFIG" 2>&1 | tee "$RUN/train.log"
uv run python parse_log.py "$RUN/train.log" "$RUN/metrics.json"
cp -r "$(python3 -c "import yaml,sys;print(yaml.safe_load(open('$CONFIG'))['adapter_path'])")/adapter_config.json" "$RUN/" 2>/dev/null || true
echo "done: $RUN"
