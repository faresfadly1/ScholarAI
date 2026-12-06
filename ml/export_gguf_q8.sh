#!/usr/bin/env bash
# Q8_0 GGUF pair for CPU serving: the base model and the fused checkpoint-500 model, both derived
# from the SAME 4-bit MLX weights that every evaluation used (dequantized, then re-quantized to
# 8 bits, which is close to lossless for weights that were 4-bit to begin with). Q4_K_M lowered
# CPU citation F1 (eval/results/gguf/parity_scores.md), so the CPU deployment uses Q8_0.
#
#   LLAMA_CPP=/path/to/llama.cpp-src ml/export_gguf_q8.sh
# Files are written OUTSIDE the repository ($GGUF_WORK) and are never committed or uploaded.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${GGUF_WORK:-$HOME/dev/scholarai-gguf}"
LLAMA_CPP="${LLAMA_CPP:?set LLAMA_CPP to a llama.cpp source checkout (convert_hf_to_gguf.py)}"
MODEL="mlx-community/Qwen2.5-1.5B-Instruct-4bit"
OUT="$root/apps/api/eval/results/gguf"
BASE_DIR="$WORK/base-dequantized"
FUSED="$WORK/fused-checkpoint-500"   # produced by ml/export_gguf.sh
BASE_Q8="$WORK/qwen2.5-1.5b-instruct-base-Q8_0.gguf"
FT_Q8="$WORK/scholarai-qwen2.5-1.5b-ckpt500-Q8_0.gguf"
for f in "$BASE_Q8" "$FT_Q8"; do
  [[ ! -e "$f" ]] || { echo "refusing to overwrite $f" >&2; exit 1; }
done
[[ -f "$FUSED/model.safetensors" ]] || { echo "run ml/export_gguf.sh first" >&2; exit 1; }
export HF_HUB_OFFLINE=1
step() { local name="$1"; shift; echo "== $name"; /usr/bin/time -l "$@" 2> >(tee "$OUT/$name.time.txt" >&2); }

if [[ ! -f "$BASE_DIR/model.safetensors" ]]; then
  step dequantize_base "$root/ml/.venv/bin/python" -m mlx_lm convert --hf-path "$MODEL" \
    --mlx-path "$BASE_DIR" --dequantize || [[ -f "$BASE_DIR/model.safetensors" ]]
fi  # like mlx_lm.fuse, convert saves the weights and then fails fetching a model card offline
CONVERT=(env PYTHONPATH="$LLAMA_CPP/gguf-py:$WORK/pydeps" "$root/apps/api/.venv/bin/python"
  "$LLAMA_CPP/convert_hf_to_gguf.py")
step convert_base_q8_0 "${CONVERT[@]}" "$BASE_DIR" --outfile "$BASE_Q8" --outtype q8_0
step convert_finetuned_q8_0 "${CONVERT[@]}" "$FUSED" --outfile "$FT_Q8" --outtype q8_0

python3 - "$OUT/export_manifest_q8.json" "$BASE_Q8" "$FT_Q8" <<'EOF'
import hashlib, json, os, sys
out, *files = sys.argv[1:]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
json.dump({os.path.basename(p): {"bytes": os.path.getsize(p), "sha256": sha(p)} for p in files},
          open(out, "w"), indent=2)
print(open(out).read())
EOF
