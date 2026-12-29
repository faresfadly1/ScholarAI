"""Compose an answer from verified records and official passages. No language model is involved.

Rules that keep citations honest:

* a record is used only for the degree level the student asked about, so doctoral facts are never
  cited for a master's question;
* dates come from the newest confirmed cycle; an older cycle is used only when the student names it
  or as clearly labelled history;
* whatever a source does not state is said to be unknown.
"""

from __future__ import annotations

import copy
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode, urlsplit

from sqlalchemy import select

from app.assistant import claims, money
from app.assistant.search import (
    CONTACT,
    GLOSSARY,
    THRESHOLD,
    contact,
    country_line,
    document_list,
    english_query,
    search,
    sentence_with,
    terms,
)
from app.assistant.texts import (
    DOCUMENT,
    FUNDING,
    LEVEL,
    MISSING,
    PERIOD,
    STATUS,
    TOPIC,
    catalog_label,
    day,
    pick,
    t,
)
from app.assistant.understand import CITIZEN_NAMES, Query, country_name, fold, understand
from app.assistant.understand import FAMILIES as FAMILY_WORDS
from app.discovery import store
from app.discovery.countries import COUNTRIES
from app.discovery.records import as_date, status
from app.genai import catalog as catalog_service
from app.models.knowledge import CatalogRequirement, CatalogScholarship

MASTER_LEVELS = {"bachelor", "master", "one-tier-master", "non-degree"}
FAMILIES = {
    "gks": [
        {
            "levels": {"master", "doctoral", "research"},
            "catalog": "gks-graduate-2026",
            "discovery": "global-korea-scholarship",
            "watch": "gks-graduate-2027",
            "kb": ["gks-g-2026"],
        }
    ],
    "sh": [
        {
            "levels": MASTER_LEVELS,
            "catalog": "stipendium-hungaricum-2026-27",
            "discovery": "stipendium-hungaricum-2027-28",
            "kb": ["sh-ba-ma-2026-27", "sh-guide-2026-27"],
        },
        {
            "levels": {"doctoral"},
            "catalog": "stipendium-hungaricum-phd-2026-27",
            "discovery": "stipendium-hungaricum-phd-2027-28",
            "kb": ["sh-phd-2026-27", "sh-guide-2026-27"],
        },
    ],
    "sh-dissertation": [
        {
            "levels": {"doctoral"},
            "catalog": "sh-dissertation-2026",
            "discovery": None,
            "kb": ["sh-dissertation-2026"],
        }
    ],
}
FAMILY_OF_SLUG = {
    v["discovery"]: name for name, variants in FAMILIES.items() for v in variants if v["discovery"]
}
SHORT_NAMES = {
    "gks": "Global Korea Scholarship (GKS)",
    "sh": "Stipendium Hungaricum",
    "sh-dissertation": "Stipendium Hungaricum Dissertation Scholarship",
}
FUND_TOPICS = {
    "stipend": r"stipend|allowance",
    "tuition": r"tuition",
    "housing": r"accommodation|dorm",
    "insurance": r"insurance",
    "travel": r"airfare|flight|travel",
    "training": r"language training",
}
REQUIREMENT_TOPICS = {
    "gpa": {"gpa"},
    "age": {"age"},
    "language": {"language"},
    "nationality": {"nationality"},
    "nomination": {"nomination"},
    "documents": {"document"},
    "experience": {"experience"},
    "family": {"family"},
    "supervisor": {"supervisor"},
    "degree": {"degree", "education"},
}
CLARIFY_TOPICS = (
    set(FUND_TOPICS)
    | set(REQUIREMENT_TOPICS)
    | {"deadline", "apply", "funding", "eligibility", "living", "duration"}
)
#: What a sentence of a discovery record must mention to answer a topic.
RECORD_TOPICS = {
    "stipend": r"stipend|allowance|a month|per month|monthly|a year|per semester|gross|€|£|\$|CHF|SEK|HUF",
    "tuition": r"tuition|\bfees?\b",
    "housing": r"hous|accommodation|residence support|dormitor",
    "insurance": r"insurance",
    "travel": r"travel|airfare|flight",
    "living": r"living|stipend|allowance|a month|maintenance",
    "training": r"language (course|training)",
    "gpa": r"\bgpa\b|grade|average|honours|top \d+ ?%|academic (result|record)|excellent results",
    "age": r"\bage\b|years old|older than|\bunder \d\d|young",
    "language": r"english|language|ielts|toefl",
    "nationality": r"citizen|national(s|ity)?\b|passport|foreign countr|non-EU|EU/EEA|country of origin|"
    r"fee-(paying|liable)|international (student|applicant)",
    "nomination": r"nominat|submitted by|backed by",
    "documents": r"document|transcript|letter|certificate|\bcv\b|proposal",
    "experience": r"experience",
    "family": r"spouse|child|famil|dependan?t|partner",
    "supervisor": r"supervis|member of [\w ]*staff",
    "degree": r"degree|honours|diploma|graduat",
}
QUICK_CHOICES = [
    "Stipendium Hungaricum",
    "Global Korea Scholarship",
    "France Excellence Eiffel Scholarship",
]


@dataclass
class Target:
    """One scholarship (and degree level) the answer is about."""

    name: str
    variant: dict | None = None  # records of a family with structured data
    record: dict | None = None  # current discovery record
    catalog: dict | None = None
    row: CatalogScholarship | None = None
    watch: dict | None = None
    minimums: dict = field(default_factory=dict)  # requirement id → (least grade, its scale)


@dataclass
class Draft:
    lang: str
    lines: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    kind: str = "facts"
    notes: dict = field(default_factory=dict)  # shown once, at the end
    used_profile: bool = False
    brief: bool = False
    detail: bool = False  # a detail of the call was asked, not the application deadline
    overall: str | None = None  # verdict of the rule engine, when the profile was used
    amounts: list[tuple] = field(default_factory=list)  # (value, currency, period) shown so far
    ends: list[tuple] = field(default_factory=list)  # (deadline, scholarship) shown so far

    def cite(self, **source) -> str:
        for known in self.sources:
            if (known["key"], known["quote"]) == (source["key"], source["quote"]):
                return f"[{known['n']}]"
        self.sources.append({"n": len(self.sources) + 1, **source})
        return f"[{len(self.sources)}]"

    def say(self, key: str, **values):
        line = t(key, self.lang, **values)
        self.lines.append(line.replace(" (—)", ""))  # a record without an academic year

    def link(self, key: str, url: str, kind: str = "app", name: str = ""):
        if url and all(x["url"] != url for x in self.links):
            label = t(key, self.lang)
            self.links.append(
                {"label": f"{label}: {name}" if name else label, "url": url, "kind": kind}
            )


# ------------------------------------------------------------------------------ sources
def _catalog_source(tgt: Target, page: int, quote: str, level: str | None = None) -> dict:
    s = tgt.catalog
    url = s["source"]["url"] or s["official_url"]
    if url.lower().split("?")[0].endswith(".pdf"):
        url += f"#page={page}"
    return {
        "key": f"catalog:{s['slug']}",
        "title": s["source"]["title"] or s["name"],
        "quote": quote,
        "url": url,
        "page": page,
        "cycle": s["cycle"],
        "level": level,
        "checked": s["last_verified_at"],
    }


def _record_source(record: dict, supports: str, fallback: str | None = None) -> dict | None:
    found = next((e for e in record.get("evidence", []) if e["supports"] == supports), None)
    if not found and fallback is None:
        return None
    return {
        "key": f"discovery:{record['slug']}",
        "title": record["name"],
        "quote": found["quote"] if found else fallback,
        "url": (found or {}).get("url") or record["official_url"],
        "page": None,
        "cycle": record.get("cycle"),
        "level": None,
        "checked": record["last_verified"],
    }


def _any_source(record: dict) -> dict:
    for supports in ("status", "deadline", "opens", "funding", "eligibility"):
        if source := _record_source(record, supports):
            return source
    return _record_source(record, "none", record.get("summary") or record["name"])


# ------------------------------------------------------------------------------ targets
def _load_variant(db, family: str, variant: dict, records: dict) -> Target:
    row = db.scalar(select(CatalogScholarship).where(CatalogScholarship.slug == variant["catalog"]))
    name = SHORT_NAMES[family]
    if family == "sh" and "doctoral" in variant["levels"]:
        name += " (PhD)"
    watch = None
    if variant.get("watch"):
        from app.genai.opportunities import list_opportunities

        watch = next(
            (o for o in list_opportunities()["items"] if o["id"] == variant["watch"]), None
        )
    return Target(
        name=name,
        variant=variant,
        record=records.get(variant["discovery"]),
        catalog=catalog_service.serialize_scholarship(db, row, detail=True) if row else None,
        row=row,
        watch=watch,
        minimums={
            r.id: (r.value_num, r.scale)
            for r in db.scalars(
                select(CatalogRequirement).where(
                    CatalogRequirement.scholarship_id == row.id, CatalogRequirement.kind == "gpa"
                )
            )
            if r.value_num is not None and r.scale is not None
        }
        if row
        else {},
    )


def targets_for(db, q: Query, records: dict) -> tuple[list[Target], str | None]:
    """The scholarships the question is about, limited to the degree level asked for. The second
    value names a programme that has no record for that level."""
    families = list(q.families)
    slugs = []
    for slug in q.slugs:
        if slug in FAMILY_OF_SLUG:
            if FAMILY_OF_SLUG[slug] not in families:
                families.append(FAMILY_OF_SLUG[slug])
        else:
            slugs.append(slug)
    out, uncovered = [], None
    for family in families:
        chosen = [v for v in FAMILIES[family] if not q.levels or v["levels"] & set(q.levels)]
        if not chosen:
            uncovered = SHORT_NAMES[family]
        out += [_load_variant(db, family, v, records) for v in chosen]
    named = [records[s] for s in slugs if s in records]
    exact = [r for r in named if not q.levels or set(r["degree_levels"]) & set(q.levels)]
    room = 3 if q.compare or len(slugs) + len(families) > 1 else 2
    out += [Target(name=r["name"], record=r) for r in (exact or named)[: room - len(families)]]
    return [x for x in out if x.catalog or x.record], uncovered


# ------------------------------------------------------------------------------ facts
def _wants_catalog_cycle(q: Query, tgt: Target) -> bool:
    if not tgt.catalog or not q.year:
        return False
    current = (tgt.record or {}).get("cycle") or (tgt.watch or {}).get("cycle") or ""
    return str(q.year) in tgt.catalog["cycle"] and not current.startswith(str(q.year))


def _answer_deadline(d: Draft, tgt: Target, q: Query, today: date):
    lang = d.lang
    if _wants_catalog_cycle(q, tgt) or not (tgt.record or tgt.watch):
        _catalog_deadline(d, tgt, "deadline_past", today)
        return
    r = tgt.record
    s = status(r, today) if r else {"status": "Unknown"}
    cycle = (r or {}).get("cycle") or "—"
    opens, end = (as_date(r.get(k)) if r else None for k in ("opens", "deadline"))
    name = tgt.name
    if end:
        d.ends.append((end, name))
        cite = d.cite(**(_record_source(r, "deadline") or _any_source(r)))
        if s["status"] == "Closed":
            d.say("deadline_past", name=name, cycle=cycle, date=day(end, lang), cite=cite)
        elif opens and opens > today:
            cite += d.cite(**(_record_source(r, "opens") or _any_source(r)))
            d.say("deadline_window", name=name, cycle=cycle, opens=day(opens, lang),
                  date=day(end, lang), cite=cite)  # fmt: skip
        elif s["status"] == "Open":
            d.say("deadline_open", name=name, cycle=cycle, date=day(end, lang), cite=cite)
        else:
            d.say("deadline_date", name=name, cycle=cycle, date=day(end, lang), cite=cite)
            d.notes[t("opening_unknown", lang)] = True
        return
    if opens and opens > today:
        cite = d.cite(**(_record_source(r, "opens") or _any_source(r)))
        d.say("opens_only", name=name, cycle=cycle, opens=day(opens, lang), cite=cite)
        return
    if s["status"] in ("Closed", "Open"):
        key = "closed" if s["status"] == "Closed" else "open_no_date"
        d.say(key, name=name, cycle=cycle, cite=d.cite(**(_record_source(r, "status") or _any_source(r))))  # fmt: skip
        return
    if tgt.watch:
        w = tgt.watch
        cite = d.cite(key=f"watch:{w['id']}", title=w["evidence_title"], quote=w["evidence_quote"],
                      url=w["evidence_url"], page=None, cycle=w["cycle"], level=None,
                      checked=w["last_verified"])  # fmt: skip
        d.say("deadline_unknown", name=f"{name} {w['cycle']}", cite=cite)
    else:
        d.say("deadline_unknown", name=name, cite=d.cite(**_any_source(r)))
    if tgt.catalog:
        _catalog_deadline(d, tgt, "previous_deadline", today)


def _catalog_deadline(d: Draft, tgt: Target, key: str, today: date):
    c = tgt.catalog
    end = as_date(c["application_deadline"])
    rule = next((r for r in c["requirements"] if r["kind"] == "deadline"), None)
    if not end or not rule:
        d.say("not_stated", name=tgt.name)
        return
    d.ends.append((end, tgt.name))
    if end >= today:
        key = "deadline_date"
    cite = d.cite(**_catalog_source(tgt, rule["page"], rule["quote"]))
    d.say(key, name=tgt.name, cycle=c["cycle"], date=day(end, d.lang), cite=cite)


def _amount(f: dict, lang: str) -> str:
    if f["amount"] is None:
        return t("not_covered" if "no " in (f["note"] or "").lower() else "covered", lang)
    value = f"{f['amount']:,.0f} {f['currency']}"
    if f["period"] in PERIOD:
        value += f" {pick(PERIOD, f['period'], lang)}"
    if (f["note"] or "").lower().startswith("up to") or "up to" in f["quote"].lower():
        value = t("up_to", lang, amount=value)
    return value


def _fund_rows(tgt: Target, topics: list[str], q: Query) -> list[dict]:
    rows = []
    wanted = [FUND_TOPICS[x] for x in topics if x in FUND_TOPICS]
    for f in tgt.catalog["funding"]:
        research = f["degree_level"] == "research"
        if research != ("research" in q.levels) and "allowance" in f["item"].lower():
            if not q.compare and (research or "degree programme" in f["item"]):
                continue
        if not wanted or any(re.search(p, f["item"], re.I) for p in wanted):
            rows.append(f)
    return rows


def _requirement_rows(tgt: Target, topics: list[str], q: Query) -> list[dict]:
    kinds = set().union(*(REQUIREMENT_TOPICS.get(x, set()) for x in topics)) if topics else set()
    rows = []
    for r in tgt.catalog["requirements"]:
        if r["kind"] == "deadline" or (kinds and r["kind"] not in kinds):
            continue
        if r["degree_level"] and q.levels and r["degree_level"] not in q.levels:
            continue
        rows.append(r)
    words = {w for w in re.findall(r"[a-z]{6,}", q.folded)}
    narrowed = [r for r in rows if words & set(re.findall(r"[a-z]{6,}", fold(r["label"])))]
    return narrowed if kinds == {"document"} and narrowed else rows


def _facts_intro(d: Draft, tgt: Target, q: Query, current=False):
    values = dict(name=tgt.name, cycle=tgt.record["cycle"] if current else tgt.catalog["cycle"])
    if q.level and "(PhD)" not in tgt.name:
        d.say("facts_intro_level", level=pick(LEVEL, q.level, d.lang), **values)
    else:
        d.say("facts_intro", **values)


def _old_cycle_note(d: Draft, tgt: Target, today: date):
    end = as_date(tgt.catalog["application_deadline"])
    if end and end < today:
        note = t("old_cycle", d.lang, cycle=tgt.catalog["cycle"])
        d.notes[note] = None


GRADE = re.compile(r"CGPA at least ([\d.]+) on a ([\d.]+) scale")


#: How a call excludes citizens of its own country.
HOST_CITIZENS = {
    "HU": r"\bare Hungarian citizens|Hungarian dual citizenship",
    "KR": r"(not|no) (hold|have|possess)\b[^.]*Korean (citizenship|nationality)",
}


def _answer_country(d: Draft, db, tgt: Target, q: Query) -> bool:
    """Whether the call's own country lists name the country asked about."""
    host_country = tgt.catalog["host_country"]  # also for one of two passports
    host = HOST_CITIZENS.get(host_country) if host_country in q.citizens else None
    if host and (rule := sentence_with(db, tgt.variant["kb"], host)):
        source = {k: v for k, v in rule.items() if k != "score"}
        cite = d.cite(**source)
        d.say("country_rule_not", name=tgt.name, country=country_name(host_country), cite=cite)
        d.lines.append(f"- “{source['quote']}” {cite}")
        return True
    found = country_line(db, tgt.variant["kb"], CITIZEN_NAMES.get(q.citizen, "?"))
    country = country_name(q.citizen)
    if found:
        source = {k: v for k, v in found.items() if k != "score"}
        d.say("country_listed", name=tgt.name, country=country, cite=d.cite(**source))
        d.notes[t("country_quota", d.lang)] = None
    else:
        d.say("country_not_listed", name=tgt.name, country=country)
    rules = _requirement_rows(tgt, ["nationality"], q)
    if rules and not (found and d.brief):  # the second call of a family has the same rule
        _bullets(d, tgt, [], rules)
    return bool(found or rules)


def _still_valid(tgt: Target, funds: list[dict]) -> bool:
    """True when the page of the current call repeats every amount of the earlier one."""
    summary = (tgt.record or {}).get("funding_summary") or ""
    now = {value for value, _ in money.amounts(summary)}
    then = {f["amount"] for f in funds if f["amount"] is not None}
    return bool(then) and then <= now


def _bullets(d: Draft, tgt: Target, funds: list[dict], rules: list[dict], current=False):
    for f in funds:
        cite = d.cite(**_catalog_source(tgt, f["page"], f["quote"], f["degree_level"]))
        if f["amount"] is not None:
            d.amounts.append((f["amount"], f["currency"], f["period"]))
            if current and (source := _record_source(tgt.record, "funding")):
                cite = d.cite(**source) + cite
        d.lines.append(f"- {catalog_label(f['item'], d.lang)}: **{_amount(f, d.lang)}** {cite}")
    grades = [(m, r) for r in rules if (m := GRADE.search(r["label"]))]
    if len(grades) > 1:
        grades.sort(key=lambda x: float(x[0][2]))
        cites = dict.fromkeys(
            d.cite(**_catalog_source(tgt, r["page"], r["quote"])) for _, r in grades
        )
        scales = ", ".join(f"**{m[1]}/{m[2]}**" for m, _ in grades)
        d.lines.append(f"- {t('grades', d.lang, scales=scales)} {''.join(cites)}")
        rules = [r for r in rules if not GRADE.search(r["label"])]
    for r in rules:
        cite = d.cite(**_catalog_source(tgt, r["page"], r["quote"], r["degree_level"]))
        d.lines.append(f"- {catalog_label(r['label'], d.lang)} {cite}")
    if any(r["kind"] == "document" for r in rules):
        d.say("documents_partial")


def _quotes(d: Draft, record: dict, supports: str) -> bool:
    if supports == "eligibility":
        items = [(e["text"], e["url"]) for e in record.get("eligibility", [])[:5]]
    else:
        items = [
            (e["quote"], e["url"]) for e in record.get("evidence", []) if e["supports"] == supports
        ][:2]
    if not items:
        return False
    d.say("official_words", name=record["name"])
    for text, url in items:
        base = _record_source(record, "none", text)
        d.lines.append(f"- “{text.strip()}” {d.cite(**{**base, 'url': url})}")
    return True


def _answer_profile(d: Draft, db, tgt: Target, q: Query, profile, target_level, today: date):
    level = q.level or (target_level if target_level in tgt.variant["levels"] else None)
    level = level or next((x for x in tgt.catalog["degree_levels"]), None)
    check = catalog_service.check_eligibility(db, tgt.row, profile, level)
    d.used_profile = True
    lang, cycle = d.lang, tgt.catalog["cycle"]
    key = {"not_eligible": "verdict_not", "needs_information": "verdict_open"}.get(
        check["overall"], "verdict_met"
    )
    failed = {r["kind"] for r in check["results"] if r["status"] == "not_met"}
    end = as_date(tgt.catalog["application_deadline"])
    if end and end < today and failed == {"graduation"}:
        # Only the cut-off date of a call that is over: it says nothing about the next one.
        key = "verdict_dates"
    name = (
        f"{tgt.name}, {pick(LEVEL, level, lang)}" if level and "(PhD)" not in tgt.name else tgt.name
    )
    d.overall = check["overall"]
    d.say(key, name=name, cycle=cycle)
    review = []
    order = {"not_met": 0, "met": 1, "unknown": 2}
    for r in sorted(check["results"], key=lambda r: order.get(r["status"], 3)):
        if r["status"] == "informational" or r["kind"] == "deadline":
            continue
        cite = d.cite(**_catalog_source(tgt, r["page"], r["quote"]))
        label = catalog_label(r["requirement"], lang)
        if r["status"] == "unknown" and "manual confirmation" in r["reason"]:
            review.append(f"{label} {cite}")
            continue
        detail = _own_value(r, profile)
        d.lines.append(
            f"- **{pick(STATUS, r['status'], lang)}**: {label}{f' ({detail})' if detail else ''} {cite}"
        )
    if check["missing_information"]:
        items = ", ".join(pick(MISSING, m, lang) for m in check["missing_information"])
        d.say("add_to_profile", items=items)
        d.link("link_profile", "/profile")
    elif "missing" in q.topics:
        d.say("nothing_missing")
    if review:
        d.say("check_yourself", items="; ".join(review))
    d.say("not_a_promise")


def _own_value(row: dict, profile: dict) -> str:
    """The student's own value next to the rule it was compared with."""
    if row["kind"] == "gpa" and profile.get("gpa") is not None:
        return f"{profile['gpa']}/{profile.get('gpa_scale') or 4}"
    if row["kind"] == "age" and profile.get("birth_date"):
        return str(profile["birth_date"])
    if row["kind"] == "graduation" and profile.get("expected_graduation"):
        return str(profile["expected_graduation"])
    if row["kind"] == "nationality" and row["status"] == "met":
        return str(profile.get("nationality") or "")
    return ""


# ------------------------------------------------------------------------------ passages
QUERY_WORDS = {
    "stipend": "monthly stipend allowance amount",
    "tuition": "tuition fee exemption",
    "training": "language training course",
    "housing": "accommodation dormitory contribution",
    "insurance": "medical insurance",
    "travel": "airfare flight ticket travel costs",
    "gpa": "cumulative grade point average minimum",
    "age": "age limit date of birth",
    "language": "language proficiency certificate",
    "nationality": "citizenship nationality",
    "nomination": "nominated Sending Partner",
    "documents": "following documents compulsory submitted required application documents",
    "apply": "how to submit the online application",
    "experience": "work experience",
    "family": "family members accompanying persons spouse children additional contribution",
    "supervisor": "supervisor statement acceptance",
    "degree": "previous degree graduation certificate required",
    "funding": "provisions covered by the scholarship",
    "eligibility": "eligibility eligible criteria qualify qualified am",
}

PROGRAMME_NAMES = re.compile(
    r"\b(the )?(stipendium( hungaricum)?( scholarship)?|global korea scholarship|gks(-g)?|sh)\b",
    re.I,
)
#: Words that ask for nothing by themselves.
PLAIN = set(
    terms(
        """scholarship stipendium hungaricum korea korean global government hungary hungarian graduate
        master masters master's doctoral doctorate phd bachelor bachelor's degree programme student
        applicant apply applying application need needed required requirement minimum maximum eligible
        monthly month yearly year semester money amount cover pay paid receive give offer support
        provide include total exactly currently current now still open official published published
        level study university want accept allow possible rule condition limit right correct true
        call round academic between compare difference what's high higher enough old use scale point
        euro dollar lira worth convert cost costs"""
    )
)


def passages(db, q: Query, keys: list[str], limit: int = 2) -> list[dict]:
    """Sentences of the official call that answer the question. The names of the programmes are
    left out, or every sentence that repeats the name would look relevant."""
    if CONTACT.search(q.folded):
        return contact(db, keys)
    topic_words = " ".join(QUERY_WORDS.get(x, "") for x in q.topics)
    plain = PROGRAMME_NAMES.sub("the scholarship", q.folded if q.lang == "en" else "")
    query = english_query(plain or q.folded, q.lang, topic_words)
    if not terms(query):
        return []
    # Topic words help to find sentences, but blur the question the cross-encoder reads. Without them
    # an Arabic or Turkish question is only a few glossary words, so the longer form is tried next.
    wordings = [plain] if plain else [english_query(q.folded, q.lang), query]
    good = []
    for asked in dict.fromkeys(w for w in wordings if terms(w)):
        found = search(db, asked, query, keys)
        good = [p for p in found if not _other_level(p["quote"], q) and _enough(p)]
        if fee := re.search(r"(application|processing) fee", q.folded):
            good = [p for p in good if fee[0] in fold(p["quote"])]
        if good:
            break
    return good[:limit]


def _enough(p: dict) -> bool:
    """The cross-encoder is sure, or it is not against it and the meaning is close."""
    return p["score"] >= THRESHOLD or (p["score"] >= 0.1 and p.get("similarity", 0) >= 0.7)


LEVEL_WORDS = {
    "bachelor": r"\bbachelor|undergraduate", "master": r"\bmaster", "doctoral": r"\bdoctoral|\bph\.?d",
}  # fmt: skip


def _other_level(text: str, q: Query) -> bool:
    """A sentence about another degree level only."""
    if q.level not in LEVEL_WORDS or re.search(LEVEL_WORDS[q.level], text, re.I):
        return False
    return any(re.search(p, text, re.I) for p in LEVEL_WORDS.values())


def _answer_documents(d: Draft, db, tgt: Target, q: Query) -> bool:
    """The documents named in the document section of the call."""
    found = document_list(db, tgt.variant["kb"])
    if not found:
        return False
    names, source = found
    cite = d.cite(**{k: v for k, v in source.items() if k != "score"})
    if not names:
        d.say("passages", name=tgt.name)
        d.lines.append(f"- “{source['quote']}” {cite}")
        return True
    _facts_intro(d, tgt, q)
    for name, optional in names:
        note = f" ({t('optional', d.lang)})" if optional else ""
        d.lines.append(f"- {pick(DOCUMENT, name, d.lang)}{note} {cite}")
    d.say("documents_check")
    return True


def _uncovered(q: Query, held: str) -> set[str]:
    """Words of the question that neither the short record nor the topic explains."""
    if q.lang != "en":  # only details the glossary knows can be looked up in the English calls
        return {v for k, v in GLOSSARY.items() if re.search(k, q.folded)}
    text = PROGRAMME_NAMES.sub(" ", q.folded)
    for family in q.families:
        text = re.sub(FAMILY_WORDS[family]["strong"], " ", text)
    words = {w for w in terms(text) if not w[0].isdigit()} - PLAIN
    topic_words = set(terms(" ".join(QUERY_WORDS.get(x, "") for x in q.topics)))
    held_words = set(terms(held)) | topic_words
    return {w for w in words if not any(h.startswith(w[:5]) for h in held_words)}


def _answer_passages(d: Draft, db, tgt: Target, q: Query, limit: int = 2) -> bool:
    if not tgt.variant or d.brief:
        return False
    known = {x["quote"] for x in d.sources}
    found = [p for p in passages(db, q, tgt.variant["kb"], limit) if p["quote"] not in known]
    if not found:
        return False
    d.say("passages", name=tgt.name)
    for source in found:
        source = {k: v for k, v in source.items() if k != "score"}
        d.lines.append(f"- “{source['quote']}” {d.cite(**source)}")
        d.amounts += [(v, c, None) for v, c in money.amounts(source["quote"])]
    d.kind = "passages"
    return True


# ------------------------------------------------------------------------------ one scholarship
def _topics_text(topics: list[str], lang: str) -> str:
    names = [pick(TOPIC, x, lang) for x in topics if x in TOPIC]
    return {"ar": " و", "tr": ", "}.get(lang, ", ").join(names)


def _not_stated(d: Draft, tgt: Target, topics: list[str]):
    names = _topics_text(topics, d.lang)
    d.say("topic_not_stated", name=tgt.name, topics=names, cite=d.cite(**_any_source(tgt.record)))


def _answer_own_values(d: Draft, tgt: Target, q: Query, grade, age, today: date) -> bool:
    """The student wrote a grade or an age in the question: compare it with the published rule."""
    before = len(d.lines)
    lang = d.lang
    rules = tgt.catalog["requirements"] if tgt.catalog else []
    if grade and (minimums := [r for r in rules if r["id"] in tgt.minimums]):
        own = f"{grade.value:g}" + (f"/{grade.scale:g}" if grade.scale else "")
        rule = next((r for r in minimums if grade.scale == tgt.minimums[r["id"]][1]), None)
        if rule:
            value, scale = tgt.minimums[rule["id"]]
            least = f"{value:.0f}%" if scale == 100 else f"{value:.2f}/{scale:.1f}"
            cite = d.cite(**_catalog_source(tgt, rule["page"], rule["quote"]))
            key = "grade_met" if grade.value >= value else "grade_not"
            d.say(key, own=own, rule=least, cite=cite)
        else:
            key = "grade_no_scale" if grade.scale else "grade_scale"
            d.say(key, own=own, scale=f"{grade.scale:g}" if grade.scale else "")
            _bullets(d, tgt, [], minimums)
    if age:
        low, high = age
        shown = str(high) if low == high else f"{low}–{high}"
        facts = [(r["label"], r, None) for r in rules if r["kind"] == "age"]
        for e in (tgt.record or {}).get("eligibility", []):
            if re.search(RECORD_TOPICS["age"], e["text"], re.I) and not tgt.catalog:
                facts.append((e["text"], None, e["url"]))
        for text, rule, url in facts:
            part = text
            if q.level and not rule:  # "up to 29 at master's level, and up to 35 at PhD level"
                word = {"master": "master", "doctoral": "phd", "bachelor": "bachelor"}[q.level] if q.level in LEVEL and q.level != "research" else ""  # fmt: skip
                pieces = [x for x in re.split(r"\band\b|;", text) if word and word in x.lower()]
                part = pieces[0] if pieces else text
            youngest, oldest = claims.age_limit(part)
            if youngest is None and oldest is None:
                continue
            source = (
                _catalog_source(tgt, rule["page"], rule["quote"])
                if rule
                else {**_record_source(tgt.record, "none", text), "url": url}
            )
            cite = d.cite(**source)
            if oldest is not None and low > oldest:
                key = "age_not"
            elif youngest is not None and high < youngest:
                key = "age_young"
            elif oldest is not None and high >= oldest or youngest is not None and low < youngest:
                key = "age_edge"
            else:
                key = "age_met"
            d.say(key, own=shown, cite=cite)
            d.lines.append(f"- {catalog_label(text, lang)}" if rule else f"- “{text.strip()}”")
    if len(d.lines) == before:
        return False
    if tgt.catalog:
        _old_cycle_note(d, tgt, today)
    return True


def _record_funding(d: Draft, tgt: Target, topics: list[str]) -> bool:
    r = tgt.record
    source = _record_source(r, "funding")
    summary = r.get("funding_summary") or ""
    quotes = " ".join(e["quote"] for e in r.get("evidence", []) if e["supports"] == "funding")
    if not source or not (summary or quotes):
        return False
    asked = [x for x in topics if x in RECORD_TOPICS]
    stated = [x for x in asked if re.search(RECORD_TOPICS[x], f"{summary} {quotes}", re.I)]
    cite = d.cite(**source)
    if missing := [x for x in asked if x not in stated]:
        _not_stated(d, tgt, missing)
    if r["funding_type"] != "unknown":
        named = tgt.name in " ".join(d.lines[-2:])  # the line above already names it
        key = "funding_short" if named else "funding_line"
        d.say(key, name=tgt.name, funding=pick(FUNDING, r["funding_type"], d.lang), cite=cite)
    if summary:
        d.lines.append(f"- {summary} {cite}")
    else:
        _quotes(d, r, "funding")
    d.amounts += money.with_period(summary or quotes)
    return True


def _record_rules(d: Draft, tgt: Target, topics: list[str]) -> bool:
    """Only the sentences about what was asked; a record silent on it is said to be silent."""
    r = tgt.record
    asked = [x for x in topics if x in REQUIREMENT_TOPICS]
    if not asked:
        if not _quotes(d, r, "eligibility"):
            _not_stated(d, tgt, ["eligibility"])
        return True
    texts = [(e["text"], e["url"]) for e in r.get("eligibility", [])]
    texts += [(e["quote"], e["url"]) for e in r.get("evidence", []) if e["supports"] in ("eligibility", "note")]  # fmt: skip
    chosen, silent = [], []
    for topic in asked:
        found = [x for x in texts if re.search(RECORD_TOPICS[topic], x[0], re.I)]
        for text, url in found:
            if all(text.strip(" .") not in seen for seen, _ in chosen):
                chosen.append((text, url))
        if not found:
            silent.append(topic)
    if chosen:
        d.say("official_words", name=r["name"])
        for text, url in chosen[:4]:
            cite = d.cite(**{**_record_source(r, "none", text), "url": url})
            d.lines.append(f"- “{text.strip()}” {cite}")
    if silent:
        _not_stated(d, tgt, silent)
    return True


EU_EEA_CH = set(
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO CH EU".split()
)
#: Rules that exclude citizens of some countries, as the official pages word them.
EXCLUDED = (
    (r"non-EU|outside the EU|not have (dual )?nationality from an EU", EU_EEA_CH),
    (r"outside the United Kingdom", {"GB"}),
    (r"not hold Italian citizenship", {"IT", "EU"}),
    (r"non-Canadian", {"CA"}),
    (r"irrespective of (their|the) (country|nationality)|(all|any) nationalit", set()),
)


def _excluded(record: dict) -> set[str]:
    """Citizenships that the record's own rule excludes."""
    texts = " ".join(e["text"] for e in record.get("eligibility", []))
    return set().union(*(c for p, c in EXCLUDED if re.search(p, texts, re.I)))


def _record_country(d: Draft, tgt: Target, code: str) -> bool:
    """Compare one country with a rule such as "from outside the EU/EEA"."""
    for e in tgt.record.get("eligibility", []):
        for pattern, countries in EXCLUDED:
            if not re.search(pattern, e["text"], re.I):
                continue
            if code == "EU" and countries != EU_EEA_CH:
                continue
            cite = d.cite(**{**_record_source(tgt.record, "none", e["text"]), "url": e["url"]})
            key = "country_rule_not" if code in countries else "country_rule_met"
            d.say(key, name=tgt.name, country=country_name(code), cite=cite)
            d.lines.append(f"- “{e['text'].strip()}” {cite}")
            return True
    return False


def _answer_about(d: Draft, tgt: Target, q: Query) -> bool:
    """Level, provider and host country, straight from the record."""
    facts = tgt.record or tgt.catalog
    if not q.about or not facts:
        return False
    source = (
        _any_source(tgt.record)
        if tgt.record
        else _catalog_source(tgt, None, tgt.catalog["summary"])
    )
    cite = d.cite(**source)
    countries = facts.get("countries") or [facts.get("host_country")]
    values = {
        "levels": ", ".join(pick(LEVEL, x, d.lang) for x in facts["degree_levels"]),
        "provider": facts.get("provider") or "",
        "country": ", ".join(COUNTRIES.get(c, c) for c in countries if c),
    }
    for key in q.about:
        if values[key]:
            d.say(f"about_{key}", name=tgt.name, value=values[key], cite=cite)
    return True


def _answer_record(d: Draft, tgt: Target, q: Query, topics: list[str], today: date):
    """A scholarship known only from its discovery record."""
    r = tgt.record
    fund = [x for x in topics if x in FUND_TOPICS or x in ("funding", "living")]
    if fund and not _record_funding(d, tgt, fund):
        _not_stated(d, tgt, fund)
    if "duration" in topics:
        if r.get("duration_months"):
            spans = r["duration_months"]
            months = " / ".join(str(m) for m in spans)
            years = ""
            if all(m % 12 == 0 for m in spans):
                count = " / ".join(str(m // 12) for m in spans)
                years = f" ({count} {pick(YEARS, spans != [12], d.lang)})"
            d.say("duration", months=months, years=years, cite=d.cite(**_any_source(r)))
        else:
            _not_stated(d, tgt, ["duration"])
    if len(q.citizens) > 1 and "nationality" in topics:
        if any(code in (bad or ()) for code in q.citizens for bad in [_excluded(r)]):
            _record_country(d, tgt, next(c for c in q.citizens if c in _excluded(r)))
            return
        d.say("two_passports")  # then the rule itself, without a verdict
    elif q.citizen and "nationality" in topics:
        if _record_country(d, tgt, q.citizen):
            topics = [x for x in topics if x != "nationality"]
        else:
            d.say("country_not_listed", name=tgt.name, country=country_name(q.citizen))
    if set(topics) & (set(REQUIREMENT_TOPICS) | {"eligibility", "missing"}):
        _record_rules(d, tgt, topics)


YEARS = {True: ("years", "سنوات", "yıl"), False: ("year", "سنة", "yıl")}


def _year_note(d: Draft, tgt: Target, q: Query) -> bool:
    """The question names a year no source covers: say so before showing the newest call."""
    if not q.year:
        return False
    cycles = [c for c in ((tgt.record or {}).get("cycle"), (tgt.catalog or {}).get("cycle"),
                          (tgt.watch or {}).get("cycle")) if c]  # fmt: skip
    dates = [str((tgt.record or {}).get(k) or "")[:4] for k in ("opens", "deadline")]
    covered = {y for c in cycles for y in re.findall(r"20\d\d", c)}
    covered |= {f"20{m}" for c in cycles for m in re.findall(r"/(\d\d)\b", c)}
    if q.cycle:
        known = str(q.cycle) in {c[:4] for c in cycles}
    else:
        known = str(q.year) in covered or str(q.year) in dates
    if not cycles or known:
        return False
    d.say("year_unknown", name=tgt.name, year=q.year, cycle=cycles[0])
    return True


def _answer_target(d: Draft, db, tgt: Target, q: Query, profile, target_level, today) -> bool:
    before = len(d.lines)
    topics = q.topics
    if d.detail and len(q.families) == 1 and not q.levels:
        return True  # the detail was answered from the first call of the family
    asks_me = q.about_me and ({"eligibility", "missing"} & set(topics) or not topics)
    own_rules = q.about_me and {"gpa", "age"} & set(topics)
    if profile is not None and tgt.row and tgt.variant and (asks_me or own_rules or "missing" in topics):  # fmt: skip
        _answer_profile(d, db, tgt, q, profile, target_level, today)
        _old_cycle_note(d, tgt, today)
        return True
    grade, age = claims.grade_of(q.folded), claims.age_of(q.folded, today)
    if (grade or age) and _answer_own_values(d, tgt, q, grade, age, today):
        return True
    if tgt.record and not tgt.catalog and q.levels and not set(q.levels) & set(tgt.record["degree_levels"]):  # fmt: skip
        levels = ", ".join(pick(LEVEL, x, d.lang) for x in tgt.record["degree_levels"])
        asked = ", ".join(pick(LEVEL, x, d.lang) for x in q.levels)
        d.say("level_only", name=tgt.name, levels=levels, asked=asked, cite=d.cite(**_any_source(tgt.record)))  # fmt: skip
    if q.stats and q.year and q.year >= today.year + 1 and _year_note(d, tgt, q):
        return True
    if q.stats:
        return bool(tgt.catalog) and _answer_passages(d, db, tgt, q)
    if "country" in q.about and tgt.catalog and "countries" in q.folded:
        q.about, topics = [], [*topics, "nationality"]  # "Which countries?" → who may apply
    if q.about and (not topics or topics == ["funding"]) and _answer_about(d, tgt, q):
        return True
    if q.about_me and not topics and not tgt.catalog and (tgt.record or {}).get("eligibility"):
        topics = ["eligibility"]  # "I finished school in 2024. Can I get it?"
        if status(tgt.record, today)["status"] == "Closed":
            _answer_deadline(d, tgt, q, today)
    if topics:
        _year_note(d, tgt, q)
    structured_topics = [x for x in topics if x in FUND_TOPICS or x in REQUIREMENT_TOPICS]
    show_all_funds = "funding" in topics and not any(x in FUND_TOPICS for x in topics)
    if (
        topics == ["documents"]
        and tgt.catalog
        and not _uncovered(q, "")
        and _answer_documents(d, db, tgt, q)
    ):
        _old_cycle_note(d, tgt, today)
        return True
    if q.citizen and tgt.catalog and _answer_country(d, db, tgt, q):
        _old_cycle_note(d, tgt, today)
        return True
    show_all_rules = bool({"eligibility", "missing"} & set(topics)) and not any(
        x in REQUIREMENT_TOPICS for x in topics
    )
    dates_only = "deadline" in topics and not (
        structured_topics
        or show_all_funds
        or show_all_rules
        or {"living", "duration"} & set(topics)
    )
    if dates_only and not q.year and tgt.catalog and len(_uncovered(q, "")) >= 2:
        # "until when may partial studies last?" is not about the application deadline
        if _answer_passages(d, db, tgt, q):
            _old_cycle_note(d, tgt, today)
            d.detail = True
            return True
    if "deadline" in topics:
        _answer_deadline(d, tgt, q, today)
    if tgt.catalog and not dates_only:
        funds = (
            _fund_rows(tgt, topics, q) if show_all_funds or set(topics) & set(FUND_TOPICS) else []
        )
        rules = (
            _requirement_rows(tgt, [] if show_all_rules else topics, q)
            if show_all_rules or set(topics) & set(REQUIREMENT_TOPICS)
            else []
        )
        empty = not funds and not rules and bool(topics) and "deadline" not in topics
        held = " ".join([f["item"] + " " + f["quote"] for f in funds]
                        + [r["label"] + " " + r["quote"] for r in rules])  # fmt: skip
        detail = empty or bool({"duration", "living"} & set(topics)) or bool(_uncovered(q, held))
        detail = detail or not (topics or not _asks_detail(q, tgt))
        if rules and topics == ["gpa"]:
            detail = False  # the minimum grades answer it better than any sentence
        found = False
        if "living" in topics and tgt.record and tgt.record.get("funding_summary"):
            found = _record_funding(d, tgt, ["living"])
        if detail and not {"apply"} & set(topics) and not found:
            found = _answer_passages(d, db, tgt, q)
        grades = sum(bool(GRADE.search(r["label"])) for r in rules)  # shown on one line
        if (funds or rules) and not (found and len(funds) + len(rules) - max(0, grades - 1) > 3):
            current = not rules and not _wants_catalog_cycle(q, tgt) and _still_valid(tgt, funds)
            _facts_intro(d, tgt, q, current)
            _bullets(d, tgt, funds, rules, current)
            if not current:
                _old_cycle_note(d, tgt, today)
            if (show_all_rules or own_rules) and q.about_me and profile is None:
                d.notes[t("ask_profile", d.lang)] = True
        elif found and "living" not in topics:
            _old_cycle_note(d, tgt, today)
    elif tgt.record and not dates_only:
        _answer_record(d, tgt, q, topics, today)
        personal = not topics or q.citizens or {"eligibility", "missing"} & set(topics)
        if q.about_me and personal and len(d.lines) > before:
            d.say("no_automatic_check", name=tgt.name)
    if not topics and len(d.lines) == before and _asks_detail(q, tgt):
        return False
    if "apply" in topics or (not topics and len(d.lines) == before):
        _overview(d, tgt, q, today)
    return len(d.lines) > before


def _check_premise(d: Draft, q: Query, start: int, own: list[float]):
    """A number the question takes for granted is compared with the official facts just shown."""
    stated = claims.claimed_numbers(q.folded, own)
    body = " ".join(d.lines[start:])
    if not stated or not re.search(r"\[\d+\]", body):
        return
    shown = claims.numbers_in(body + " " + " ".join(s["quote"] for s in d.sources))
    wrong = [written for n, written in stated.items() if n not in shown]
    if wrong:
        text = ", ".join(wrong[:2])
        d.lines.insert(start, t("premise_wrong", d.lang, claim=f"“{text}”"))
    elif claims.CONFIRM.search(q.folded):
        d.lines.insert(start, t("premise_ok", d.lang))


def _conclude(d: Draft, q: Query, amounts: list[list[tuple]], names: list[str]):
    """One sentence for a comparison, only when the values can be ranked."""
    first = None
    ends = {name: end for end, name in reversed(d.ends)}
    if "deadline" in q.topics or not q.topics:
        dated = sorted((ends[n], n) for n in names if n in ends)
        if len(dated) == len(names) and len(dated) > 1:
            key = "compare_same" if dated[0][0] == dated[-1][0] else "compare_first"
            d.lines += ["", t(key, d.lang, name=dated[0][1], date=day(dated[0][0], d.lang))]
            first = dated[0][1]
    if {"stipend", "funding"} & set(q.topics) and len(amounts) > 1 and all(amounts):
        units = {(c, p) for own in amounts for _, c, p in own}
        ranked = sorted(zip(amounts, names), key=lambda x: -min(v for v, _, _ in x[0]))
        if len(units) == 1 and None not in {p for _, p in units} and min(v for v, _, _ in ranked[0][0]) > max(v for v, _, _ in ranked[1][0]):  # fmt: skip
            key = "compare_more_too" if ranked[0][1] == first else "compare_more"
            d.lines += [t(key, d.lang, name=ranked[0][1])]
        elif len(units) > 1:
            d.lines += ["", t("compare_units", d.lang)]


def _convert(d: Draft, db, q: Query, wanted: list[str], written: tuple | None):
    """Add converted amounts under the facts. The rate is cited like any other source."""
    code = money.unsupported(q.folded)
    if code and not wanted:
        d.lines += ["", t("rate_unsupported", d.lang, code=code)]
        return
    target = next((c for c in wanted if not written or c != written[1]), None)
    if not target:
        return
    items = [(v, c) for v, c, _ in d.amounts if c != target]
    if written and written[1] != target:
        items = [written]
    items = list(dict.fromkeys(items))[:4]
    if not items:
        return
    lines, when = [], ""
    for value, source in items:
        found = money.rate(db, source, target)
        if not found:
            d.lines += ["", t("rate_missing", d.lang)]
            return
        when = found["date"]
        cite = d.cite(
            key=f"rate:{source}-{target}", title="European Central Bank reference rate (Frankfurter)",
            quote=f"1,000 {source} = {found['rate'] * 1000:,.4g} {target} ({when})",
            url="https://frankfurter.dev", page=None, cycle=when, level=None, checked=when,
        )  # fmt: skip
        result = money.show(value * found["rate"], target)
        lines.append(t("converted", d.lang, amount=money.show(value, source), result=result, cite=cite))  # fmt: skip
    d.lines += ["", *lines, t("rate_note", d.lang, date=when)]


SMALL_TALK = set(
    """tell about what which give information info details explain describe please know want need
    more summary overview scholarship scholarships programme program master masters master's phd
    doctoral doctorate bachelor graduate degree the and for with bana hakkinda bilgi ver nedir burs
    bursu bursunu hukumeti yuksek lisans doktora ما هي هو عن اخبرني معلومات منحه المنحه حدثني اشرح لي
    الماجستير الدكتوراه للماجستير للدكتوراه""".split()
)


def _asks_detail(q: Query, tgt: Target) -> bool:
    """True when words are left that name something the answer would have to cover."""
    name = set(re.findall(r"\w+", fold(tgt.name + " " + (tgt.record or {}).get("name", ""))))
    names = PROGRAMME_NAMES.sub(" ", q.folded)
    for family in q.families:
        for pattern in FAMILY_WORDS[family].values():
            names = re.sub(pattern + r"\w*", " ", names) if pattern else names
    left = {w for w in re.findall(r"[^\W\d]{3,}", names)} - name - SMALL_TALK
    return bool(left) and not CHAT.fullmatch(q.folded)


CHAT = re.compile(r"\W*(and|or|what about|how about|peki|ya|ماذا عن|وماذا عن)?\W*[\w' ]{0,25}\W*")


def _overview(d: Draft, tgt: Target, q: Query, today: date):
    if "apply" in q.topics:
        base = tgt.record or {}
        url = base.get("official_url") or (tgt.catalog or {}).get("official_url")
        source = (_record_source(base, "status") or _any_source(base)) if base else None
        cite = d.cite(**source) if source else ""
        d.say("apply", link=url, cite=cite)
    if "deadline" not in q.topics:
        _answer_deadline(d, tgt, q, today)
    if q.topics:
        return
    if tgt.catalog:
        _facts_intro(d, tgt, q)
        _bullets(d, tgt, _fund_rows(tgt, [], q), [])
        _old_cycle_note(d, tgt, today)
    elif tgt.record.get("funding_type") != "unknown":
        if source := _record_source(tgt.record, "funding"):
            funding = pick(FUNDING, tgt.record["funding_type"], d.lang)
            d.say("funding_line", name=tgt.name, funding=funding, cite=d.cite(**source))


# ------------------------------------------------------------------------------ searching
def _closed_line(d: Draft, closed: list[dict]):
    if closed:
        names = [f"{r['name']} {d.cite(**_any_source(r))}" for r in closed[:3]]
        d.lines += ["", t("list_closed", d.lang, names="; ".join(names))]


def _answer_list(d: Draft, q: Query, records: dict, target_level: str | None, today: date):
    levels = q.levels or ([target_level] if target_level and q.about_me else [])
    d.used_profile = bool(levels and not q.levels)
    found, closed = [], []
    for r in records.values():
        s = status(r, today)
        end = as_date(r.get("deadline"))
        if levels and not set(levels) & set(r["degree_levels"]):
            continue
        if q.countries and not set(q.countries) & set(r["countries"]):
            continue
        if (
            q.fields
            and not set(q.fields) & set(r["fields"])
            and r["source_key"] == "erasmus_mundus"
        ):
            continue
        if q.fields and r["fields"] and not set(q.fields) & set(r["fields"]):
            continue
        if q.full and r["funding_type"] != "full":
            continue
        if s["status"] == "Closed":
            if r["source_key"] != "erasmus_mundus" and not q.period:
                closed.append(r)
            continue
        if q.open and s["status"] != "Open":
            continue
        if q.period and not (end and q.period[0] <= end <= q.period[1]):
            continue
        # Scholarships first, then degree programmes that offer scholarships.
        programme = r["source_key"] == "erasmus_mundus"
        funded = {"full": 0, "partial": 0, "unknown": 1}[r["funding_type"]]
        soon = {"Open": 0, "Upcoming": 1, "Unknown": 2}[s["status"]]
        found.append(
            ((programme, funded, soon if not end else 0, end or date.max, r["name"]), r, s, end)
        )
    found.sort(key=lambda x: x[0])
    d.kind = "list"
    params = [("level", x) for x in levels] + [("country", c) for c in q.countries]
    params += [("field", f) for f in q.fields]
    params += [("funding", "full")] if q.full else []
    params += [("status", "Open")] if q.open else []
    if q.period:
        params += [("deadline_from", q.period[0].isoformat()), ("deadline_to", q.period[1].isoformat())]  # fmt: skip
    place_asked = bool(q.countries or q.fields)
    if not found:
        d.say("list_none")
        _closed_line(d, closed if place_asked else [])
        d.link("link_discover", "/discover")
        return
    what = t({(True, True): "what_full_open", (True, False): "what_full", (False, True): "what_open"}
             .get((q.full, q.open), "what_all"), d.lang)  # fmt: skip
    if len(levels) == 1:
        what += f" ({pick(LEVEL, levels[0], d.lang)})"
    scholarships = [x for x in found if x[1]["source_key"] != "erasmus_mundus"]
    programmes = len(found) - len(scholarships)
    # Degree programmes are listed only when no scholarship matches; otherwise they get one line.
    shown = scholarships or found
    d.say("list_intro" if scholarships else "list_intro_programmes", count=len(shown), what=what)
    for _, r, s, end in shown[:5]:
        source = _record_source(r, "deadline") if end else None
        cite = d.cite(**(source or _any_source(r)))
        opens = as_date(r.get("opens"))
        if end:
            when = t("until", d.lang, date=day(end, d.lang))
        elif opens and opens > today:
            when = t("opens_on", d.lang, date=day(opens, d.lang))
        elif s["status"] == "Open":
            when = t("open_check", d.lang)
        else:
            when = t("date_unknown", d.lang)
        names = [COUNTRIES.get(c, c) for c in r["countries"]]
        place = ", ".join(names[:3]) + (" …" if len(names) > 3 else "")
        row = t("list_row", d.lang, name=r["name"], place=place or t("all_countries", d.lang),
                funding=pick(FUNDING, r["funding_type"], d.lang), when=when, cite=cite)  # fmt: skip
        d.lines.append(f"- {row}")
    if scholarships and programmes:
        d.lines.append("")
        d.say("list_programmes", count=programmes)
    if place_asked and len(shown) < 4:
        _closed_line(d, closed)
    if q.personal or q.about_me:
        d.notes[t("list_unchecked", d.lang)] = True
    d.link("link_discover", "/discover" + (f"?{urlencode(params)}" if params else ""))


# ------------------------------------------------------------------------------ entry point
THANKS = re.compile(r"\W*(thanks?( you| a lot| so much)?|tesekkur\w*|sag ?ol|شكرا\w*)( \w+)?\W*$")
GREETING = re.compile(
    r"\W*(hi|hello|hey|thanks?( you)?|good (morning|evening)|merhaba|selam|tesekkurler|"
    r"مرحبا|السلام عليكم|اهلا|شكرا)\W*$"
)


def _apply_context(q: Query, context: dict | None):
    """A follow-up such as "and for a PhD?" keeps the scholarship and topic of the last answer."""
    if not context or q.unknown_name or q.search:
        return
    topics = [x for x in context.get("topics", []) if x in CLARIFY_TOPICS]
    if q.families or q.slugs:  # "what about Radboud?" asks the same thing about another one
        if not q.topics and (q.continues or len(q.folded.split()) <= 4):
            q.topics = topics
        return
    q.families = [f for f in context.get("families", []) if f in FAMILIES]
    q.slugs = [s for s in context.get("slugs", []) if isinstance(s, str)][:3]
    if not q.levels and context.get("level") in LEVEL:
        q.levels = [context["level"]]
    if not q.topics:
        q.topics = topics if q.levels or q.year or money.currencies(q.folded) else []


CACHE_SIZE, CACHE_SECONDS = 400, 1800
_answers: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()
_answers_lock = threading.Lock()


def compose(
    db,
    question: str,
    *,
    profile: dict | None = None,
    target_level: str | None = None,
    context: dict | None = None,
    lang: str | None = None,
    today: date | None = None,
) -> dict:
    """``profile`` is passed only when the student switched "Use my profile" on.

    Answers from public sources are kept in memory for half an hour. An answer that used a profile,
    or a question with the student's own grade or age, is never kept."""
    started = time.perf_counter()
    today = today or date.today()
    rows = store.rows(db)
    private = profile is not None or bool(claims.FIRST_PERSON.search(fold(question)))
    key = (fold(question).strip(), repr(sorted((context or {}).items())), lang, today, id(rows))
    if not private:
        with _answers_lock:
            kept = _answers.get(key)
        if kept and time.monotonic() - kept[0] < CACHE_SECONDS:
            return {**copy.deepcopy(kept[1]), "ms": round((time.perf_counter() - started) * 1000)}
    answer = _compose(db, question, rows, profile, target_level, context, lang, today)
    if not private and "rate_missing" not in answer.pop("flags"):
        with _answers_lock:
            _answers[key] = (time.monotonic(), copy.deepcopy(answer))
            while len(_answers) > CACHE_SIZE:
                _answers.popitem(last=False)
    answer.pop("flags", None)
    return {**answer, "ms": round((time.perf_counter() - started) * 1000)}


def _compose(db, question, rows, profile, target_level, context, lang, today) -> dict:
    records = {r["slug"]: r for r in rows}
    q = understand(question, rows, today)
    if lang:
        q.lang = lang
    wanted = money.currencies(q.folded)
    written = money.asked_amount(q.folded)
    foreign = bool(wanted or money.unsupported(q.folded))
    converting = foreign and bool(money.CONVERT.search(q.folded) or not written)
    if (
        q.levels
        or q.topics
        or q.about
        or q.year
        or foreign
        or q.compare
        or (q.continues and context)
    ):
        _apply_context(q, context)
    money_topics = set(FUND_TOPICS) | {"funding", "living"}
    if converting and not money_topics & set(q.topics):
        q.topics = [*q.topics, "funding"]
    d = Draft(lang=q.lang)
    targets: list[Target] = []
    unanswered: list[Target] = []
    named = bool(q.families or q.slugs)
    if q.chances:
        d.kind = "refuse"
        d.say("chances")
        d.link("link_analyses", "/analyses")
    elif named:
        targets, uncovered = targets_for(db, q, records)
        if q.compare and len(targets) > 1 and not q.topics:
            q.topics = ["deadline", "funding"]
        amounts: list[list[tuple]] = []
        grade, age = claims.grade_of(q.folded), claims.age_of(q.folded, today)
        own = [x for x in (grade and grade.value, grade and grade.scale, *(age or ()), converting and written and written[0]) if x]  # fmt: skip
        for tgt in targets:
            part, paid = len(d.lines), len(d.amounts)
            # The level was not named and one level is answered: no long quotes about the other.
            d.brief = bool(part) and not q.levels and len(q.families) == 1
            if d.lines:
                d.lines.append("")
                part += 1
            if not _answer_target(d, db, tgt, q, profile, target_level, today):
                del d.lines[max(0, part - 1) :]
                unanswered.append(tgt)
            elif not d.used_profile and len(targets) == 1:
                _check_premise(d, q, part, own)
            amounts.append(d.amounts[paid:])
            if tgt.record and tgt.record["source_key"] == "erasmus_mundus":
                d.notes[t("is_programme", d.lang)] = True
        if not d.lines:
            for tgt in unanswered:
                d.say("not_stated", name=tgt.name)
            d.kind = "none" if targets else d.kind
        if not targets:
            d.kind = "none"
            level = pick(LEVEL, q.levels[0], d.lang) if q.levels else ""
            d.say("level_not_covered" if uncovered else "nothing_found", name=uncovered or "", level=level)  # fmt: skip
            d.link("link_discover", "/discover")
        elif q.compare and len(targets) > 1:
            _conclude(d, q, amounts, [x.name for x in targets])
        if converting and d.kind != "none":
            _convert(d, db, q, wanted, written)
    elif converting and written and wanted[1:]:
        _convert(d, db, q, wanted, written)
    elif "erasmus" in q.folded and not q.levels and not q.search:
        count = sum(r["source_key"] == "erasmus_mundus" for r in records.values())
        d.say("erasmus", count=count)
        d.link("link_discover", "/discover?source=erasmus_mundus")
    elif q.unknown_name and not q.search:
        d.kind = "none"
        d.say("unknown_name", name=q.unknown_name)
        d.link("link_import", "/scholarships/new?tab=import")
    elif q.search or (q.period and q.related) or (q.countries and q.related):
        _answer_list(d, q, records, target_level if profile is not None else None, today)
    elif q.topics and q.related and set(q.topics) & CLARIFY_TOPICS and _asks_scholarship(q):
        d.kind = "clarify"
        d.say("clarify")
        d.options = QUICK_CHOICES
    elif THANKS.match(q.folded):
        d.kind = "greeting"
        d.say("thanks")
    elif GREETING.match(q.folded):
        d.kind = "greeting"
        d.say("greeting")
    else:
        d.kind = "none"
        d.say("nothing_found" if q.related else "abstain")
        d.link("link_discover", "/discover")
    if d.notes:
        d.lines += ["", *d.notes]
    shown = [x for x in targets if x not in unanswered or len(unanswered) == len(targets)][:3]
    for tgt in shown:
        official = (tgt.record or {}).get("official_url") or (tgt.catalog or {}).get("official_url")
        if len(shown) == 1 and official and urlsplit(official).scheme in {"http", "https"}:
            d.link("link_official", official, "official")  # several: the sources list them
        slug = (tgt.record or {}).get("slug")
        if slug:
            d.link("link_details", f"/discover/{slug}", name=tgt.name if len(shown) > 1 else "")
    return {
        "text": re.sub(r"\n{3,}", "\n\n", "\n".join(d.lines)).strip(),
        "lang": d.lang,
        "kind": d.kind,
        "sources": d.sources,
        "links": d.links[:4],
        "options": d.options,
        "followups": _followups(d, q, [x for x in targets if x not in unanswered]),
        "used_profile": d.used_profile,
        "overall": d.overall,
        "context": {
            "families": q.families,
            "slugs": [s for s in q.slugs if s not in FAMILY_OF_SLUG],
            "level": q.level,
            "topics": q.topics,
        },
        "flags": ["rate_missing"] if t("rate_missing", d.lang) in d.lines else [],
    }


def _followups(d: Draft, q: Query, targets: list[Target]) -> list[str]:
    """Up to three next questions about the same scholarship, only where the records can answer."""
    same = len(q.families) == 1 and not q.compare  # e.g. the master's and doctoral calls
    if not targets or (len(targets) > 1 and not same) or d.kind not in ("facts", "passages"):
        return []
    r = next((x.record for x in targets if x.record), None) or {}
    c = any(x.catalog for x in targets)
    kinds = {rule["kind"] for x in targets if x.catalog for rule in x.catalog["requirements"]}
    known = {
        "deadline": bool(r.get("deadline") or c),
        "funding": bool(c) or r.get("funding_type") not in (None, "unknown"),
        "eligibility": bool(c or r.get("eligibility")),
        "documents": "document" in kinds,
        "nationality": "nationality" in kinds,
    }
    asked = set(q.topics) | (
        {"funding"} if set(q.topics) & (set(FUND_TOPICS) | {"living"}) else set()
    )
    return [t(f"next_{k}", d.lang) for k, ok in known.items() if ok and k not in asked][:3]


def _asks_scholarship(q: Query) -> bool:
    """ "How old is the universe?" has a topic word but nothing to do with scholarships."""
    return len(q.folded.split()) <= 9 or bool(
        re.search(r"scholarship|appl|basvur|burs|منح|تقديم", q.folded)
    )
