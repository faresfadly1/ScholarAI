"""Score the GGUF parity outputs with the same SFT scorer as E7d (corrected), per variant.

    cd apps/api && PYTHONPATH=. .venv/bin/python -m eval.gguf_score > eval/results/gguf/parity_scores.md

Inputs: eval/results/gguf/parity_*.json (first 12 E7d independent-test prompts; MLX base, MLX +
adapter and each exported GGUF). Assessment only: nothing is selected on these prompts.
"""

import json

from app.genai.evaluation import API_ROOT, RESULTS, _score_sft, _sources_from_prompt
from app.genai.generation import verify_answer
from app.genai.rewrite import parse_json_object

DATA = (API_ROOT / "../../ml/data_independent_test").resolve()
METRICS = ("task_success", "json_valid", "citation_f1", "abstain_correct", "fact_exact")


def main():
    inputs = [json.loads(x) for x in (DATA / "test.jsonl").read_text().splitlines()]
    labels = [json.loads(x) for x in (DATA / "test.meta.jsonl").read_text().splitlines()]
    files = sorted((RESULTS / "gguf").glob("parity_*.json"))
    table = {}
    for path in files:
        data = json.loads(path.read_text())
        arms = {"mlx_base": [], "mlx_adapter": [], "gguf": []}
        for row in data["rows"]:
            i = row["index"]
            context = inputs[i]["messages"][-2]["content"]
            target = json.loads(inputs[i]["messages"][-1]["content"])
            for arm in arms:
                raw = row[arm]
                parsed = parse_json_object(raw)
                checks = verify_answer(parsed, raw, _sources_from_prompt(context))
                arms[arm].append(_score_sft(parsed, raw, target, labels[i], checks))
        for arm, scores in arms.items():
            key = data["summary"]["gguf"] if arm == "gguf" else arm
            out = {}
            for m in METRICS:
                vals = [s[m] for s in scores if s.get(m) is not None]
                out[m] = f"{sum(vals):.0f}/{len(vals)}" if m != "citation_f1" else (
                    f"{sum(vals) / len(vals):.3f}" if vals else "—")
            table[key] = {**out, "latency_ms": data["summary"]["mean_latency_ms"][arm]}
    print("| Variant (12 E7d prompts) | " + " | ".join(METRICS) + " | mean latency ms |")
    print("|---|" + "---|" * (len(METRICS) + 1))
    for key, out in table.items():
        print(f"| {key} | " + " | ".join(str(out[m]) for m in METRICS) + f" | {out['latency_ms']} |")


if __name__ == "__main__":
    main()
