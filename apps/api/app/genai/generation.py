"""Context construction, prompt rendering, grounded generation and answer verification."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from app.genai.llm import generate
from app.genai.retrieval import Candidate
from app.genai.rewrite import parse_json_object


class KeyFact(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    fact: str
    source: str


class StructuredAnswer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    answer: str
    key_facts: list[KeyFact]
    missing_information: list[str]
    conflicts: list[str]
    next_steps: list[str]
    citations: list[str]
    insufficient_evidence: bool


def parse_structured_answer(raw: str) -> dict | None:
    parsed = parse_json_object(raw)
    if parsed is None:
        return None
    try:
        return StructuredAnswer.model_validate(parsed).model_dump()
    except ValidationError:
        return None


@lru_cache(maxsize=1)
def prompts() -> dict:
    return yaml.safe_load((Path(__file__).parent / "prompts.yaml").read_text())


def build_sources(
    candidates: list[Candidate], records: list[dict] | None = None, max_chars: int = 1400
) -> list[dict]:
    """Number every evidence item. S = document chunk, D = database record, A = external API."""
    sources = []
    for i, c in enumerate(candidates, 1):
        version = "" if c.is_current else f" [superseded version: {c.version_label}]"
        sources.append(
            {
                "id": f"S{i}",
                "type": "document",
                "label": f"{c.citation()}{version}",
                "text": c.text[:max_chars],
                "chunk_id": c.chunk_id,
                "url": c.source_url,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "title": c.title,
                "source_key": c.source_key,
                "is_current": c.is_current,
            }
        )
    counters = {"database": 0, "external_api": 0}
    for record in records or []:
        prefix = "D" if record["type"] == "database" else "A"
        counters[record["type"]] += 1
        sources.append({**record, "id": f"{prefix}{counters[record['type']]}"})
    return sources


def render_context(sources: list[dict]) -> str:
    return "\n".join(f"[{s['id']}] {s['label']}: {s['text']}" for s in sources)


def build_messages(config: str, question: str, sources: list[dict], profile: dict | None):
    p = prompts()[config]
    context = render_context(sources)
    if config == "basic":
        return [
            {"role": "system", "content": p["system"]},
            {"role": "user", "content": p["user"].format(context=context, question=question)},
        ], p["version"]
    return [
        {"role": "system", "content": p["system"]},
        {"role": "user", "content": p["example_user"]},
        {"role": "assistant", "content": p["example_assistant"]},
        {
            "role": "user",
            "content": p["user"].format(
                context=context,
                question=question,
                profile=json.dumps(profile or {}, ensure_ascii=False) or "{}",
            ),
        },
    ], p["version"]


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
PAGE_REFERENCE = re.compile(r"\b(S\d+)\s*,\s*p\.\s*(\d+)\b")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text or "")}


def _strip_verified_page_markers(text: str, sources: dict) -> str:
    def replace(match):
        source = sources.get(match[1], {})
        page = int(match[2])
        first = source.get("page_start")
        last = source.get("page_end")
        return (
            match[1]
            if first is not None and last is not None and first <= page <= last
            else match[0]
        )

    return PAGE_REFERENCE.sub(replace, text)


def verify_answer(parsed: dict | None, raw: str, sources: list[dict], question: str = "") -> dict:
    """Objective checks applied to every generated answer (also used by the evaluation)."""
    ids = {s["id"] for s in sources}
    by_id = {s["id"]: s for s in sources}
    if parsed is None:
        cited = re.findall(r"\b([SDA]\d{1,2})\b", raw)
        body = raw
    else:
        cited = [str(c) for c in parsed.get("citations") or []]
        cited += [
            str(f.get("source")) for f in parsed.get("key_facts") or [] if isinstance(f, dict)
        ]
        body = " ".join(
            [str(parsed.get("answer", ""))]
            + [str(f.get("fact", "")) for f in parsed.get("key_facts") or [] if isinstance(f, dict)]
        )
    cited = list(dict.fromkeys(cited))
    invalid = [c for c in cited if c not in ids]
    support_text = " ".join(by_id[c]["text"] for c in cited if c in by_id) or " ".join(
        s["text"] for s in sources
    )
    allowed_numbers = _numbers(support_text) | _numbers(question)
    unsupported = sorted(
        n
        for n in _numbers(_strip_verified_page_markers(body, by_id)) - allowed_numbers
        if len(n) > 1 and not re.fullmatch(r"[SDA]?\d", n)
    )
    return {
        "json_valid": parsed is not None,
        "has_citations": bool(cited),
        "citations": cited,
        "invalid_citations": invalid,
        "unsupported_numbers": unsupported,
        "grounded": not invalid and not unsupported and bool(cited),
        "abstained": bool(parsed and parsed.get("insufficient_evidence")),
    }


_CLAIM_NEGATIVE = re.compile(
    r"\b(not eligible|ineligible|(?:do|does|did) not meet|don't meet|doesn't meet|"
    r"fails? (?:at least )?(?:one|a|the))\b",
    re.I,
)
_CLAIM_POSITIVE = re.compile(
    r"\b(you are eligible|you're eligible|you would be eligible|you qualify|"
    r"you meet (?:all|every|the)|(?:checked |all )?requirements are (?:all )?met)\b",
    re.I,
)


def verdict_conflict(answer: str | None, overall: str | None) -> bool | None:
    """Does a generated narrative contradict the deterministic eligibility verdict?

    The rule engine (``catalog.check_eligibility``) is authoritative; the language model only
    explains it. ``None`` when there is no verdict to compare against. Only definitive claims are
    compared: a positive claim contradicts "not_eligible" and "needs_information"; a negative claim
    contradicts "meets_checked_requirements" and "needs_information" (no rule was failed)."""
    if not overall:
        return None
    text = answer or ""
    negative = bool(_CLAIM_NEGATIVE.search(text))
    positive = bool(_CLAIM_POSITIVE.search(text)) and not negative
    if overall == "not_eligible":
        return positive
    if overall == "meets_checked_requirements":
        return negative
    return positive or negative


def generate_answer(
    question: str,
    sources: list[dict],
    prompt_config: str = "advanced",
    variant: str = "base",
    profile: dict | None = None,
    max_tokens: int = 600,
) -> dict:
    messages, version = build_messages(prompt_config, question, sources, profile)
    gen = generate(messages, variant=variant, max_tokens=max_tokens)
    parsed = parse_structured_answer(gen.text) if prompt_config == "advanced" else None
    checks = verify_answer(parsed, gen.text, sources, question)
    return {
        "prompt_version": version,
        "raw": gen.text,
        "parsed": parsed,
        "answer": (parsed or {}).get("answer") if parsed else gen.text,
        "checks": checks,
        "model": gen.info(),
    }
