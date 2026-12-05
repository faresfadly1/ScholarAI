"""Rescore preserved generated outputs without rerunning or changing the tests."""

import argparse
import json

from app.genai.evaluation import (
    API_ROOT,
    RESULTS,
    _score_sft,
    _sources_from_prompt,
    _summarize_sft,
    _write,
)
from app.genai.generation import verify_answer
from app.genai.rewrite import parse_json_object


def rescore(name):
    result = json.loads((RESULTS / f"{name}.json").read_text())
    configuration = result["config"]
    root = (API_ROOT / configuration["data_dir"]).resolve()
    split = configuration["split"]
    inputs = [json.loads(line) for line in (root / f"{split}.jsonl").read_text().splitlines()]
    labels = [json.loads(line) for line in (root / f"{split}.meta.jsonl").read_text().splitlines()]
    rows, summary = [], {}
    for row in result["cases"]:
        index = row["position"]
        sample, label = inputs[index], labels[index]
        context = sample["messages"][-2]["content"]
        target = json.loads(sample["messages"][-1]["content"])
        raw = row["output"]
        parsed = parse_json_object(raw)
        checks = verify_answer(parsed, raw, _sources_from_prompt(context))
        rows.append({**row, **_score_sft(parsed, raw, target, label, checks)})
    for variant in configuration["variants"]:
        arm = [row for row in rows if row["variant"] == variant]
        summary[variant] = _summarize_sft(arm)
        for family in sorted({row["family"] for row in arm}):
            summary[f"{variant}|{family}"] = _summarize_sft(
                [row for row in arm if row["family"] == family]
            )
        for overlap, label in ((True, "exact_overlap"), (False, "no_exact_overlap")):
            group = [row for row in arm if row["overlaps_training"] == overlap]
            if group:
                summary[f"{variant}|{label}"] = _summarize_sft(group)
    _write(
        f"{name}_rescored",
        summary,
        rows,
        {
            **configuration,
            "source_experiment": name,
            "scoring": "structured abstention and opening verdict",
        },
        result["n_cases"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "experiment",
        nargs="+",
        choices=[
            "e7_base_vs_finetuned",
            "e7d_independent_test",
            "e7b_context_mismatch_semantic",
            "e7c_overfitting_train_probe",
        ],
    )
    for experiment in parser.parse_args().experiment:
        rescore(experiment)
