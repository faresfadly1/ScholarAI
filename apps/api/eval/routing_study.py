"""Derive task-aware routing rules from VALIDATION data only, and select the checkpoint.

    cd apps/api && uv run python eval/routing_study.py > eval/results/routing_study.md

Inputs (validation only — never E7/E7d, the 56-case evaluation set or the held-out retrieval set):
  * eval/results/checkpoint_validation/{checkpoint-300,checkpoint-400,
    scholarai-qlora-checkpoint-500,checkpoint-600,base}.json — isolated 20-case pack;
  * eval/results/e8a_routing_validation_sft_valid.json — SFT validation split (50), base vs the
    selected checkpoint. Caveat: 41/50 of its questions also occur in training, which favours the
    fine-tuned model; the rule therefore also requires the isolated pack not to disagree.

Pre-registered decision rules (written before the validation outputs were read):
  1. Checkpoint: highest success count on the isolated pack; ties -> the earlier checkpoint
     (fewer updates, less memorisation). Report every candidate.
  2. Routing: a task family goes to the fine-tuned model only if (a) its task_success on the SFT
     validation rows of that family is higher than base, and (b) on the matching isolated-pack
     category (fact/compare for answer families, abstain for out_of_scope_risk) the fine-tuned
     success is not lower than base. Otherwise the family uses the base model (ties -> base).
Writes app/genai/routing_rules.json, which app/genai/routing.py loads.
"""

import json
import statistics
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API))
from app.genai.routing import FAMILIES, task_family  # noqa: E402

RES = API / "eval/results"
CKPTS = ["checkpoint-300", "checkpoint-400", "scholarai-qlora-checkpoint-500", "checkpoint-600"]
PACK_CATEGORY = {"ec": "fact", "relic": "fact", "both": "compare", "unknown": "abstain"}
FAMILY_TO_PACK = {
    "fact": ["fact", "compare"],
    "conflict": ["fact", "compare"],
    "eligibility": ["fact", "compare"],
    "chances": ["abstain"],
    "out_of_scope_risk": ["abstain"],
}


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def pack_by_category(data):
    out = {}
    for row in data["cases"]:
        cat = PACK_CATEGORY[row["id"].split("-")[0]]
        out.setdefault(cat, []).append(bool(row["success"]))
    return out


def main():
    print("# Routing and checkpoint study (validation data only)\n")
    pack = {name: load(RES / "checkpoint_validation" / f"{name}.json") for name in CKPTS + ["base"]}
    print("## Isolated validation pack (20 cases) — checkpoints\n")
    print(
        "| candidate | success | fact (12) | compare (4) | abstain (4) | valid JSON | mean latency ms |"
    )
    print("|---|---|---|---|---|---|---|")
    best = None
    for name in ["base"] + CKPTS:
        d = pack[name]
        if not d:
            print(f"| {name} | not run | | | | | |")
            continue
        cats = pack_by_category(d)
        jv = sum(bool(r["checks"].get("json_valid")) for r in d["cases"])
        print(
            f"| {name} | {d['success_count']}/{d['n']} | "
            + " | ".join(
                f"{sum(cats.get(c, []))}/{len(cats.get(c, []))}"
                for c in ("fact", "compare", "abstain")
            )
            + f" | {jv}/{d['n']} | {d['mean_latency_ms']:.0f} |"
        )
        if name != "base" and (best is None or d["success_count"] > pack[best]["success_count"]):
            best = name
    print(f"\nSelected checkpoint by rule 1: **{best}**\n")

    sft = load(RES / "e8a_routing_validation_sft_valid.json")
    rules, evidence = {}, {}
    if sft:
        rows = {"base": [], "finetuned": []}
        for r in sft["cases"]:
            r = {**r, "router_family": task_family(r["question"])}
            rows[r["variant"]].append(r)
        print("## SFT validation split (50) by router family\n")
        print(
            "| router family | n | base task_success | fine-tuned task_success | base abstain_correct "
            "| fine-tuned abstain_correct | base JSON | fine-tuned JSON |"
        )
        print("|---|---|---|---|---|---|---|---|")
        for fam in FAMILIES:
            b = [r for r in rows["base"] if r["router_family"] == fam]
            f = [r for r in rows["finetuned"] if r["router_family"] == fam]
            if not b:
                print(f"| {fam} | 0 | — | — | — | — | — | — |")
                continue
            mean = lambda rs, k: statistics.mean(float(r[k]) for r in rs if r.get(k) is not None)  # noqa: E731
            bs, fs = (
                sum(bool(r["task_success"]) for r in b),
                sum(bool(r["task_success"]) for r in f),
            )
            print(
                f"| {fam} | {len(b)} | {bs}/{len(b)} | {fs}/{len(f)} | {mean(b, 'abstain_correct'):.2f} | "
                f"{mean(f, 'abstain_correct'):.2f} | {mean(b, 'json_valid'):.2f} | {mean(f, 'json_valid'):.2f} |"
            )
            ckpt = pack.get(best) if best else None
            pack_ok = True
            if ckpt and pack["base"]:
                cb, cf = pack_by_category(pack["base"]), pack_by_category(ckpt)
                pack_ok = all(sum(cf.get(c, [])) >= sum(cb.get(c, [])) for c in FAMILY_TO_PACK[fam])
            rules[fam] = "finetuned" if fs > bs and pack_ok else "base"
            evidence[fam] = {
                "n": len(b),
                "base_success": bs,
                "finetuned_success": fs,
                "isolated_pack_not_worse": pack_ok,
            }
        agree = sum(
            r["router_family"]
            == {
                "fact": "fact",
                "eligibility": "eligibility",
                "abstain": "out_of_scope_risk",
                "chances": "chances",
                "conflict": "conflict",
            }[r["family"]]
            for r in rows["base"]
        )
        print(
            f"\nRouter family agrees with the dataset family label on {agree}/{len(rows['base'])} questions.\n"
        )
    print("## Derived routing table (rule 2)\n")
    for fam in FAMILIES:
        print(f"* {fam}: **{rules.get(fam, 'base (no validation rows)')}**")
    out = {
        "source": "eval/routing_study.py (validation data only)",
        "selected_checkpoint": best,
        "routing": {f: rules.get(f, "base") for f in FAMILIES},
        "evidence": evidence,
    }
    (API / "app/genai/routing_rules.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
