#!/usr/bin/env bash
# Run every LLM-dependent evaluation one after another once QLoRA training has finished.
# Each experiment is a separate process, so one failure does not stop the others; every log goes to
# apps/api/eval/results/logs/. Order: mandatory acceptance runs first (E7, E7d), then E4, E5/E6, E3,
# then the two diagnostic studies (E7b context mismatch, E7c train-split probe).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/apps/api/eval/results/logs"
mkdir -p "$LOGS"

while pgrep -f "mlx_lm.lora" >/dev/null; do sleep 30; done
echo "training finished $(date)"

"$ROOT/ml/serve.sh" >"$LOGS/mlx_server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 1 120); do
  curl -sf http://127.0.0.1:8088/v1/models >/dev/null && break
  sleep 5
done
curl -sf http://127.0.0.1:8088/v1/models >/dev/null || { echo "server did not start"; exit 1; }
echo "server up $(date)"

cd "$ROOT/apps/api"
for exp in finetune finetune_independent prompts rag e3 finetune_semantic finetune_train_probe; do
  echo "== $exp start $(date)"
  uv run python -m app.genai.evaluation "$exp" >"$LOGS/${exp}_run.log" 2>&1
  echo "== $exp exit $? $(date)"
done
echo "all done $(date)"
