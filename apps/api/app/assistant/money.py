"""Amounts and currencies: read them from official text, convert them with ECB reference rates."""

from __future__ import annotations

import re
import threading
import time

from app.genai import external

NAMES = {
    "EUR": r"\beuros?\b|\beur\b|€|\bavro\b|يورو", "USD": r"\bus dollars?\b|\bdollars?\b|\busd\b|\bdolar\w*|(?<!hk)\$|دولار",
    "TRY": r"\bturkish lira\w*|\blira\w*|\btry\b|\btl\b|₺|ليره|ليرات", "GBP": r"\bpounds?\b|\bsterling\b|\bgbp\b|£|\bsterlin|جنيه استرليني",
    "HUF": r"\bhuf\b|\bforints?\b|فورنت", "KRW": r"\bkrw\b|\b(korean )?won\b|₩|وون",
    "SEK": r"\bsek\b|\bswedish (krona|kronor|crowns?)\b|\bkronor\b|كرونه سويدي", "CHF": r"\bchf\b|\bswiss francs?\b|\bfrancs?\b|فرنك",
    "HKD": r"\bhkd\b|hk\$|\bhong kong dollars?\b", "JPY": r"\bjpy\b|\byen\b|¥|ين ياباني", "CAD": r"\bcad\b|\bcanadian dollars?\b",
    "CNY": r"\bcny\b|\brmb\b|\byuan\b", "INR": r"\binr\b|\b(indian )?rupees?\b", "PLN": r"\bpln\b|\bzloty\b",
    "IDR": r"\bidr\b|\brupiah\b", "MYR": r"\bmyr\b|\bringgit\b", "BRL": r"\bbrl\b|\breais\b", "MXN": r"\bmxn\b|\bmexican pesos?\b",
    "ZAR": r"\bzar\b|\brand\b", "AUD": r"\baud\b|\baustralian dollars?\b", "NOK": r"\bnok\b", "DKK": r"\bdkk\b", "CZK": r"\bczk\b",
}  # fmt: skip
#: Currencies students ask for that the European Central Bank publishes no rate for.
NO_RATE = {
    "EGP": r"\begp\b|egyptian pounds?|جنيه مصري|\bالجنيه\b(?! ال?استرليني)", "PKR": r"\bpkr\b|pakistani rupees?",
    "NGN": r"\bngn\b|\bnaira\b", "SAR": r"\bsar\b|riyals?|ريال", "AED": r"\baed\b|dirhams?|درهم",
    "JOD": r"\bjod\b|\bjordanian dinars?|دينار",
}  # fmt: skip
_CODES = {"€": "EUR", "£": "GBP", "HK$": "HKD", "$": "USD", "₺": "TRY", "₩": "KRW"}
_CODE = r"€|£|HK\$|\$|₺|₩|\b(?:EUR|GBP|USD|HUF|KRW|SEK|CHF|HKD|TRY|JPY)\b"
_NUMBER = r"\d{1,3}(?:[,.\u202f ]\d{3})+|\d+(?:\.\d+)?"
MONEY = re.compile(
    rf"(?P<c1>{_CODE})\s?(?P<n1>{_NUMBER})(?P<m1> million)?|(?P<n2>{_NUMBER})(?P<m2> million)?\s?(?P<c2>{_CODE})"
)
CONVERT = re.compile(
    r"\bconvert|\bexchange|\bin (my currency|local currency)|\bworth\b|\bequal|how (many|much).* (is|are|in)\b|"
    r"\bkac\b|\bcevir|karsiligi|\beder\b|تساوي|يساوي|بكم|تحويل|حول|\bin (us )?(euros?|dollars?|turkish lira|pounds?)\b|\bto \w+"
)
_failed_until = 0.0
_lock = threading.Lock()


def amounts(text: str) -> list[tuple[float, str]]:
    """Every amount with a currency in a piece of official text, in reading order."""
    out = []
    for m in MONEY.finditer(text or ""):
        code = m["c1"] or m["c2"]
        number = re.sub(r"[,\u202f ](?=\d{3})|\.(?=\d{3}(?!\d))", "", m["n1"] or m["n2"])
        value = float(number) * (1_000_000 if (m["m1"] or m["m2"]) else 1)
        item = (value, _CODES.get(code, code))
        if value > 0 and item not in out:
            out.append(item)
    return out


PERIODS = {"month": r"month|mo\b", "year": r"year|annum|annual", "semester": r"semester"}


def with_period(text: str) -> list[tuple[float, str, str | None]]:
    """Amounts with "per month", "a semester" and so on, or ``None`` when the text does not say."""
    out, seen = [], set()
    for m in MONEY.finditer(text or ""):
        value, code = amounts(m[0])[0] if amounts(m[0]) else (0, "")
        near = re.match(r"[^,;.]{0,24}?\b(?:a|per|each|every)\s+(\w+)", text[m.end() :])
        word = near[1].lower() if near else ""
        period = next((p for p, pattern in PERIODS.items() if re.match(pattern, word)), None)
        if value and (value, code) not in seen:
            seen.add((value, code))
            out.append((value, code, period))
    return out


def currencies(folded: str) -> list[str]:
    """Currency codes named in a question, in the order they appear."""
    found = []
    for code, pattern in NAMES.items():
        if m := re.search(pattern, folded):
            found.append((m.start(), code))
    codes = [c for _, c in sorted(found)]
    if "HKD" in codes and "USD" in codes and not re.search(r"\busd\b|us dollar", folded):
        codes.remove("USD")
    if "GBP" in codes and re.search(NO_RATE["EGP"], folded):
        codes.remove("GBP")
    return codes


def unsupported(folded: str) -> str | None:
    return next((c for c, p in NO_RATE.items() if re.search(p, folded)), None)


def asked_amount(folded: str) -> tuple[float, str] | None:
    """An amount written in the question itself: "12,000 SEK", "344,400 hkd"."""
    for m in re.finditer(rf"({_NUMBER})\s?( million)?", folded):
        near = folded[max(0, m.start() - 6) : m.end() + 16]
        value = float(re.sub(r"[,.\u202f ](?=\d{3}(?!\d))", "", m[1])) * (1_000_000 if m[2] else 1)
        for code, pattern in NAMES.items():
            if value >= 10 and re.search(pattern, near):
                return value, code
    return None


def show(value: float, code: str) -> str:
    return f"{value:,.0f} {code}" if value >= 100 or value == int(value) else f"{value:,.2f} {code}"


def rate(db, source: str, target: str) -> dict | None:
    """Units of ``target`` for one ``source``, from the daily ECB table through Frankfurter; ``None``
    when it cannot be had right now.

    One table (euro base, every currency) serves all pairs: a single request a day, kept in the
    database, and no rounding loss for currencies with small values such as the won."""
    global _failed_until
    if source == target:
        return None
    with _lock:
        if time.monotonic() < _failed_until:
            return None
    try:
        table = external.fx_rates(db, "EUR", sorted(external.SUPPORTED_FX - {"EUR"}))
    except external.ExternalApiError:
        with _lock:
            _failed_until = time.monotonic() + 120
        return None
    rates = {"EUR": 1.0, **table["data"]["rates"]}
    if source not in rates or target not in rates:
        return None
    return {
        "rate": rates[target] / rates[source],
        "date": str(table["data"].get("date") or "")[:10],
        "stale": bool(table.get("stale")),
    }
