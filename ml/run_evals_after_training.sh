#!/usr/bin/env bash
# Run the remaining experiments sequentially against a frozen adapter and local MLX server.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API="$ROOT/apps/api"
LOGS="$API/eval/results/logs"
export HF_HUB_OFFLINE=1
: "${LLM_FINETUNED_ADAPTER:?Set LLM_FINETUNED_ADAPTER to the selected checkpoint directory}"
[[ "$LLM_FINETUNED_ADAPTER" == /* && -s "$LLM_FINETUNED_ADAPTER/adapters.safetensors" ]] || {
  echo "Selected adapter weights are missing." >&2
  exit 1
}
mkdir -p "$LOGS"
lock="$LOGS/academic-evaluation.lock"
if ! mkdir "$lock" 2>/dev/null; then
  echo "An evaluation runner holds $lock. Check the owner PID in $lock/pid." >&2
  exit 1
fi
echo "$$" > "$lock/pid"
SERVER=""
cleanup() {
  if [[ -n "$SERVER" ]]; then
    kill "$SERVER" 2>/dev/null || true
    wait "$SERVER" 2>/dev/null || true
  fi
  rm -f "$lock/pid"
  rmdir "$lock"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

while pgrep -f '[m]lx_lm[. ]lora' >/dev/null; do
  echo "Waiting for the existing training process."
  sleep 30
done

PORT="${MODEL_PORT:-8088}"
export LLM_LOCAL_URL="http://127.0.0.1:$PORT/v1"
run_id="$(date +%Y%m%d-%H%M%S)"
if ! curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null; then
  PORT="$PORT" "$ROOT/ml/serve.sh" >"$LOGS/$run_id-mlx-server.log" 2>&1 &
  SERVER=$!
  for _ in $(seq 1 90); do
    if curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null; then break; fi
    kill -0 "$SERVER" 2>/dev/null || break
    sleep 1
  done
fi
curl -fsS --max-time 2 "$LLM_LOCAL_URL/models" >/dev/null || {
  echo "The model server is unavailable. Check $LOGS." >&2
  exit 1
}

cd "$API"
if (($# == 0)); then
  set -- finetune_independent finetune prompts rag e3 finetune_semantic finetune_train_probe
fi

status=0
for exp in "$@"; do
  case "$exp" in
    finetune_independent) artifact=e7d_independent_test ;;
    finetune) artifact=e7_base_vs_finetuned ;;
    prompts) artifact=e4_prompt_engineering ;;
    rag) artifact=e5_e6_basic_vs_advanced_rag_end_to_end ;;
    e3) artifact=e3_advanced_rag_retrieval ;;
    finetune_semantic) artifact=e7b_context_mismatch_semantic ;;
    finetune_train_probe) artifact=e7c_overfitting_train_probe ;;
    *) echo "Unsupported experiment: $exp" >&2; exit 2 ;;
  esac
  if [[ -f "eval/results/$artifact.json" ]]; then
    echo "Preserving existing output for $exp. Archive it separately before repeating a run."
    continue
  fi
  log="$LOGS/$run_id-$exp.log"
  echo "Starting $exp. Log: $log"
  if .venv/bin/python -u -m app.genai.evaluation "$exp" >"$log" 2>&1; then
    echo "Completed $exp."
  else
    echo "$exp failed. See $log." >&2
    status=1
  fi
done
exit "$status"
