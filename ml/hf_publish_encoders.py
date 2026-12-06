"""Publish the dynamic-int8 ONNX encoders (``ml/quantize_encoders.py``) as a public Hugging Face
model repository, so the free API instance can download a pinned revision at image build time.

    apps/api/.venv/bin/python ml/hf_publish_encoders.py --dir ~/dev/scholarai-onnx-int8-pc [--dry-run]

The access token is read from ``~/.config/scholarai/hf_token`` (mode 0600, written by the user) and
is never printed. Prints the repository and the immutable commit SHA that
``KB_ONNX_INT8_REVISION`` pins.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import huggingface_hub
from huggingface_hub import CommitOperationAdd, HfApi

TOKEN_FILE = Path.home() / ".config/scholarai/hf_token"
REPO = "faresfadly/scholarai-onnx-int8-encoders"
GITHUB = "https://github.com/faresfadly1/ScholarAI"
RESULTS = Path(__file__).resolve().parents[1] / "apps/api/eval/results"
APACHE = next(
    Path(huggingface_hub.__file__)
    .parents[1]
    .glob("huggingface_hub-*.dist-info/licenses/LICENSE")
)
UPSTREAM = {
    "BAAI/bge-small-en-v1.5": (
        "MIT",
        "Copyright (c) BAAI (Beijing Academy of Artificial Intelligence)",
    ),
    "intfloat/e5-small-v2": ("MIT", "Copyright (c) the intfloat/e5-small-v2 authors"),
    "cross-encoder/ms-marco-MiniLM-L-6-v2": ("Apache-2.0", "the cross-encoder authors"),
}
MIT = """MIT License

{holder}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def card(manifest: dict, parity: dict, dev: dict) -> str:
    rows = "\n".join(
        f"| `{m['file']}` | [{name}](https://huggingface.co/{name}/tree/{m['source_revision']}) "
        f"`{m['source_file']}` @ `{m['source_revision'][:12]}` | {UPSTREAM[name][0]} | "
        f"{m['bytes'] / 2**20:.1f} MB | `{m['sha256'][:16]}…` |"
        for name, m in manifest.items()
    )
    v = parity["vectors"]
    rr = parity["reranker"]
    rt = parity["retrieval_test"]
    vec = "\n".join(
        f"| {name} | {d['query']['cosine_min']:.4f} / {d['query']['cosine_mean']:.4f} | "
        f"{d['passage']['cosine_min']:.4f} / {d['passage']['cosine_mean']:.4f} |"
        for name, d in v.items()
    )
    metrics = "\n".join(
        f"| {k} | {rt['torch'][k]} | {rt['onnx'][k]} |"
        for k in ("precision", "hit", "recall", "mrr", "ndcg")
    )
    return f"""---
license: other
license_name: mit-and-apache-2.0
library_name: onnx
pipeline_tag: feature-extraction
language: [en]
tags: [onnx, int8, sentence-embeddings, cross-encoder, scholarai]
---

# ScholarAI encoders — dynamic int8 ONNX

Dynamic-int8 copies of the three encoders used by [ScholarAI]({GITHUB}), a retrieval-augmented
scholarship assistant: two bi-encoders for dense retrieval and a cross-encoder for reranking. They
let the API run on a free 512 MB instance; the original fp32 exports did not fit.

## Files

| File | Source (pinned revision) | Licence | Size | SHA-256 |
|---|---|---|---:|---|
{rows}

Each file is the publisher's own fp32 ONNX export, quantised with onnxruntime `quantize_dynamic`
(int8 weights, symmetric, one scale per output channel; activations quantised at run time).
Tokenizers are not copied: use the source repository's `tokenizer.json` at the same revision.
Pooling follows each model's Sentence-Transformers configuration (bge: CLS, e5: mean; L2-normalised).
`manifest.json` lists the exact source files, revisions and hashes.

## Measured effect (ScholarAI evaluation set)

Compared with the PyTorch models used in every ScholarAI experiment (`eval/onnx_parity.py`).
Passage vectors in the database remain the PyTorch ones; only queries and reranking use these files.

| Bi-encoder | Query cosine (min / mean) | Passage cosine (min / mean) |
|---|---:|---:|
{vec}

Reranker: identical top-5 order on {rr["identical_top5_order"]} queries; mean absolute logit
difference {rr["mean_abs_logit_diff"]}, max {rr["max_abs_logit_diff"]}.

Per-channel weights were chosen over per-tensor weights on the {dev["cases"]} development
questions only (closer to the PyTorch vectors: bge query cosine min {dev["per_channel"]["bge_query_cosine_min"]}
vs {dev["per_tensor"]["bge_query_cosine_min"]}; no development retrieval metric below PyTorch).
The frozen held-out test had first been run on the per-tensor set (nDCG@5 0.5626 vs 0.5699
for PyTorch, identical top-5 on 3/30), which prompted trying per-channel weights; the choice
itself rests on the development questions, and the test below is reported, not tuned on.

Full retrieval pipeline (hybrid search + reranking) on the {rt["cases"]} frozen held-out test
questions; identical top-5 cited chunks on {rt["identical_top5_citations"]} questions:

| Metric | PyTorch fp32 | This int8 set |
|---|---:|---:|
{metrics}

Peak resident memory of the API during a full question (both models loaded, 30 candidates
reranked one pair at a time): 411 MB with these files, 544 MB with the fp32 exports (macOS
process RSS; measured with the same script).

## Licence

Each file keeps the licence of its source model: MIT for bge-small-en-v1.5 and e5-small-v2
(`LICENSE-MIT-bge-small-en-v1.5`, `LICENSE-MIT-e5-small-v2`), Apache-2.0 for
ms-marco-MiniLM-L-6-v2 (`LICENSE-Apache-2.0`). Modification: int8 quantisation only (see `NOTICE`).
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--parity", type=Path, default=RESULTS / "onnx_parity_int8.json")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    manifest = json.loads((args.dir / "manifest.json").read_text())
    for name, m in manifest.items():  # what is uploaded is what was measured
        f = args.dir / m["file"]
        assert hashlib.sha256(f.read_bytes()).hexdigest() == m["sha256"], f
        assert "per-channel" in m["quantization"], m
    parity = json.loads(args.parity.read_text())
    assert parity["onnx_precision"] == "int8"
    extras = Path(tempfile.mkdtemp(prefix="hf-enc-"))
    (extras / "README.md").write_text(
        card(
            manifest,
            parity,
            json.loads((RESULTS / "onnx_int8_dev_selection.json").read_text()),
        )
    )
    for name, (lic, holder) in UPSTREAM.items():
        if lic == "MIT":
            (extras / f"LICENSE-MIT-{name.split('/')[1]}").write_text(
                MIT.format(holder=holder)
            )
    shutil.copy(APACHE, extras / "LICENSE-Apache-2.0")
    (extras / "NOTICE").write_text(
        "".join(
            f"{m['file']}: int8 dynamic quantisation of {name} ({m['source_file']} at revision "
            f"{m['source_revision']}, {UPSTREAM[name][0]}, {UPSTREAM[name][1]}). Modified by the "
            "ScholarAI project (SENG 378).\n"
            for name, m in manifest.items()
        )
    )
    files = [args.dir / m["file"] for m in manifest.values()] + [
        args.dir / "manifest.json"
    ]
    files += sorted(extras.iterdir())
    print(json.dumps({"card_dir": str(extras), "files": [f.name for f in files]}))
    if args.dry_run:
        return
    api = HfApi(token=TOKEN_FILE.read_text().strip())
    api.create_repo(REPO, repo_type="model", private=False, exist_ok=True)
    info = api.create_commit(
        repo_id=REPO,
        operations=[
            CommitOperationAdd(path_in_repo=f.name, path_or_fileobj=str(f))
            for f in files
        ],
        commit_message="ScholarAI int8 encoders (per-channel dynamic quantisation)",
    )
    print(
        json.dumps(
            {"repo": REPO, "commit": info.oid, "url": f"https://huggingface.co/{REPO}"}
        )
    )


if __name__ == "__main__":
    main()
