#!/usr/bin/env bash
# E8b (56 dev cases) then E8c (30 frozen held-out questions): base vs fine-tuned vs routed with the
# configuration frozen in apps/api/eval/results/e8_freeze_manifest.json. Journaled: resumes per case.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/apps/api/eval/results/logs"; mkdir -p "$LOGS"
export HF_HUB_OFFLINE=1 LLM_LOCAL_URL="http://127.0.0.1:8088/v1"
export LLM_FINETUNED_ADAPTER="$ROOT/ml/adapters/scholarai-qlora-checkpoint-500"
SERVER=""
if ! curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null 2>&1; then
  "$ROOT/ml/serve.sh" >"$LOGS/e8-mlx.log" 2>&1 & SERVER=$!
  trap '[[ -n "$SERVER" ]] && kill $SERVER' EXIT
  for _ in $(seq 1 120); do curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null 2>&1 && break; sleep 1; done
fi
cd "$ROOT/apps/api"
for exp in model_configs_dev model_configs_heldout; do
  echo "Starting $exp"
  .venv/bin/python -m app.genai.evaluation "$exp" >"$LOGS/e8-$exp.log" 2>&1 && echo "Completed $exp" || { echo "FAILED $exp"; exit 1; }
done
