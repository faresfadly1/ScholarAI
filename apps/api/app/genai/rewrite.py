"""Query rewriting and multi-query generation.

Two rewriters are available and compared in the evaluation:

* ``rules`` — deterministic domain expansion (vocabulary used by official guidelines),
* ``llm``   — the local Qwen model rewrites the question and proposes sub-queries.

Both are wrapped by an *intent-preservation guard*: exact values (numbers, dates, scores),
programme names and test names found in the original question are re-attached if the rewrite
dropped them, and the original question is always kept as one of the retrieval queries.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

from app.genai.llm import LLMUnavailable, generate

EXPANSIONS = {
    r"\b(money|pay|paid|salary|stipends?|allowance)\b": "monthly allowance stipend amount",
    r"\b(language tests?|english tests?|english level|language score)\b": "language proficiency TOEFL IELTS TOPIK certificate",
    r"\b(grades?|gpa|cgpa|marks|average)\b": "cumulative grade point average CGPA minimum percentile",
    r"\b(old|age|born|too old|young)\b": "age limit date of birth born after",
    r"\b(deadline|due|last day|when.*(apply|submit))\b": "application deadline submission date",
    r"\b(papers|documents?|paperwork|what do i need to (send|submit|upload))\b": "required application documents checklist",
    r"\b(dorm|housing|accommodation|rent)\b": "accommodation contribution dormitory",
    r"\b(insurance|health)\b": "medical insurance health",
    r"\b(tuition|fees?)\b": "tuition fee exemption covered",
    r"\b(phd|doctorate|doctoral)\b": "doctoral programme",
    r"\b(masters?|msc|ma)\b": "master's degree programme",
    r"\b(nominat\w*|sending partner)\b": "Sending Partner nomination",
    r"\b(korean? language|topik)\b": "Korean language program TOPIK level",
    r"\b(flight|airfare|ticket)\b": "airfare economy class flight ticket",
}
PROGRAM_ALIASES = {
    r"\b(gks|global korea|kgsp|korean government scholarship)\b": "Global Korea Scholarship GKS",
    r"\b(stipendium hungaricum|hungar\w*|\bsh\b)\b": "Stipendium Hungaricum",
}
PROTECTED = re.compile(
    r"\d+(?:[.,/]\d+)*%?|\b(?:TOEFL|IELTS|TOPIK|GRE|GMAT|GKS|NIIED|CGPA|GPA|iBT)\b"
    r"|\b(?:19|20)\d{2}\b",
    re.I,
)


def protected_terms(question: str) -> list[str]:
    return list(dict.fromkeys(m.group(0) for m in PROTECTED.finditer(question)))


def guard(original: str, rewritten: str) -> str:
    missing = [t for t in protected_terms(original) if t.lower() not in rewritten.lower()]
    return (rewritten + " " + " ".join(missing)).strip() if missing else rewritten


def rule_rewrite(question: str) -> dict:
    additions = []
    lower = question.lower()
    for pattern, expansion in {**PROGRAM_ALIASES, **EXPANSIONS}.items():
        if re.search(pattern, lower):
            additions.append(expansion)
    rewritten = question if not additions else f"{question} {' '.join(additions)}"
    return {"method": "rules", "rewritten": guard(question, rewritten), "sub_queries": []}


@lru_cache(maxsize=1)
def _prompts():
    return yaml.safe_load((Path(__file__).parent / "prompts.yaml").read_text())


def parse_json_object(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def llm_rewrite(question: str, variant: str = "base") -> dict:
    p = _prompts()["rewrite"]
    try:
        gen = generate(
            [
                {"role": "system", "content": p["system"]},
                {"role": "user", "content": p["user"].format(question=question)},
            ],
            variant=variant,
            max_tokens=160,
            purpose="rewrite",
        )
    except LLMUnavailable as exc:
        fallback = rule_rewrite(question)
        fallback["fallback_reason"] = str(exc)
        return fallback
    data = parse_json_object(gen.text)
    if not data or not isinstance(data.get("rewritten"), str) or not data["rewritten"].strip():
        return {**rule_rewrite(question), "fallback_reason": "Invalid model rewrite"}
    rewritten = data["rewritten"].strip()
    candidates = data.get("sub_queries")
    subs = (
        [s.strip() for s in candidates if isinstance(s, str) and s.strip()][:2]
        if isinstance(candidates, list)
        else []
    )
    return {
        "method": "llm",
        "rewritten": guard(question, rewritten),
        "sub_queries": [guard(question, s) for s in subs],
        "latency_ms": gen.latency_ms,
        "raw": gen.text[:500],
        "prompt_version": p["version"],
    }


def rewrite(question: str, method: str = "rules", multi_query: bool = False) -> dict:
    if method == "none":
        result = {"method": "none", "rewritten": question, "sub_queries": []}
    elif method == "llm":
        result = llm_rewrite(question)
    else:
        result = rule_rewrite(question)
    queries = [question]
    if result["rewritten"] != question:
        queries.append(result["rewritten"])
    if multi_query:
        queries.extend(q for q in result.get("sub_queries", []) if q not in queries)
    result["queries"] = queries
    return result


def detect_programs(question: str) -> list[str]:
    lower = question.lower()
    programs = []
    if re.search(r"\b(gks|global korea|korea\w*|niied)\b", lower):
        programs.append("gks-graduate")
    if re.search(r"\b(stipendium|hungar\w*|tempus)\b", lower):
        programs += ["stipendium-hungaricum", "stipendium-hungaricum-dissertation"]
    return programs


def wants_history(question: str) -> bool:
    return bool(
        re.search(
            r"\b(2025|previous|last year|changed?|difference|compare.*year)\b", question, re.I
        )
    )
