"""Values the student wrote in the question: their own grade or age, or a claim about a scholarship.

They are compared with the published rule by arithmetic, never by a language model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
SCALES = {4.0, 4.3, 4.5, 5.0, 6.0, 7.0, 10.0, 12.0, 20.0, 30.0, 100.0}
FIRST_PERSON = re.compile(
    r"\bmy\b|\bmine\b|\bi\b|\bi'?m\b|\bme\b|\bben(im)?\b|ortalamam|notum|yasim|yasinda|معدلي|عمري|عندي|لدي|درجتي|انا"
)
GRADE_WORD = r"c?gpa|grades?|average|ortalama\w*|notum|معدل\w*|درجت\w*"
WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "iki": 2, "uc": 3, "dort": 4, "bes": 5,
}  # fmt: skip
CONFIRM = re.compile(
    r"^\W*(is|are|does|do|will)\b.*\d|"
    r"(right|correct|true|yes|isn'?t it|doesn'?t it|don'?t they|aren'?t they|dogru mu|degil mi|صحيح|اليس كذلك)\W*$|"
    r"\bis it true|\bi (heard|read|thought|think|was told)|\bas my\b|\b(said|says|told me)\b|duydum|سمعت|قالوا"
)
ASSUMES = re.compile(
    r"^(since|because|as|given that|why (does|do|is|are)|if)\b|cunku|بما ان|لماذا|neden"
)


@dataclass
class Grade:
    value: float
    scale: float | None


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def grade_of(folded: str) -> Grade | None:
    """The student's own grade: "3.4/5", "78 out of 100", "5 üzerinden 3", "my GPA is 3.2"."""
    text = folded.translate(ARABIC_DIGITS)
    if not FIRST_PERSON.search(text):
        return None
    n = r"(\d{1,3}(?:[.,]\d{1,2})?)"
    for pattern, order in (
        (rf"{n}\s*(?:/|out of|over|of|من(?: اصل)?)\s*{n}", (1, 2)),
        (rf"{n}\s*(?:on|in) (?:a|an|the)?\s*{n}(?:[ -]?point)?[ -]?scale", (1, 2)),
        (rf"{n}\s*uzerinden\s*{n}", (2, 1)),
    ):
        if m := re.search(pattern, text):
            value, scale = _number(m[order[0]]), _number(m[order[1]])
            if scale in SCALES and 0 < value <= scale:
                return Grade(value, scale)
    if m := re.search(rf"%\s?{n}|{n}\s?(?:%|percent)", text):
        value = _number(m[1] or m[2])
        if re.search(GRADE_WORD, text) and 30 <= value <= 100:
            return Grade(value, 100.0)
    m = re.search(rf"(?:{GRADE_WORD})\D{{0,14}}{n}|{n}\s*(?:{GRADE_WORD})", text)
    if m:
        value = _number(m[1] or m[2])
        return Grade(value, 100.0 if value > 20 else None)
    return None


def age_of(folded: str, today: date) -> tuple[int, int] | None:
    """The student's age as (youngest, oldest) possible age today."""
    text = folded.translate(ARABIC_DIGITS)
    if not FIRST_PERSON.search(text):
        return None
    if m := re.search(r"(?:born|dogum|مواليد|ولدت)\D{0,24}((?:19|20)\d\d)", text):
        years = today.year - int(m[1])
        return years - 1, years
    m = re.search(
        r"\bi(?:'?m| am) (?:only |already |now )?(\d{2})\b(?! ?(?:%|percent|/|out of))|\b(\d{2})[ -]years?[ -]old|"
        r"\bat (?:the age of )?(\d{2})\b|\bmy age is (\d{2})|(\d{2}) yasinda|yasim (\d{2})|عمري (\d{2})",
        text,
    )
    if not m:
        return None
    age = int(next(g for g in m.groups() if g))
    return (age, age) if 14 <= age <= 80 else None


def age_limit(text: str) -> tuple[int | None, int | None]:
    """(youngest, oldest) age allowed by a sentence of an official page, when it states one."""
    low, high = None, None
    if m := re.search(r"at least (\d{2})\b", text):
        low = int(m[1])
    if m := re.search(
        r"(?:up to|no older than|not older than|maximum(?: age)?(?: of| is)?)\s+(\d{2})\b",
        text,
        re.I,
    ):
        high = int(m[1])
    elif m := re.search(
        r"(?:\bunder|not yet|younger than|below)(?: the age of)? (\d{2})\b", text, re.I
    ):
        high = int(m[1]) - 1
    return low, high


def claimed_numbers(folded: str, own: list[float]) -> dict[float, str]:
    """Numbers the question states as facts about the scholarship. Years, scales and the student's
    own values are left out. Returned as value → how it was written."""
    if not (
        CONFIRM.search(folded) or ASSUMES.search(folded) or re.search(r"\bpays? \D{0,12}\d", folded)
    ):
        return {}
    text = re.sub(r"\b20\d\d(?:\s?[/–-]\s?(?:20)?\d\d)?\b", " ", folded.translate(ARABIC_DIGITS))
    text = re.sub(r"(?:out of|/|over|on an?)\s*\d+(?:\.\d+)?(?:[ -]?point)?(?: scale)?", " ", text)
    out = {}
    for m in re.finditer(r"(\d[\d.,]*\d|\d)( million)?", text):
        value = float(re.sub(r"[.,](?=\d{3}(?!\d))", "", m[1]).replace(",", "."))
        out.setdefault(value * (1_000_000 if m[2] else 1), m[0].strip())
    for word, n in WORD_NUMBERS.items():
        if n > 1 and re.search(rf"\b{word}\b", text):
            out.setdefault(n, word)
    return {n: written for n, written in out.items() if n not in own}


def numbers_in(text: str) -> set[float]:
    text = re.sub(r"\[\d+\]", " ", text.translate(ARABIC_DIGITS).lower())
    found = {
        float(re.sub(r"[.,](?=\d{3}(?!\d))", "", n).replace(",", "."))
        for n in re.findall(r"\d[\d.,]*\d|\d", text)
        if not re.fullmatch(r"\d+([.,]\d+){2,}", re.sub(r"[.,](?=\d{3}(?!\d))", "", n))
    }
    return found | {float(v) for w, v in WORD_NUMBERS.items() if re.search(rf"\b{w}\b", text)}
