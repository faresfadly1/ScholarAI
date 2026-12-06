"""Export the evaluated base and fine-tuned (checkpoint 500, fused) Qwen2.5-1.5B models to the
WebLLM / MLC ``q4f16_1`` format, for generation in the visitor's browser (WebGPU).

Why a small converter of our own: ``mlc_llm convert_weight`` (0.26 nightly and 0.20 wheels)
crashes inside TVM's JIT on this macOS host before writing any weight. The format itself is simple
and fully specified by MLC's source (``mlc_llm/quantization/group_quantization.py``):

* every linear layer and the (tied) embedding: symmetric 4-bit group quantisation along the input
  axis, groups of 32, computed in float16 —  scale = max|w| / 7,  q = clip(round(w/scale + 7), 0, 14),
  eight 4-bit values packed little-end-first into one uint32;
* Qwen2 parameter fusion as in MLC's loader: ``c_attn = [q; k; v]`` (weights and biases),
  ``gate_up_proj = [gate; up]``;
* norms and biases stored as float16.

The tensor order, shapes, dtypes and shard boundaries are copied from the official
``mlc-ai/Qwen2.5-1.5B-Instruct-q4f16_1-MLC`` ``tensor-cache.json`` (``--layout``), so the files are
byte-layout compatible with WebLLM's prebuilt Qwen2 1.5B q4f16_1 WebGPU library. Only the weights
differ: they come from the SAME 4-bit MLX weights used in every evaluation (base: dequantized;
fine-tuned: checkpoint-500 LoRA fused), produced by ``ml/export_gguf.sh`` / ``export_gguf_q8.sh``.

    apps/api/.venv/bin/python ml/export_webllm.py --layout official/tensor-cache.json \\
        --config official/mlc-chat-config.json SRC_DIR OUT_DIR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open

GROUP, MAX_INT, PER_U32 = 32, 7, 8
F16 = np.float16


def quantize(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """MLC q4f16_1 group quantisation of a [N, K] float16 matrix → (uint32 [N, K/8], f16 [N, K/32])."""
    n, k = w.shape
    assert k % GROUP == 0, (n, k)
    g = w.reshape(n, k // GROUP, GROUP)
    max_abs = np.abs(g).max(axis=-1)  # float16
    scale = (max_abs / F16(MAX_INT)).astype(F16)
    safe = np.where(scale == 0, F16(1), scale).astype(F16)
    scaled = (g / safe[..., None]).astype(F16)
    shifted = (scaled + F16(MAX_INT)).astype(F16)
    q = np.clip(np.rint(shifted), 0, 2 * MAX_INT).astype(np.uint32).reshape(n, k // PER_U32, PER_U32)
    packed = np.zeros((n, k // PER_U32), dtype=np.uint32)
    for r in range(PER_U32):
        packed |= q[..., r] << np.uint32(4 * r)
    return packed, scale


def quantize_search(w: np.ndarray, factors=np.linspace(0.70, 1.0, 31)) -> tuple[np.ndarray, np.ndarray]:
    """Same q4f16_1 layout, better codes: per group, choose the float16 scale that minimises the
    squared reconstruction error, using the format's full code range 0..15 (dequantisation is
    (q - 7) * scale, so values -7..+8 are representable; MLC's own quantiser stops at 14).
    The weights here are already 4-bit (MLX affine, groups of 64); a max-abs scale maps that grid
    poorly onto the symmetric one, which made the base model loop in greedy decoding."""
    n, k = w.shape
    g = w.reshape(n, k // GROUP, GROUP).astype(np.float32)
    pos = np.clip(g.max(-1), 0, None) / 8.0
    neg = np.clip(-g.min(-1), 0, None) / 7.0
    tight = np.maximum(np.maximum(pos, neg), 1e-8)
    best_err = np.full(tight.shape, np.inf, dtype=np.float32)
    best_scale = np.zeros(tight.shape, dtype=np.float16)
    for f in factors:
        sc = (tight * f).astype(F16)
        scf = np.where(sc == 0, 1, sc).astype(np.float32)[..., None]
        q = np.clip(np.rint(g / scf) + MAX_INT, 0, 15)
        err = (((q - MAX_INT) * scf - g) ** 2).sum(-1)
        better = err < best_err
        best_err = np.where(better, err, best_err)
        best_scale = np.where(better, sc, best_scale)
    scf = np.where(best_scale == 0, 1, best_scale).astype(np.float32)[..., None]
    q = np.clip(np.rint(g / scf) + MAX_INT, 0, 15).astype(np.uint32).reshape(n, k // PER_U32, PER_U32)
    packed = np.zeros((n, k // PER_U32), dtype=np.uint32)
    for r in range(PER_U32):
        packed |= q[..., r] << np.uint32(4 * r)
    return packed, best_scale.astype(F16)


def dequantize(packed: np.ndarray, scale: np.ndarray) -> np.ndarray:
    n = packed.shape[0]
    q = np.stack([(packed >> np.uint32(4 * r)) & np.uint32(0xF) for r in range(PER_U32)], -1)
    q = q.reshape(n, -1, GROUP).astype(np.float32)
    return ((q - MAX_INT) * scale[..., None].astype(np.float32)).reshape(n, -1)


class Source:
    def __init__(self, path: Path):
        self.f = safe_open(str(path / "model.safetensors"), "pt")

    def get(self, name: str) -> np.ndarray:
        return self.f.get_tensor(name).to(torch.float16).numpy()

    def cat(self, names: list[str]) -> np.ndarray:
        return np.concatenate([self.get(n) for n in names], axis=0)


def source_tensor(src: Source, mlc_name: str) -> np.ndarray:
    """Float16 source matrix/vector for an MLC parameter (before quantisation)."""
    base = mlc_name.rsplit(".", 1)[0]  # strip .q_weight / .q_scale / .weight / .bias
    if mlc_name.endswith("c_attn.bias"):
        p = mlc_name[: -len("c_attn.bias")]
        return src.cat([f"{p}{x}_proj.bias" for x in "qkv"])
    if base.endswith("c_attn"):
        p = base[: -len("c_attn")]
        return src.cat([f"{p}{x}_proj.weight" for x in "qkv"])
    if base.endswith("gate_up_proj"):
        p = base[: -len("gate_up_proj")]
        return src.cat([f"{p}gate_proj.weight", f"{p}up_proj.weight"])
    if mlc_name.endswith((".q_weight", ".q_scale")):
        return src.get(f"{base}.weight")
    return src.get(mlc_name)


def export(
    src_dir: Path, out: Path, layout: dict, chat_config: dict, label: str, search: bool = False
) -> dict:
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    out.mkdir(parents=True)
    src = Source(src_dir)
    cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    max_err = sq_err = 0.0
    n_vals = 0
    shards = []
    for shard in layout["records"]:
        buf = bytearray()
        for rec in shard["records"]:
            name = rec["name"]
            if name.endswith((".q_weight", ".q_scale")):
                key = name.rsplit(".", 1)[0]
                if key not in cache:
                    w = source_tensor(src, name)
                    packed, scale = (quantize_search if search else quantize)(w)
                    err = np.abs(dequantize(packed, scale) - w.astype(np.float32))
                    if not search:  # max-abs scaling: every value within half a step
                        bound = scale.astype(np.float32).repeat(GROUP, axis=1) * 0.5 + 1e-3
                        assert (err <= bound + 1e-6).all(), f"error bound violated: {key}"
                    max_err = max(max_err, float(err.max()))
                    sq_err += float((err.astype(np.float64) ** 2).sum())
                    n_vals += err.size
                    cache = {key: (packed, scale)}  # one matrix in memory at a time
                arr = cache[key][0] if name.endswith(".q_weight") else cache[key][1]
            else:
                arr = source_tensor(src, name).astype(F16)
            assert list(arr.shape) == rec["shape"], (name, arr.shape, rec["shape"])
            assert str(arr.dtype) == rec["dtype"], (name, arr.dtype, rec["dtype"])
            assert len(buf) == rec["byteOffset"], (name, len(buf), rec["byteOffset"])
            data = np.ascontiguousarray(arr).tobytes()
            assert len(data) == rec["nbytes"], name
            buf += data
        assert len(buf) == shard["nbytes"], shard["dataPath"]
        (out / shard["dataPath"]).write_bytes(buf)
        shards.append({**shard, "md5sum": hashlib.md5(buf).hexdigest()})
    cache_json = {"metadata": layout["metadata"], "records": shards}
    (out / "tensor-cache.json").write_text(json.dumps(cache_json, indent=2))
    for f in ("tokenizer.json", "tokenizer_config.json"):
        shutil.copy(src_dir / f, out / f)
    (out / "mlc-chat-config.json").write_text(json.dumps(chat_config, indent=2))
    sha = hashlib.sha256()
    for p in sorted(out.iterdir()):
        sha.update(p.name.encode() + hashlib.sha256(p.read_bytes()).digest())
    return {
        "label": label,
        "source": str(src_dir),
        "files": len(list(out.iterdir())),
        "bytes": sum(p.stat().st_size for p in out.iterdir()),
        "scale_choice": "least-squares search, codes 0..15" if search else "max-abs (MLC default)",
        "max_abs_quantisation_error": round(max_err, 6),
        "rms_quantisation_error": float(f"{(sq_err / max(n_vals, 1)) ** 0.5:.6g}"),
        "tree_sha256": sha.hexdigest(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--layout", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--scale-search", action="store_true", help="least-squares scales (see quantize_search)")
    args = ap.parse_args()
    layout = json.loads(args.layout.read_text())
    cfg = json.loads(args.config.read_text())
    # Generation defaults neutralised: ScholarAI always sends temperature 0 (greedy), like the MLX
    # evaluations, and MLX applies no repetition penalty. Window sizes match the ctx4k/cs1k library.
    cfg.update(
        context_window_size=4096,
        prefill_chunk_size=1024,
        temperature=0.0,
        top_p=1.0,
        repetition_penalty=1.0,
        presence_penalty=0.0,
        frequency_penalty=0.0,
        tokenizer_files=["tokenizer.json", "tokenizer_config.json"],
    )
    cfg["model_config"].update(context_window_size=4096, prefill_chunk_size=1024)
    print(json.dumps(export(args.src, args.out, layout, cfg, args.label, args.scale_search), indent=2))


if __name__ == "__main__":
    main()
