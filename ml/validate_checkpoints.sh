#!/usr/bin/env bash
# Compare candidate QLoRA checkpoints on the isolated validation pack (ml/data_isolated_validation).
# Selection uses only this pack; E7/E7d are never consulted. Outputs are never overwritten.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/apps/api/eval/results/checkpoint_validation"
LOGS="$ROOT/apps/api/eval/results/logs"
mkdir -p "$OUT" "$LOGS"
export HF_HUB_OFFLINE=1 LLM_LOCAL_URL="http://127.0.0.1:8088/v1"
while [[ -d "$LOGS/academic-evaluation.lock" ]]; do sleep 30; done
SERVER=""
if ! curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null; then
  "$ROOT/ml/serve.sh" >"$LOGS/checkpoint-validation-mlx.log" 2>&1 &
  SERVER=$!
  trap '[[ -n "$SERVER" ]] && kill $SERVER' EXIT
  for _ in $(seq 1 90); do curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null && break; sleep 1; done
fi
cd "$ROOT/apps/api"
for cand in candidates/checkpoint-300 candidates/checkpoint-400 scholarai-qlora-checkpoint-500 candidates/checkpoint-600; do
  name="$(basename "$cand")"
  [[ -f "$OUT/$name.json" ]] && { echo "keep $name"; continue; }
  LLM_FINETUNED_ADAPTER="$ROOT/ml/adapters/$cand" .venv/bin/python -m eval.validate_checkpoint "$OUT/$name.json" >"$LOGS/validate-$name.log" 2>&1 \
    && echo "done $name" || echo "FAILED $name"
done
