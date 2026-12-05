#!/usr/bin/env bash
# Validation-only data for the routing study: base model on the isolated pack, then base and the
# selected fine-tuned checkpoint on the SFT validation split. Never touches E7d or the held-out sets.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/apps/api/eval/results/checkpoint_validation"
LOGS="$ROOT/apps/api/eval/results/logs"
export HF_HUB_OFFLINE=1 LLM_LOCAL_URL="http://127.0.0.1:8088/v1"
export LLM_FINETUNED_ADAPTER="${LLM_FINETUNED_ADAPTER:-$ROOT/ml/adapters/scholarai-qlora-checkpoint-500}"
while pgrep -f "validate_checkpoints.sh" >/dev/null || [[ -d "$LOGS/academic-evaluation.lock" ]]; do sleep 20; done
SERVER=""
if ! curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null; then
  "$ROOT/ml/serve.sh" >"$LOGS/routing-validation-mlx.log" 2>&1 &
  SERVER=$!
  for _ in $(seq 1 90); do curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null && break; sleep 1; done
fi
cd "$ROOT/apps/api"
[[ -f "$OUT/base.json" ]] || .venv/bin/python -m eval.validate_checkpoint "$OUT/base.json" --variant base >"$LOGS/validate-base.log" 2>&1 && echo "done base pack"
[[ -f eval/results/e8a_routing_validation_sft_valid.json ]] || .venv/bin/python -u -m app.genai.evaluation routing_validation >"$LOGS/routing_validation.log" 2>&1 && echo "done routing_validation"
[[ -n "$SERVER" ]] && kill "$SERVER" 2>/dev/null; wait 2>/dev/null || true
