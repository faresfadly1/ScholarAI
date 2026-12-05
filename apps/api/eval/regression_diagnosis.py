"""Diagnose the fine-tuned model's end-to-end factual regression (reads committed files only).

    cd apps/api && uv run python eval/regression_diagnosis.py > eval/results/regression_diagnosis.md

Checks (each a measurable hypothesis):
  * memorised answer template — share of training targets and of E5/E6 answers using the
    single-quote template, and correctness with vs without it;
  * context mismatch — which source types (S/D/A) appear in training prompts vs live E5/E6 contexts,
    and which source types each arm cites;
  * decoding — identical greedy settings; output length and JSON validity per arm.
Overfitting is assessed separately (E7c train probe; checkpoint trend on the isolated pack).
"""

import collections
import json
import re
from pathlib import Path

API = Path(__file__).resolve().parents[1]
RES = API / "eval/results"
TEMPLATE = re.compile(r"The official guideline states \(", re.I)
CITE = re.compile(r"\b([SDA])\d+\b")


def main():
    train = [json.loads(x) for x in (API / "../../ml/data/train.jsonl").read_text().splitlines()]
    t_tmpl = sum(bool(TEMPLATE.search(e["messages"][-1]["content"])) for e in train)
    prompt_types = collections.Counter()
    for e in train:
        user = e["messages"][-2]["content"]
        for kind in "SDA":
            if re.search(rf"\[{kind}\d", user):
                prompt_types[kind] += 1
    print("# Fine-tuned end-to-end regression — diagnosis\n")
    print("## Training data (ml/data/train.jsonl, 468 examples)\n")
    print(f"* targets using the single-quote template: {t_tmpl} / {len(train)}")
    print(f"* prompts containing document sources S#: {prompt_types['S']}, catalog records D#: "
          f"{prompt_types['D']}, external-API records A#: {prompt_types['A']}\n")

    d = json.loads((RES / "e5_e6_basic_vs_advanced_rag_end_to_end.json").read_text())
    arms = collections.defaultdict(list)
    for r in d["cases"]:
        arms[r["config"]].append(r)
    by_id = collections.defaultdict(dict)
    for r in d["cases"]:
        by_id[r["id"]][r["config"]] = r
    print("## E5/E6 live contexts (56 cases)\n")
    ctx = collections.Counter()
    for r in arms["advanced_rag|finetuned_model"]:
        for s in r["sources"]:
            ctx[s["id"][0]] += 1
    n = len(arms["advanced_rag|finetuned_model"])
    print(f"* mean sources per case: S {ctx['S'] / n:.1f}, D {ctx['D'] / n:.1f}, A {ctx['A'] / n:.1f} "
          "(training fact prompts contained S only)\n")
    print("| arm | answers using template | correct with template | correct without | "
          "cites D# | cites A# | mean output chars | JSON valid |\n|---|---|---|---|---|---|---|---|")
    for arm in ["advanced_rag|base_model", "advanced_rag|finetuned_model"]:
        rows = [r for r in arms[arm] if r["behavior"] == "answer"]
        tm = [r for r in rows if TEMPLATE.search(r["raw_output"] or "")]
        nt = [r for r in rows if r not in tm]
        acc = lambda rs: f"{sum(r['correct'] == 1 for r in rs)}/{len(rs)}" if rs else "—"  # noqa: E731
        cd = sum(any(c == "D" for c in CITE.findall(r["raw_output"] or "")) for r in rows)
        ca = sum(any(c == "A" for c in CITE.findall(r["raw_output"] or "")) for r in rows)
        chars = sum(len(r["raw_output"] or "") for r in rows) / max(len(rows), 1)
        jv = sum(bool(r.get("json_valid")) for r in arms[arm])
        print(f"| {arm} | {len(tm)}/{len(rows)} | {acc(tm)} | {acc(nt)} | {cd} | {ca} | {chars:.0f} | {jv}/{len(arms[arm])} |")
    print()
    lost = sorted(i for i, v in by_id.items()
                  if v["advanced_rag|base_model"].get("correct") == 1
                  and v["advanced_rag|finetuned_model"].get("correct") == 0)
    print(f"## Fine-tuned losses vs advanced base ({len(lost)} cases)\n")
    print("| case | type | template? | fine-tuned cites | answer start |\n|---|---|---|---|---|")
    for i in lost:
        f = by_id[i]["advanced_rag|finetuned_model"]
        raw = f["raw_output"] or ""
        print(f"| {i} | {f['type']} | {'yes' if TEMPLATE.search(raw) else 'no'} | "
              f"{','.join(sorted(set(CITE.findall(raw))))} | "
              f"{(f.get('answer') or raw)[:110].replace('|', '/')} |")


if __name__ == "__main__":
    main()
