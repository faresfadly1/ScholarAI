"""Checkpoint selection and task-aware routing rules from UNCONTAMINATED validation data only.

    cd apps/api && uv run python eval/routing_study.py > eval/results/routing_study.md

Validation data. The SFT validation split was audited (eval/leakage_analysis.py, set "valid"): 46/50
rows are near-duplicates of training questions and 4/50 share a training fact — 0 are clean, so it
is NOT used. The only uncontaminated validation data is the isolated 20-case pack
(ml/data_isolated_validation: two Erasmus Mundus programmes absent from all training, validation and
test inputs): 12 single-programme fact questions, 4 two-programme comparisons, 4 abstentions.
Results: eval/results/checkpoint_validation/<candidate>.json (base and checkpoints 300–600).

Pre-registered rules (committed before any of these validation outputs were read):
  1. Checkpoint: highest success on the pack; ties -> the earlier checkpoint.
  2. Routing table (selected checkpoint vs base, pack categories only):
       fact              <- pack "fact" cases (12)
       conflict          <- pack "compare" cases (4)  (multi-source comparison)
       out_of_scope_risk <- pack "abstain" cases (4)
       eligibility, chances <- no uncontaminated validation evidence -> base
     A family is routed to the fine-tuned model only if its success on the mapped category is
     strictly higher than base; ties -> base.
  3. If the table routes no family to the fine-tuned model, "routed" equals "base" and is reported
     as such (no separate routed arm is claimed).
  4. Production default, decided on the frozen held-out set (E8c) after rules 1–3 are frozen:
     highest answer correctness; ties -> lower unsupported-number (grounding) rate; a routed
     configuration is adopted only if it is strictly better than both single models on correctness,
     or equal on correctness and strictly better on grounding. Abstention, which the all-answerable
     held-out set cannot measure, is reported from the 56 development cases (E8b, not independent).
Writes app/genai/routing_rules.json, which app/genai/routing.py loads.
"""

import json
from pathlib import Path

API = Path(__file__).resolve().parents[1]
RES = API / "eval/results"
CKPTS = ["checkpoint-300", "checkpoint-400", "scholarai-qlora-checkpoint-500", "checkpoint-600"]
PACK_CATEGORY = {"ec": "fact", "relic": "fact", "both": "compare", "unknown": "abstain"}
FAMILY_TO_PACK = {"fact": "fact", "conflict": "compare", "out_of_scope_risk": "abstain"}
FAMILIES = ("chances", "eligibility", "out_of_scope_risk", "conflict", "fact")


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def by_category(data):
    out = {}
    for row in data["cases"]:
        out.setdefault(PACK_CATEGORY[row["id"].split("-")[0]], []).append(bool(row["success"]))
    return out


def main():
    print("# Checkpoint and routing study (uncontaminated validation pack only)\n")
    leak = load(RES / "leakage_analysis.json")
    if leak and "valid" in leak["sets"]:
        print(f"SFT validation split audit: {leak['sets']['valid']['categories']} — not used.\n")
    pack = {n: load(RES / "checkpoint_validation" / f"{n}.json") for n in ["base", *CKPTS]}
    print("| candidate | success | fact (12) | compare (4) | abstain (4) | valid JSON | "
          "invalid citations | mean latency ms |\n|---|---|---|---|---|---|---|---|")
    best = None
    for name in ["base", *CKPTS]:
        d = pack[name]
        if not d:
            print(f"| {name} | not run | | | | | | |")
            continue
        cats = by_category(d)
        jv = sum(bool(r["checks"].get("json_valid")) for r in d["cases"])
        inv = sum(bool(r["checks"].get("invalid_citations")) for r in d["cases"])
        cells = " | ".join(f"{sum(cats.get(c, []))}/{len(cats.get(c, []))}"
                           for c in ("fact", "compare", "abstain"))
        print(f"| {name} | {d['success_count']}/{d['n']} | {cells} | {jv}/{d['n']} | {inv} | "
              f"{d['mean_latency_ms']:.0f} |")
        if name != "base" and (best is None or d["success_count"] > pack[best]["success_count"]):
            best = name
    print(f"\nRule 1 — selected checkpoint: **{best}**\n")
    rules, evidence = {}, {}
    if best and pack["base"]:
        cb, cf = by_category(pack["base"]), by_category(pack[best])
        for fam in FAMILIES:
            cat = FAMILY_TO_PACK.get(fam)
            if not cat:
                rules[fam], evidence[fam] = "base", "no uncontaminated validation evidence"
                continue
            b, f = sum(cb.get(cat, [])), sum(cf.get(cat, []))
            rules[fam] = "finetuned" if f > b else "base"
            evidence[fam] = f"pack {cat}: base {b}/{len(cb.get(cat, []))}, fine-tuned {f}/{len(cf.get(cat, []))}"
    print("Rule 2 — routing table:\n")
    for fam in FAMILIES:
        print(f"* {fam}: **{rules.get(fam, 'base')}** ({evidence.get(fam, 'not evaluated')})")
    trivial = all(v == "base" for v in rules.values())
    print(f"\nRule 3 — routed differs from base: **{not trivial}**")
    (API / "app/genai/routing_rules.json").write_text(json.dumps({
        "source": "eval/routing_study.py — uncontaminated isolated validation pack only",
        "selected_checkpoint": best,
        "routing": {f: rules.get(f, "base") for f in FAMILIES},
        "routed_equals_base": trivial,
        "evidence": evidence,
    }, indent=1) + "\n")


if __name__ == "__main__":
    main()
