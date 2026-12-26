"""Assemble the university submission folder, its ZIP and SHA-256 checksums.

    apps/api/.venv/bin/python scripts/build_submission.py [--checkpoint PATH] [--out DIR]

Builds ``<out>/ScholarAI-2.0-<commit>/`` from the committed tree (``git archive HEAD``), so the
working tree must be clean. The technical report PDF is rendered from its Markdown source. Model
weights are not in git: the selected adapter (checkpoint 500) is copied from its archive, and the
published WebLLM/ONNX models are referenced by pinned Hugging Face revision. No secrets, private
documents or backups are included.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = "https://github.com/faresfadly1/ScholarAI"
CHECKPOINT = Path.home() / (
    "Documents/Codex/2026-12-01/deploy-4-trigger-duration-deploy-use/"
    "scholarai-artifacts/scholarai-checkpoint-500.zip"
)
HF_MODELS = [
    (
        "Base model, WebLLM q4f16_1",
        "faresfadly/scholarai-qwen2.5-1.5b-base-q4f16_1-MLC",
        "7e9156b324dad5b20b27dbfeea210b98709012c8",
    ),
    (
        "Fine-tuned model (checkpoint 500, fused), WebLLM q4f16_1",
        "faresfadly/scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC",
        "b3b5033267da072fbe63d05fada7ef1050c635e0",
    ),
    (
        "Retrieval encoders, ONNX int8",
        "faresfadly/scholarai-onnx-int8-encoders",
        "9fbfcfe2d82c9777a9a0f59e91ae975329de5c30",
    ),
]

# (section folder, [(source relative to the repo, name in the package)])
DOCS = {
    "03-evaluation": [
        ("docs/academic/evaluation-report.md", None),
        ("apps/api/eval/results", "results"),
        ("apps/api/eval/questions.yaml", "datasets/questions.yaml"),
        ("apps/api/eval/retrieval_test.yaml", "datasets/retrieval_test.yaml"),
        ("apps/api/eval/labelled_cases", "datasets/labelled_cases"),
        ("apps/api/eval/real_sources", "datasets/real_sources"),
        ("apps/api/eval/independent_catalog", "datasets/independent_catalog"),
    ],
    "04-fine-tuning": [
        ("docs/academic/fine-tuning-report.md", None),
        ("docs/academic/takeover-evidence.md", None),
        ("ml/config", "config"),
        ("ml/data", "data"),
        ("ml/data_independent_test", "data_independent_test"),
        ("ml/data_isolated_validation", "data_isolated_validation"),
        ("ml/runs", "runs"),
        ("ml/train.sh", None),
        ("ml/validate_checkpoints.sh", None),
        ("ml/export_webllm.py", None),
        ("apps/api/app/genai/sft_dataset.py", None),
    ],
    "05-architecture": [
        ("apps/api/eval/results/charts/architecture.png", None),
        ("apps/api/eval/results/charts/architecture_v2.png", None),
        ("apps/api/eval/results/charts/deployment_v203.png", None),
        ("docs/architecture", "notes"),
    ],
    "06-database": [("docs/database/schema.md", None)],
    "07-documentation": [
        ("README.md", None),
        ("docs/academic/live-demo-guide.md", None),
        ("docs/academic/demo-evidence", "demo-evidence"),
        ("docs/academic/source-documents.md", None),
        ("docs/academic/requirements-matrix.md", None),
        ("docs/academic/testing-report-2.0.md", None),
        ("docs/academic/final-submission-checklist.md", None),
        ("docs/academic/student-study-guide.md", None),
        ("docs/screenshots", "screenshots"),
    ],
    "08-deployment": [
        ("docs/deployment/free-webgpu-2.0.md", None),
        ("docs/deployment/cutover-2.0.md", None),
        ("docs/deployment/render.md", None),
        ("docs/deployment/acceptance", "acceptance"),
    ],
}


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", ROOT, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(
            src,
            dst,
            ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", ".progress"),
        )
    else:
        shutil.copy2(src, dst)


def relink(pkg: Path) -> None:
    """Point the relative links of the copied Markdown at the package, or at GitHub if not included."""
    placed = {
        ROOT / rel: pkg / section / (name or Path(rel).name)
        for section, items in DOCS.items()
        for rel, name in items
    }
    report = ROOT / "docs/academic/technical-report.md"
    placed[report] = pkg / "02-technical-report" / report.name

    def target(link: Path) -> str | Path:
        for src, dst in placed.items():
            if link == src or src in link.parents:
                hit = dst / link.relative_to(src)
                if hit.exists():
                    return hit
        kind = "tree" if link.is_dir() else "blob"
        return f"{REPO_URL}/{kind}/main/{link.relative_to(ROOT).as_posix()}"

    for src, dst in placed.items():
        for page in sorted(dst.rglob("*.md")) if dst.is_dir() else [dst]:
            if page.suffix != ".md":
                continue
            origin = (src / page.relative_to(dst) if dst.is_dir() else src).parent

            def fix(m: re.Match, origin=origin, page=page) -> str:
                path, _, anchor = m[1].partition("#")
                if not path or re.match(r"[a-z]+:", path):
                    return m[0]
                link = Path(os.path.normpath(origin / path))
                if not link.exists():
                    sys.exit(f"broken link in {page.name}: {m[1]}")
                new = target(link)
                if isinstance(new, Path):
                    new = Path(os.path.relpath(new, page.parent)).as_posix()
                return f"]({new}{'#' + anchor if anchor else ''})"

            page.write_text(re.sub(r"\]\(([^)\s]+)\)", fix, page.read_text()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    ap.add_argument(
        "--out", type=Path, default=Path.home() / "ScholarAI-final-submission"
    )
    args = ap.parse_args()

    if git("status", "--porcelain"):
        sys.exit("commit or remove local changes first: the package must match HEAD")
    commit = git("rev-parse", "HEAD")
    short = commit[:7]
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    pkg = args.out / f"ScholarAI-2.0-{short}"
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)

    # 01 source: exactly the committed tree.
    src = pkg / "01-source"
    src.mkdir()
    subprocess.run(
        [
            "git",
            "-C",
            ROOT,
            "archive",
            "--format=zip",
            "--prefix=ScholarAI/",
            "-o",
            src / f"ScholarAI-source-{short}.zip",
            commit,
        ],
        check=True,
    )
    tags = git("tag", "--points-at", commit) or "(none)"
    (src / "REPOSITORY.txt").write_text(
        f"Repository: {REPO_URL}\nBranch: {branch}\nCommit: {commit}\nTags: {tags}\n"
        "The ZIP is `git archive` of this commit (no model weights, no secrets).\n"
    )

    # 02 report: rendered from the committed Markdown.
    rep = pkg / "02-technical-report"
    rep.mkdir()
    shutil.copy2(ROOT / "docs/academic/technical-report.md", rep)
    env = {
        **os.environ,
        "DYLD_FALLBACK_LIBRARY_PATH": os.environ.get(
            "DYLD_FALLBACK_LIBRARY_PATH", "/opt/homebrew/lib"
        ),
    }
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            "render_report.py",
            rep / "ScholarAI-2.0-Technical-Report.pdf",
        ],
        cwd=ROOT / "ml",
        env=env,
        check=True,
    )

    for section, items in DOCS.items():
        for rel, name in items:
            s = ROOT / rel
            copy(s, pkg / section / (name or s.name))

    # Fine-tuning artifacts: the selected adapter archive and the published models.
    ft = pkg / "04-fine-tuning"
    if not args.checkpoint.is_file():
        sys.exit(f"checkpoint archive not found: {args.checkpoint}")
    shutil.copy2(args.checkpoint, ft / args.checkpoint.name)
    lines = ["# Published model artifacts (public, pinned revisions)", ""]
    for label, repo, rev in HF_MODELS:
        lines.append(
            f"- {label}: https://huggingface.co/{repo}/tree/{rev} (revision `{rev}`)"
        )
    lines += [
        "",
        (
            f"Selected LoRA adapter: `{args.checkpoint.name}` (SHA-256 "
            f"`{sha256(args.checkpoint)}`), QLoRA checkpoint 500 of run `ml/runs/20261205-214928`."
        ),
    ]
    (ft / "MODELS.md").write_text("\n".join(lines) + "\n")

    # Source documents: four of the six official files do not open while the publisher's website is closed.
    manifest = (ROOT / "apps/api/knowledge/sources.yaml").read_text()
    names = re.findall(r"^    file: (\S+)", manifest, re.MULTILINE)
    hashes = re.findall(r"^    sha256: \"?(\w{64})", manifest, re.MULTILINE)
    for name, digest in zip(names, hashes, strict=True):
        raw = ROOT / "apps/api/knowledge/raw" / name
        if sha256(raw) != digest:
            sys.exit(f"source document differs from sources.yaml: {name}")
        copy(raw, pkg / "09-source-documents" / name)
    shutil.copy2(
        ROOT / "docs/academic/source-documents.md",
        pkg / "09-source-documents/README.md",
    )

    relink(pkg)

    (pkg / "INDEX.md").write_text(
        f"""# ScholarAI 2.0 — final project submission

Commit `{commit}` ({branch}). Public application: https://scholarai-indol.vercel.app/

| Required deliverable (specification p. 1) | Location in this folder |
|---|---|
| Complete source code | `01-source/` (ZIP of the commit) and {REPO_URL} |
| README with setup instructions | `07-documentation/README.md`, `07-documentation/live-demo-guide.md` |
| Technical report (5–8 pages) | `02-technical-report/ScholarAI-2.0-Technical-Report.pdf` |
| Evaluation datasets and results | `03-evaluation/` (report, `datasets/`, raw JSON/CSV in `results/`, `results/tables.md`, charts) |
| Fine-tuning code and artifacts | `04-fine-tuning/` (report, config, training data, run log and metrics, adapter archive, model links) |
| Application demo instructions | `07-documentation/live-demo-guide.md`, recorded answers in `07-documentation/demo-evidence/` |

**Fastest check, nothing to install:** open the public application in Chrome or Edge on a computer
with a graphics processor, create an account, and ask a question in *Assistant*. The first answer
downloads the language model once (about 0.9 GB). Every other part works without that download.
For a first try choose *Fine-tuned (QLoRA)* under *Model*: in the browser the base model, which is the
default, often repeats itself. Tested questions are in `07-documentation/live-demo-guide.md`.

**Run it on your own computer:** unpack `01-source/`, copy the six files of `09-source-documents/`
to `apps/api/knowledge/raw/`, and follow `07-documentation/live-demo-guide.md` (one-time setup).

Also: architecture diagrams (`05-architecture/`), database documentation (`06-database/`),
compliance matrix and testing report (`07-documentation/`), deployment, backup and rollback
(`08-deployment/`), and the six official documents behind the answers (`09-source-documents/`).
Every file is listed with its SHA-256 in `SHA256SUMS.txt`.
"""
    )

    files = sorted(p for p in pkg.rglob("*") if p.is_file())
    sums = "".join(f"{sha256(p)}  {p.relative_to(pkg)}\n" for p in files)
    (pkg / "SHA256SUMS.txt").write_text(sums)

    zpath = args.out / f"{pkg.name}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(pkg.rglob("*")):
            if p.is_file():
                z.write(p, Path(pkg.name) / p.relative_to(pkg))
    (args.out / f"{zpath.name}.sha256").write_text(f"{sha256(zpath)}  {zpath.name}\n")
    print(f"package: {pkg} ({len(files) + 1} files)")
    print(f"zip: {zpath} ({zpath.stat().st_size / 1e6:.1f} MB) sha256 {sha256(zpath)}")


if __name__ == "__main__":
    main()
