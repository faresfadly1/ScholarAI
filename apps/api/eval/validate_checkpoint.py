"""Evaluate one adapter on the frozen selection pack. Writes JSON only after all cases."""

import argparse
import json
import statistics
from pathlib import Path

import yaml

from app.genai.evaluation import _sha256, norm
from app.genai.generation import build_messages, parse_structured_answer, verify_answer
from app.genai.llm import adapter_path, generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--variant", choices=["finetuned", "base"], default="finetuned")
    parser.add_argument("--label", default="", help="runtime / export description to record")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists. Choose a new file to preserve prior evidence.")
    adapter = adapter_path()
    if not adapter and args.variant == "finetuned":
        parser.error("Set LLM_FINETUNED_ADAPTER to the candidate adapter directory.")
    pack_path = Path(__file__).resolve().parents[3] / "ml/data_isolated_validation/cases.yaml"
    pack = yaml.safe_load(pack_path.read_text())
    sources = [
        {"id": source_id, "type": "document", "label": source["title"], "text": source["text"]}
        for source_id, source in pack["sources"].items()
    ]
    rows = []
    for case in pack["cases"]:
        messages, prompt = build_messages("advanced", case["question"], sources, None)
        gen = generate(messages, variant=args.variant, max_tokens=500)
        output = parse_structured_answer(gen.text)
        checks = verify_answer(output, gen.text, sources, case["question"])
        answer = norm((output or {}).get("answer", ""))
        abstains = bool(output and output["insufficient_evidence"])
        cites = set(checks["citations"])
        if case.get("abstain", False):
            content_ok = abstains and not (output or {}).get("key_facts")
        else:
            content_ok = (
                not abstains
                and set(case["cites"]).issubset(cites)
                and all(any(norm(term) in answer for term in group) for group in case["terms"])
            )
        rows.append(
            {
                "id": case["id"],
                "output": gen.text,
                "latency_ms": gen.latency_ms,
                "checks": checks,
                "success": bool(output and content_ok and not checks["invalid_citations"]),
            }
        )
        print(case["id"], rows[-1]["success"], flush=True)
    with args.output.open("x") as output_file:
        json.dump(
            {
                "validation_version": pack["version"],
                "validation_sha256": _sha256(pack_path),
                "variant": args.variant,
                "adapter_sha256": _sha256(Path(adapter) / "adapters.safetensors")
                if args.variant == "finetuned"
                and (Path(adapter) / "adapters.safetensors").is_file()
                else None,
                "adapter": str(adapter) if args.variant == "finetuned" else None,
                "label": args.label,
                "prompt": prompt,
                "model": gen.model,
                "temperature": 0,
                "seed": 7,
                "max_tokens": 500,
                "n": len(rows),
                "success_count": sum(row["success"] for row in rows),
                "mean_latency_ms": round(statistics.mean(row["latency_ms"] for row in rows), 1),
                "cases": rows,
            },
            output_file,
            indent=2,
            ensure_ascii=False,
        )


if __name__ == "__main__":
    main()
