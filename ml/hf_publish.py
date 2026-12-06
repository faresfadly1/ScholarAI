"""Publish the two WebLLM (q4f16_1) exports as public Hugging Face model repositories.

    apps/api/.venv/bin/python ml/hf_publish.py --variant base --export DIR --parity JSON
    apps/api/.venv/bin/python ml/hf_publish.py --variant finetuned --export DIR --parity JSON

The access token is read from ``~/.config/scholarai/hf_token`` (mode 0600, written by the user);
it is never printed or stored in the repository. Each run uploads the export unchanged plus a
model card, the Apache-2.0 licence and a NOTICE describing the modifications, then prints the
repository and the immutable commit SHA that the API settings pin (``/resolve/<sha>/``).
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
OWNER = "faresfadly"
GITHUB = "https://github.com/faresfadly1/ScholarAI"
APACHE = next(
    Path(huggingface_hub.__file__)
    .parents[1]
    .glob("huggingface_hub-*.dist-info/licenses/LICENSE")
)

VARIANTS = {
    "base": {
        "repo": "scholarai-qwen2.5-1.5b-base-q4f16_1-MLC",
        "title": "ScholarAI Qwen2.5-1.5B-Instruct (base) — WebLLM q4f16_1",
        "what": (
            "The unmodified instruction model used as ScholarAI's default generator. Source: "
            "`mlx-community/Qwen2.5-1.5B-Instruct-4bit` (Apache-2.0), dequantised to float16 and "
            "re-quantised to MLC `q4f16_1` so that it runs in a browser with WebLLM. These are the "
            "same 4-bit weights used in every ScholarAI evaluation."
        ),
        "training": "None. This repository contains no fine-tuning.",
    },
    "finetuned": {
        "repo": "scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC",
        "title": "ScholarAI Qwen2.5-1.5B-Instruct + QLoRA checkpoint 500 — WebLLM q4f16_1",
        "what": (
            "Qwen2.5-1.5B-Instruct with the ScholarAI QLoRA adapter (checkpoint 500) fused into the "
            "weights. Source: `mlx-community/Qwen2.5-1.5B-Instruct-4bit` (Apache-2.0) plus the "
            "adapter trained for the SENG 378 Generative AI project, fused with MLX, dequantised "
            "to float16 and re-quantised to MLC `q4f16_1` for WebLLM."
        ),
        "training": (
            "QLoRA (MLX), 468 training / 50 validation examples of grounded, cited JSON answers about "
            "scholarship programmes. Student profiles in the data are synthetic (generated); the "
            "only contact details are public institutional addresses copied from official programme "
            "documents. Checkpoint 500 was chosen on an isolated validation pack, without using any "
            "test result. Details: `docs/academic/fine-tuning-report.md` in the project repository."
        ),
    },
}


def tree_sha(folder: Path) -> str:
    sha = hashlib.sha256()
    for p in sorted(folder.iterdir()):
        sha.update(p.name.encode() + hashlib.sha256(p.read_bytes()).digest())
    return sha.hexdigest()


def parity_table(parity: dict, scores_md: str, variant: str) -> str:
    s = parity["summary"]
    ref = "adapter" if variant == "finetuned" else "base"
    lines = [
        "| Measure (first 12 prompts of the independent test split) | MLX reference | This export |",
        "|---|---:|---:|",
        f"| Valid JSON answer | {s['schema_valid'][f'mlx_{ref}']}/{s['n']} | {s['schema_valid']['gguf']}/{s['n']} |",
        f"| Mean latency (ms) | {s['mean_latency_ms'][f'mlx_{ref}']} (MLX, M2) | {s['mean_latency_ms']['gguf']} |",
    ]
    if f"gguf_same_citations_as_{ref}" in s:
        lines.insert(
            3,
            f"| Same cited sources as the MLX output | — | {s[f'gguf_same_citations_as_{ref}']}/{s['n']} |",
        )
    scored = [
        ln
        for ln in scores_md.splitlines()
        if ln.startswith("|")
        and ("Variant" in ln or "---" in ln or parity["summary"]["gguf"][:40] in ln)
    ]
    return "\n".join(lines) + (
        "\n\nScored with the project's E7d scorer:\n\n" + "\n".join(scored)
        if len(scored) > 2
        else ""
    )


RESULTS = Path(__file__).resolve().parents[1] / "apps/api/eval/results"


def validation_table() -> str:
    """Isolated 20-case validation pack (ml/data_isolated_validation): the export was chosen here."""
    rows = [
        ("MLX 4-bit base (reference, M2)", "checkpoint_validation/base.json"),
        (
            "MLX 4-bit + checkpoint 500 (reference, M2)",
            "checkpoint_validation/scholarai-qlora-checkpoint-500.json",
        ),
        (
            "WebLLM base, max-abs scales (published)",
            "webllm_validation/max_abs_base.json",
        ),
        (
            "WebLLM fine-tuned, max-abs scales (published)",
            "webllm_validation/max_abs_finetuned.json",
        ),
        (
            "WebLLM base, least-squares scales (rejected)",
            "webllm_validation/least_squares_base.json",
        ),
        (
            "WebLLM fine-tuned, least-squares scales (rejected)",
            "webllm_validation/least_squares_finetuned.json",
        ),
    ]
    out = ["| Model | Passed | Mean latency (ms) |", "|---|---:|---:|"]
    for label, rel in rows:
        d = json.loads((RESULTS / rel).read_text())
        out.append(
            f"| {label} | {d['success_count']}/{d['n']} | {d['mean_latency_ms']:.0f} |"
        )
    return "\n".join(out)


def card(
    variant: str, export: Path, parity: dict, scores_md: str, export_sha: str
) -> str:
    v = VARIANTS[variant]
    cfg = json.loads((export / "mlc-chat-config.json").read_text())
    base_note = (
        "\n* Known issue (base export): with greedy decoding it repeated text until the 500-token limit"
        " on 5 of the 12 test prompts above (once in the 20 validation cases). ScholarAI caps the"
        " length and rejects answers that are not valid, verifiable JSON."
        if variant == "base"
        else ""
    )
    return f"""---
license: apache-2.0
base_model: Qwen/Qwen2.5-1.5B-Instruct
library_name: mlc-llm
pipeline_tag: text-generation
language: [en]
tags: [web-llm, mlc-llm, webgpu, q4f16_1, scholarai]
---

# {v["title"]}

{v["what"]}

Built for [ScholarAI]({GITHUB}), a retrieval-augmented scholarship assistant. In the free
deployment the server retrieves and reranks evidence, builds the prompt and verifies every answer;
this model only generates text, in the visitor's browser (WebGPU, `shader-f16`).

## Files and format

* MLC `q4f16_1`: 4-bit symmetric groups of 32 with float16 scales; Qwen2 fused `c_attn` and
  `gate_up_proj`. Tensor order, shapes and shards follow the official
  `mlc-ai/Qwen2.5-1.5B-Instruct-q4f16_1-MLC` `tensor-cache.json`, so the prebuilt WebLLM library
  `Qwen2-1.5B-Instruct-q4f16_1_cs1k-webgpu.wasm` (v0_2_87) runs it unchanged.
* MLC's standard max-abs scales (`ml/export_webllm.py`); the converter checks every shape,
  dtype, offset and the half-step error bound. A least-squares scale search was also exported
  and rejected on the isolated validation pack (see below).
* Context window {cfg.get("context_window_size")}, prefill chunk {cfg.get("prefill_chunk_size")}.
  Generation defaults are neutral (temperature 0, top-p 1, no repetition penalty), matching how
  ScholarAI evaluated the MLX model.
* Export tree SHA-256 (file names + contents): `{export_sha}`.

## Training

{v["training"]}

## Choice of export (isolated validation pack)

Two exports of each model were compared on the project's isolated 20-case validation pack
(two programmes absent from all training and test data; greedy decoding; same prompt). The
export with MLC's standard scales matched or exceeded the MLX reference and was published.
WebLLM latencies were measured through a local test page on a laptop that was also running other
work, and include queueing; treat them as indicative only.

{validation_table()}

## Evaluation of this export

Measured in Chrome on an Apple M2 (WebGPU), greedy decoding, against the MLX outputs used in the
project's evaluation:

{parity_table(parity, scores_md, variant)}

4-bit re-quantisation changes some tokens, so outputs are close to, not identical with, the MLX
model. The project's full evaluation (retrieval, citations, abstention) is documented in the
repository's `docs/academic/evaluation-report.md`.

## Limitations and intended use

* A 1.5B model: it can misread evidence, omit details or produce contradictory text. ScholarAI
  shows the cited sources and rejects citations that do not exist; users must confirm facts on
  the official programme page.
* It must not be used to predict scholarship admission or to invent deadlines or opportunities.
* English only was evaluated.{base_note}

## Licence and modifications

Apache-2.0, as the original Qwen2.5-1.5B-Instruct. Modified by the ScholarAI project:
format conversion and re-quantisation{" and fusion of a fine-tuned LoRA adapter" if variant == "finetuned" else ""}. See `NOTICE`.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=VARIANTS, required=True)
    ap.add_argument("--export", type=Path, required=True)
    ap.add_argument("--parity", type=Path, required=True)
    ap.add_argument(
        "--scores", type=Path, required=True, help="eval/results/gguf/parity_scores.md"
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="write the staging folder only"
    )
    args = ap.parse_args()
    v = VARIANTS[args.variant]
    assert args.export.name == v["repo"], (args.export.name, v["repo"])
    export_sha = tree_sha(args.export)
    parity = json.loads(args.parity.read_text())
    extras = Path(
        tempfile.mkdtemp(prefix="hf-card-")
    )  # small files only; weights uploaded in place
    (extras / "README.md").write_text(
        card(args.variant, args.export, parity, args.scores.read_text(), export_sha)
    )
    shutil.copy(APACHE, extras / "LICENSE")
    (extras / "NOTICE").write_text(
        "This model is a modified version of Qwen2.5-1.5B-Instruct (Copyright Alibaba Cloud, "
        "Apache-2.0), via mlx-community/Qwen2.5-1.5B-Instruct-4bit.\n"
        "Modifications by the ScholarAI project (SENG 378): conversion to MLC q4f16_1"
        + (
            ", fusion of the ScholarAI QLoRA adapter (checkpoint 500)"
            if args.variant == "finetuned"
            else ""
        )
        + ".\n"
    )
    files = sorted(args.export.iterdir()) + sorted(extras.iterdir())
    print(
        json.dumps(
            {
                "card_dir": str(extras),
                "files": len(files),
                "export_tree_sha256": export_sha,
            }
        )
    )
    if args.dry_run:
        return
    api = HfApi(token=TOKEN_FILE.read_text().strip())
    repo_id = f"{OWNER}/{v['repo']}"
    api.create_repo(repo_id, repo_type="model", private=False, exist_ok=True)
    info = api.create_commit(
        repo_id=repo_id,
        operations=[
            CommitOperationAdd(path_in_repo=f.name, path_or_fileobj=str(f))
            for f in files
        ],
        commit_message=f"ScholarAI {args.variant} q4f16_1 export {export_sha[:12]}",
    )
    print(
        json.dumps(
            {
                "repo": repo_id,
                "commit": info.oid,
                "url": f"https://huggingface.co/{repo_id}",
            }
        )
    )


if __name__ == "__main__":
    main()
