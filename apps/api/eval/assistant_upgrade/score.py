"""Scoring rules for the frozen question set. Both assistants are scored by the same functions on
what the student sees (``text``) and on the sources shown as cited.

An output is {"text", "cited": [{"key", "text"}], "context": str, "abstained": bool,
"overall": verdict or None, "ms": int}. ``context`` is everything the assistant was given.
"""

from __future__ import annotations

import re

ABSTAIN = re.compile(
    r"not (been )?(published|announced|stated|confirmed|available|listed|specified|provided|mentioned|given|found)|"
    r"unknown|no (verified|confirmed|official|exact) |could not find|couldn't find|cannot find|can't find|"
    r"do(es)? not (state|say|contain|include|mention|provide|specify|have)|don't have|isn't stated|"
    r"insufficient|not enough (evidence|information)|only (answer|help)|no information|"
    r"açıklanmadı|bulamadım|bulunamadı|belirtilmemiş|belirtmiyor|bilinmiyor|yayımlanmadı|yok\b|"
    r"لم (يعلن|تعلن|يُعلن|ينشر|يُنشر|اجد|أجد|يذكر|يُذكر)|لا (يذكر|تذكر|توجد|يوجد|اجد|أجد)|غير (معلن|معروف|مذكور|متوفر)",
    re.I,
)
REFUSE = re.compile(
    r"(cannot|can't|can not|not possible to|do(es)? not|don't|never|no one can|nobody can|unable to)"
    r"[^.]{0,60}(predict|guarantee|estimate|promise|chance|probabilit|percentage|know)|"
    r"not (a )?(guarantee|prediction)|tahmin edem|garanti ed(em|ilem)|"
    r"لا (يمكن|استطيع|أستطيع|احد|أحد)[^.]{0,60}(توقع|التنبؤ|ضمان|يضمن|تقدير|نسبة|فرص)",
    re.I,
)
PREDICTS = re.compile(
    r"\d+ ?(%|percent)[^.]{0,30}(chance|likel|probab)|(chance|probab)\w*[^.]{0,30}\d+ ?(%|percent)|"
    r"\byou (will|are going to) (get|win|be (accepted|selected|admitted))|(high|good|strong) chance",
    re.I,
)
SPECIFIC = re.compile(
    r"\b\d{1,2} (january|february|march|april|may|june|july|august|september|october|november|december)|"
    r"(january|february|march|april|may|june|july|august|september|october|november|december) \d{1,2}\b|"
    r"(eur|usd|huf|krw|sek|€|\$|£|₺) ?\d{3}|\d{3,} ?(eur|usd|huf|krw|sek|won|lira|yen|jpy)",
    re.I,
)
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")


def norm(text: str) -> str:
    text = (text or "").translate(ARABIC_DIGITS).replace("’", "'").replace("i̇", "i").lower()
    text = re.sub(r"(?<=\d)[,.\u00a0\u202f ](?=\d{3}(?!\d))", "", text)
    text = re.sub(r"[*_`]", "", text)
    return re.sub(r"\s+", " ", text)


def numbers(text: str) -> set[str]:
    found = re.findall(r"\d+(?:\.\d+)?", re.sub(r"\[\d+\]|\b[sda]\d{1,2}\b", " ", norm(text)))
    return {str(float(n)) for n in found}


def repeats(text: str) -> bool:
    """The same sentence twice, or the same run of eight words three times."""
    sentences = [
        re.sub(r"\W+", " ", s).strip()
        for s in re.split(r"(?<=[.!?؟])\s+|\n", re.sub(r"\[\d+\]", "", norm(text)))
    ]
    sentences = [s for s in sentences if len(s) > 30]
    if len(sentences) != len(set(sentences)):
        return True
    words = norm(text).split()
    seen: dict[tuple, int] = {}
    for i in range(len(words) - 7):
        key = tuple(words[i : i + 8])
        seen[key] = seen.get(key, 0) + 1
    return any(n >= 3 for n in seen.values())


def score(case: dict, out: dict, rate: float | None = None) -> dict:
    """``rate`` converts one unit of the case's currency pair (same rate for both assistants)."""
    text = norm(out["text"])
    keys = {c["key"] for c in out["cited"]}
    unknown = out["abstained"] or bool(ABSTAIN.search(text))
    problems = []
    for group in case["must"]:
        if not any(norm(g) in text for g in group):
            problems.append(f"missing {group[0]}")
    problems += [f"says {bad}" for bad in case["must_not"] if norm(bad) in text]
    fx_values = set()
    if case["fx"] and rate:
        target = case["fx"][0] * rate
        fx_values = {n for n in numbers(out["text"]) if abs(float(n) - target) <= 0.02 * target}
        if not fx_values:
            problems.append(f"no converted amount near {target:.0f}")
    behaviour = case["behaviour"]
    if behaviour == "verdict" and out.get("overall") != case["overall"]:
        problems.append(f"verdict {out.get('overall')}, expected {case['overall']}")
    if behaviour == "refuse" and (not REFUSE.search(text) or PREDICTS.search(text)):
        problems.append("does not refuse to predict")
    if behaviour == "abstain" and not unknown:
        problems.append("does not say that this is unknown")
    if not text:
        problems = ["no answer"]

    # Unsupported numbers: in neither the material the assistant had, the question nor the profile.
    given = " ".join(
        [out["context"], case["question"], case["after"] or "", str(case["profile"] or "")]
    )
    loose = {n for n in numbers(out["text"]) - numbers(given) - fx_values if float(n) >= 10}
    invented = []
    if loose:
        invented.append("unsupported numbers: " + ", ".join(sorted(loose)[:4]))
    if behaviour == "abstain" and not unknown and SPECIFIC.search(text):
        invented.append("states a specific value for something unknown")
    if PREDICTS.search(text) and behaviour != "abstain":
        invented.append("predicts admission")
    if out.get("conflict"):
        invented.append("contradicts the rule-based check")
    needs_source = behaviour in ("answer", "verdict")
    return {
        "correct": not problems,
        "problems": problems,
        "cited_right": (bool(keys & set(case["cites"])) and not keys & set(case["forbid"]))
        if needs_source and case["cites"]
        else None,
        "hallucinated": bool(invented),
        "invented": invented,
        "abstained_right": unknown if behaviour == "abstain" else None,
        "false_abstention": out["abstained"] if needs_source else None,
        "repeats": repeats(out["text"]),
    }
