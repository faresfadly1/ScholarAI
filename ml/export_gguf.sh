#!/usr/bin/env bash
# Portable export of the selected QLoRA checkpoint: fuse into the dequantized base, convert to
# GGUF F16 with llama.cpp, quantize to Q4_K_M. Model files are written OUTSIDE the repository
# ($GGUF_WORK) and are never committed or uploaded. Peak RSS and wall time per step are recorded.
#
#   LLAMA_CPP=/path/to/llama.cpp-src LLAMA_BIN=/path/to/llama-bin ml/export_gguf.sh
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
ADAPTER="${LLM_FINETUNED_ADAPTER:-$root/ml/adapters/scholarai-qlora-checkpoint-500}"
WORK="${GGUF_WORK:-$HOME/dev/scholarai-gguf}"
LLAMA_CPP="${LLAMA_CPP:?set LLAMA_CPP to a llama.cpp source checkout (convert_hf_to_gguf.py)}"
LLAMA_BIN="${LLAMA_BIN:?set LLAMA_BIN to the matching llama.cpp binaries (llama-quantize)}"
MODEL="mlx-community/Qwen2.5-1.5B-Instruct-4bit"
OUT="$root/apps/api/eval/results/gguf"
mkdir -p "$WORK" "$OUT"
FUSED="$WORK/fused-checkpoint-500"
F16="$WORK/scholarai-qwen2.5-1.5b-ckpt500-f16.gguf"
Q4="$WORK/scholarai-qwen2.5-1.5b-ckpt500-Q4_K_M.gguf"
for f in "$FUSED" "$F16" "$Q4"; do
  [[ ! -e "$f" ]] || { echo "refusing to overwrite $f" >&2; exit 1; }
done
export HF_HUB_OFFLINE=1

step() { # name, command...
  local name="$1"; shift
  echo "== $name"
  /usr/bin/time -l "$@" 2> >(tee "$OUT/$name.time.txt" >&2)
}

step fuse "$root/ml/.venv/bin/mlx_lm.fuse" --model "$MODEL" --adapter-path "$ADAPTER" \
  --dequantize --save-path "$FUSED"
step convert_f16 env PYTHONPATH="$LLAMA_CPP/gguf-py" "$root/apps/api/.venv/bin/python" \
  "$LLAMA_CPP/convert_hf_to_gguf.py" "$FUSED" --outfile "$F16" --outtype f16
step quantize_q4_k_m "$LLAMA_BIN/llama-quantize" "$F16" "$Q4" Q4_K_M

{
  echo "{"
  echo "  \"adapter\": \"$(basename "$ADAPTER")\","
  echo "  \"adapter_sha256\": \"$(shasum -a 256 "$ADAPTER/adapters.safetensors" | cut -d' ' -f1)\","
  echo "  \"base_model\": \"$MODEL\","
  echo "  \"llama_cpp\": \"$("$LLAMA_BIN/llama-server" --version 2>&1 | head -1)\","
  echo "  \"f16_bytes\": $(stat -f %z "$F16"), \"f16_sha256\": \"$(shasum -a 256 "$F16" | cut -d' ' -f1)\","
  echo "  \"q4_k_m_bytes\": $(stat -f %z "$Q4"), \"q4_k_m_sha256\": \"$(shasum -a 256 "$Q4" | cut -d' ' -f1)\""
  echo "}"
} > "$OUT/export_manifest.json"
cat "$OUT/export_manifest.json"
