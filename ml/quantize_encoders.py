"""Dynamic int8 quantisation of the pinned ONNX encoders for the 512 MB free API instance.

    apps/api/.venv/bin/python ml/quantize_encoders.py OUT_DIR [--per-tensor]   # needs `onnx`

Weights become int8 (symmetric, one scale per output channel unless ``--per-tensor``);
activations are quantised at run time
(onnxruntime ``quantize_dynamic``). Inputs are the exact pinned exports in
``app.genai.onnx_encoders.ONNX_MODELS``; outputs are named ``<model>-int8.onnx`` and listed with
their SHA-256 in ``manifest.json``. Quality is measured, not assumed: ``eval/onnx_parity.py``.
"""

import hashlib
import json
import sys
from pathlib import Path

from onnxruntime.quantization import QuantType, quantize_dynamic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
from app.genai.onnx_encoders import ONNX_MODELS, fetch

out = Path(sys.argv[1])
per_channel = "--per-tensor" not in sys.argv
out.mkdir(parents=True, exist_ok=True)
manifest = {}
for name, (revision, onnx_file, pooling) in ONNX_MODELS.items():
    src, tokenizer, _ = fetch(name)
    dst = out / f"{name.split('/')[1]}-int8.onnx"
    quantize_dynamic(src, dst, weight_type=QuantType.QInt8, per_channel=per_channel)
    manifest[name] = {
        "source_revision": revision,
        "source_file": onnx_file,
        "pooling": pooling,
        "quantization": f"dynamic int8, {'per-channel' if per_channel else 'per-tensor'} weights",
        "file": dst.name,
        "bytes": dst.stat().st_size,
        "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
    }
    print(name, "->", dst.name, dst.stat().st_size // 2**20, "MB")
(out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
