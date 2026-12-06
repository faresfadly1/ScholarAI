"""Rescore preserved generated outputs without rerunning or changing the tests."""

import argparse
import json
import math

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
    training = [
        json.loads(line)
        for line in (API_ROOT / "../../ml/data/train.jsonl").read_text().splitlines()
    ]
    training_targets = {item["messages"][-1]["content"] for item in training}
    training_questions = {
        item["messages"][-2]["content"].rsplit("QUESTION:", 1)[-1].strip().casefold()
        for item in training
    }
    for row in result["cases"]:
        index = row["position"]
        sample, label = inputs[index], labels[index]
        context = sample["messages"][-2]["content"]
        target = json.loads(sample["messages"][-1]["content"])
        raw = row["output"]
        parsed = parse_json_object(raw)
        checks = verify_answer(parsed, raw, _sources_from_prompt(context))
        rows.append(
            {
                **row,
                **_score_sft(parsed, raw, target, label, checks),
                "exact_train_target": sample["messages"][-1]["content"] in training_targets,
                "exact_train_question": (
                    context.rsplit("QUESTION:", 1)[-1].strip().casefold() in training_questions
                ),
            }
        )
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
        target_clean = [row for row in arm if not row["exact_train_target"]]
        if target_clean:
            summary[f"{variant}|no_exact_target_overlap"] = _summarize_sft(target_clean)
    paired = {}
    if set(configuration["variants"]) == {"base", "finetuned"}:
        arms = {
            variant: {row["position"]: row for row in rows if row["variant"] == variant}
            for variant in configuration["variants"]
        }
        for subset_name, population in (
            ("all", list(arms["base"])),
            (
                "no_exact_target_overlap",
                [i for i, r in arms["base"].items() if not r["exact_train_target"]],
            ),
            (
                "no_exact_overlap",
                [i for i, r in arms["base"].items() if not r["overlaps_training"]],
            ),
        ):
            base_wins = sum(
                arms["base"][i]["task_success"] > arms["finetuned"][i]["task_success"]
                for i in population
            )
            finetuned_wins = sum(
                arms["finetuned"][i]["task_success"] > arms["base"][i]["task_success"]
                for i in population
            )
            discordant = base_wins + finetuned_wins
            p = min(
                1.0,
                2
                * sum(math.comb(discordant, i) for i in range(min(base_wins, finetuned_wins) + 1))
                / 2**discordant,
            )
            paired[subset_name] = {
                "n": len(population),
                "base_only": base_wins,
                "finetuned_only": finetuned_wins,
                "mcnemar_exact_p": p,
            }
    _write(
        f"{name}_rescored",
        summary,
        rows,
        {
            **configuration,
            "source_experiment": name,
            "scoring": "structured abstention and opening verdict",
            "paired_task_success": paired,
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
