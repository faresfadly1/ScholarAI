"""Task-aware model routing (base vs QLoRA fine-tuned) from deterministic request-time signals.

The task family is inferred from the question text alone (and whether a profile is attached), so
the routing decision is reproducible and visible in the trace. Which model serves each family is
NOT chosen here by intuition: ``ROUTING`` is filled from the validation-only study
(``eval/results/e8a_routing_validation_sft_valid.json`` and the isolated validation pack, see
``eval/routing_study.py``). The frozen independent test sets are never used to set it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.genai.rewrite import detect_programs, wants_history

PREDICTION = re.compile(
    r"\b(chances?|probabilit\w*|likel(?:y|ihood)|guarantee\w*|odds|"
    r"will i (?:get|win|be (?:accepted|selected|admitted))|predict\w*)\b",
    re.I,
)
ELIGIBILITY = re.compile(
    r"\b(eligib\w*|qualif(?:y|ied)|do i meet|can i apply|am i allowed|meet the requirements)\b",
    re.I,
)

FAMILIES = ("chances", "eligibility", "out_of_scope_risk", "conflict", "fact")

# family -> "base" | "finetuned"; written by eval/routing_study.py from validation evidence only.
_RULES = Path(__file__).with_name("routing_rules.json")
ROUTING: dict[str, str] = json.loads(_RULES.read_text())["routing"] if _RULES.exists() else {}


def task_family(question: str) -> str:
    if PREDICTION.search(question):
        return "chances"
    if ELIGIBILITY.search(question):
        return "eligibility"
    if not detect_programs(question):
        return "out_of_scope_risk"
    if wants_history(question):
        return "conflict"
    return "fact"


def route(question: str) -> tuple[str, str]:
    """Return (variant, family). Families without a validated rule fall back to the base model."""
    family = task_family(question)
    return ROUTING.get(family, "base"), family
