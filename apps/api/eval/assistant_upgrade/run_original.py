"""Runs the frozen questions through the original assistant (`app.genai.pipeline`, unchanged).

The model is the public one (WebLLM q4f16_1 on WebGPU) served by ml/webllm_bridge.py:
    LLM_BACKEND=llamacpp LLM_LOCAL_URL=http://127.0.0.1:8095/base/v1 \
      python -m eval.assistant_upgrade.run_original base [final]
"""

import json
import sys
import time
from pathlib import Path

from app.db.session import SessionLocal
from app.genai.pipeline import PipelineConfig, run
from app.genai.profiles import eligibility_profile

HERE = Path(__file__).parent
DOCUMENT_OF = {
    "gks-graduate-2026": "gks-g-2026",
    "stipendium-hungaricum-2026-27": "sh-ba-ma-2026-27",
    "stipendium-hungaricum-phd-2026-27": "sh-phd-2026-27",
    "sh-dissertation-2026": "sh-dissertation-2026",
}
VERDICTS = {
    "not_eligible": "A mandatory requirement was not met",
    "needs_information": "More information is needed",
    "meets_checked_requirements": "The checked requirements are met",
}


def visible(trace: dict) -> dict:
    """What the original page shows: rule-based check, answer, facts, conflicts, missing, steps."""
    gen, sources = trace["generation"] or {}, trace["selected_context"]
    checks, parsed = gen.get("checks") or {}, gen.get("parsed") or {}
    lines, cited, overall = [], list(checks.get("citations") or []), None
    for s in sources:
        if e := s.get("eligibility"):
            overall = overall or e["overall"]
            lines.append(f"{VERDICTS[e['overall']]}. {e['disclaimer']}")
            cited.append(s["id"])
    lines.append(parsed.get("answer") or gen.get("answer") or "")
    lines += [f["fact"] for f in parsed.get("key_facts") or []]
    for key in ("conflicts", "missing_information", "next_steps"):
        lines += parsed.get(key) or []
    database = [DOCUMENT_OF[s["label"].split(" · ")[1]] for s in sources if s["type"] == "database"]
    keys = []
    for s in sources:
        if s["id"] in cited:
            if s["type"] == "document":
                keys.append(s["source_key"])
            elif s["type"] == "database":
                keys.append(DOCUMENT_OF[s["label"].split(" · ")[1]])
            else:
                keys += database
    return {
        "text": "\n".join(x for x in lines if x),
        "cited": [{"key": k} for k in dict.fromkeys(keys)],
        "context": " ".join(f"{s['label']} {s['text']}" for s in sources),
        "abstained": bool(checks.get("abstained")),
        "overall": overall,
        "conflict": bool(checks.get("verdict_conflict")),
        "ms": trace["latency_ms"],
        "timings": trace["timings_ms"],
        "error": gen.get("error"),
        "completion_tokens": (gen.get("model") or {}).get("completion_tokens"),
        "retrieved": [
            [s["source_key"], s["page_start"], s["page_end"]] for s in sources if s["type"] == "document"
        ],
        "json_valid": checks.get("json_valid"),
    }  # fmt: skip


def main():
    variant = sys.argv[1]
    questions = sys.argv[2] if len(sys.argv) > 2 else "cases"
    suffix = "" if questions == "cases" else f"-{questions}"
    path = HERE / "results" / f"original-{variant}{suffix}.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    cases = json.loads((HERE / f"{questions}.json").read_text())["cases"]
    for case in cases:
        if case["id"] in done:
            continue
        profile = eligibility_profile(case["profile"]) if case["profile"] else None
        started = time.perf_counter()
        with SessionLocal() as db:
            trace = run(db, case["question"], PipelineConfig(model_variant=variant), profile)
            db.commit()
        out = visible(trace)
        out["wall_ms"] = round((time.perf_counter() - started) * 1000)
        if out["error"]:
            print(case["id"], "ERROR", out["error"], flush=True)
            continue
        done[case["id"]] = out
        path.write_text(json.dumps(done, ensure_ascii=False, indent=1))
        print(case["id"], out["wall_ms"], out["text"][:90].replace("\n", " "), flush=True)


if __name__ == "__main__":
    main()
