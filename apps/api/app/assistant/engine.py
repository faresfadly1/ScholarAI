"""Compose an answer from verified records and official passages. No language model is involved.

Rules that keep citations honest:

* a record is used only for the degree level the student asked about, so doctoral facts are never
  cited for a master's question;
* dates come from the newest confirmed cycle; an older cycle is used only when the student names it
  or as clearly labelled history;
* whatever a source does not state is said to be unknown.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode, urlsplit

from sqlalchemy import select

from app.assistant.texts import (
    FUNDING,
    LEVEL,
    MISSING,
    PERIOD,
    STATUS,
    catalog_label,
    day,
    pick,
    t,
)
from app.assistant.understand import FAMILIES as FAMILY_WORDS
from app.assistant.understand import Query, fold, understand
from app.core.config import settings
from app.discovery import store
from app.discovery.countries import COUNTRIES
from app.discovery.records import as_date, status
from app.genai import catalog as catalog_service
from app.models.knowledge import CatalogScholarship, KbDocument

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
}
CLARIFY_TOPICS = (
    set(FUND_TOPICS) | set(REQUIREMENT_TOPICS) | {"deadline", "apply", "funding", "eligibility"}
)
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

    def cite(self, **source) -> str:
        for known in self.sources:
            if (known["key"], known["quote"]) == (source["key"], source["quote"]):
                return f"[{known['n']}]"
        self.sources.append({"n": len(self.sources) + 1, **source})
        return f"[{len(self.sources)}]"

    def say(self, key: str, **values):
        self.lines.append(t(key, self.lang, **values))

    def link(self, key: str, url: str, kind: str = "app"):
        if url and all(x["url"] != url for x in self.links):
            self.links.append({"label": t(key, self.lang), "url": url, "kind": kind})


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
    if not families:
        named = [records[s] for s in slugs if s in records]
        exact = [r for r in named if not q.levels or set(r["degree_levels"]) & set(q.levels)]
        out += [Target(name=r["name"], record=r) for r in (exact or named)[:2]]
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
            if research or "degree programme" in f["item"]:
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


def _facts_intro(d: Draft, tgt: Target, q: Query):
    values = dict(name=tgt.name, cycle=tgt.catalog["cycle"])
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


def _bullets(d: Draft, tgt: Target, funds: list[dict], rules: list[dict]):
    for f in funds:
        cite = d.cite(**_catalog_source(tgt, f["page"], f["quote"], f["degree_level"]))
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
    "documents": "required application documents",
    "apply": "how to submit the online application",
    "funding": "provisions covered by the scholarship",
    "eligibility": "eligibility criteria",
}
SENTENCE = re.compile(r"(?<=[.!?;:])\s+(?=[A-Z(“\"●○➢•-])|\s+(?=[●○➢•◈■])")
#: Calibrated on the development questions only (eval/assistant_v3).
PASSAGE_THRESHOLD = 0.65


PROGRAMME_NAMES = re.compile(
    r"\b(the )?(stipendium( hungaricum)?( scholarship)?|global korea scholarship|gks(-g)?|sh)\b",
    re.I,
)
COUNTS = re.compile(r"\b(one|two|three|four|five|six|\d+)\b", re.I)


def _best_excerpt(text: str, words: set[str], count: bool, limit: int = 320) -> tuple[int, str]:
    """The sentence that shares most words with the question; for "how many", one with a number."""
    parts = [p.strip(" ●○➢•◈■-") for p in SENTENCE.split(re.sub(r"\s+", " ", text)) if p.strip()]
    if not parts:
        return 0, text[:limit]

    def score(part):
        own = set(re.findall(r"[a-z]{3,}", fold(part)))
        shared = sum(any(o.startswith(w[:6]) for o in own) for w in words)
        return shared + (2 if count and shared and COUNTS.search(part) else 0)

    best = max(range(len(parts)), key=lambda i: (score(parts[i]), -i))
    excerpt = parts[best]
    for following in parts[best + 1 : best + 3]:
        if len(excerpt) >= 90 and not excerpt.endswith("?"):
            break
        excerpt += " " + following
    if len(excerpt) > limit:
        excerpt = excerpt[:limit].rsplit(" ", 1)[0] + " …"
    return score(parts[best]), excerpt


def passages(db, q: Query, keys: list[str], limit: int = 2) -> list[dict]:
    from app.genai.rerank import get_reranker
    from app.genai.retrieval import Filters, hybrid_search

    english = PROGRAMME_NAMES.sub("the scholarship", q.question) if q.lang == "en" else ""
    query = " ".join([english, *(QUERY_WORDS.get(x, "") for x in q.topics)]).strip()
    if not query:
        return []
    found, _ = hybrid_search(
        db, [query], settings.kb_default_strategy, settings.kb_embedding_model, 14,
        Filters(source_keys=keys, current_only=True),
    )  # fmt: skip
    if not found:
        return []
    ranked = get_reranker(None).rerank(query, found, 5)
    good = [c for c in ranked if c.scores.get("rerank", 0) >= PASSAGE_THRESHOLD]
    if fee := re.search(r"(application|processing) fee", q.folded):
        good = [c for c in good if fee[0] in fold(c.text)]
    if not good:
        return []
    documents = {
        k: d for k, d in db.execute(select(KbDocument.source_key, KbDocument)
                                    .where(KbDocument.source_key.in_(keys))).all()
    }  # fmt: skip
    ignore = {
        "stipendium",
        "hungaricum",
        "scholarship",
        "korea",
        "global",
        "what",
        "does",
        "have",
        "many",
        "can",
        "the",
        "for",
        "how",
        "are",
    }
    words = {w for w in re.findall(r"[a-z]{3,}", fold(query))} - ignore
    count = bool(re.search(r"how many|kac tane|كم عدد", q.folded))
    excerpts = [(*_best_excerpt(c.text, words, count), c) for c in good]
    top = max(score for score, _, _ in excerpts)
    out = []
    for _, excerpt, c in [x for x in excerpts if x[0] == top][:limit]:
        doc = documents.get(c.source_key)
        url = c.source_url + (f"#page={c.page_start}" if ".pdf" in c.source_url.lower() else "")
        out.append(
            {
                "key": f"document:{c.source_key}",
                "title": c.title,
                "quote": excerpt,
                "url": url,
                "page": c.page_start if c.paginated else None,
                "cycle": c.version_label,
                "level": None,
                "checked": doc.retrieved_at.isoformat() if doc else None,
            }
        )
    return out


def _answer_passages(d: Draft, db, tgt: Target, q: Query) -> bool:
    if not tgt.variant or d.brief:
        return False
    found = [p for p in passages(db, q, tgt.variant["kb"]) if p not in d.sources]
    if not found:
        return False
    d.say("passages", name=tgt.name)
    for source in found:
        d.lines.append(f"- “{source['quote']}” {d.cite(**source)}")
    d.kind = "passages"
    return True


# ------------------------------------------------------------------------------ one scholarship
def _answer_target(d: Draft, db, tgt: Target, q: Query, profile, target_level, today) -> bool:
    before = len(d.lines)
    topics = q.topics
    asks_me = q.about_me and ({"eligibility", "missing"} & set(topics) or not topics)
    if profile is not None and tgt.row and tgt.variant and (asks_me or "missing" in topics):
        _answer_profile(d, db, tgt, q, profile, target_level, today)
        _old_cycle_note(d, tgt, today)
        return True
    structured_topics = [x for x in topics if x in FUND_TOPICS or x in REQUIREMENT_TOPICS]
    show_all_funds = "funding" in topics and not any(x in FUND_TOPICS for x in topics)
    show_all_rules = bool({"eligibility", "missing"} & set(topics)) and not any(
        x in REQUIREMENT_TOPICS for x in topics
    )
    dates_only = "deadline" in topics and not (
        structured_topics or show_all_funds or show_all_rules
    )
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
        specific = _too_specific(q, funds, rules, topics)
        if (funds or rules) and not specific:
            _facts_intro(d, tgt, q)
            _bullets(d, tgt, funds, rules)
            _old_cycle_note(d, tgt, today)
            if show_all_rules and q.about_me and profile is None:
                d.say("ask_profile")
        elif specific or (
            not {"apply", "deadline"} & set(topics) and (topics or _asks_detail(q, tgt))
        ):
            if _answer_passages(d, db, tgt, q):
                _old_cycle_note(d, tgt, today)
            elif funds or rules:
                _facts_intro(d, tgt, q)
                _bullets(d, tgt, funds, rules)
                _old_cycle_note(d, tgt, today)
    elif tgt.record and not dates_only:
        r = tgt.record
        fund_topics = set(topics) & (set(FUND_TOPICS) | {"funding"})
        if fund_topics:
            source = _record_source(r, "funding")
            if source and r["funding_type"] != "unknown":
                d.say("funding_line", name=tgt.name, funding=pick(FUNDING, r["funding_type"], d.lang), cite=d.cite(**source))  # fmt: skip
                if r.get("funding_summary"):
                    d.lines.append(f"“{r['funding_summary']}” {d.cite(**source)}")
                else:
                    _quotes(d, r, "funding")
        if set(topics) == {"documents"} and not any(
            re.search(r"document|transcript|letter|certificate|\bcv\b", e["text"], re.I)
            for e in r.get("eligibility", [])
        ):
            return False  # other rules are no answer to "which documents"
        if set(topics) & (set(REQUIREMENT_TOPICS) | {"eligibility", "missing"}):
            _quotes(d, r, "eligibility")
    if not topics and len(d.lines) == before and _asks_detail(q, tgt):
        return False
    if "apply" in topics or (not topics and len(d.lines) == before):
        _overview(d, tgt, q, today)
    return len(d.lines) > before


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


def _too_specific(q: Query, funds, rules, topics) -> bool:
    """ "How many", "can I", "must I": a detail the short record does not hold. Look in the call."""
    if q.lang != "en" or not (funds or rules):
        return False
    held = fold(
        " ".join([f["item"] + f["quote"] for f in funds] + [r["label"] + r["quote"] for r in rules])
    )
    asked = {w for w in re.findall(r"[a-z]{5,}", q.folded)} - {
        "scholarship", "stipendium", "hungaricum", "korea", "korean", "global", "graduate", "master",
        "masters", "doctoral", "bachelor", "degree", "programme", "program", "programmes", "apply",
        "applying", "minimum", "maximum", "required", "requirement", "requirements", "eligible",
        "eligibility", "student", "students", "monthly", "money", "month", "there", "which", "would",
        "could", "should", "about", "cover", "covers", "hungary", "government", "someone", "limit",
        "mandatory", "contribution", "funding", "documents", "document", "amount", "yearly", "level",
        "choose", "select",
    }  # fmt: skip
    return bool(asked) and "how many" in q.folded and not all(w[:6] in held for w in asked)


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
def _answer_list(d: Draft, q: Query, records: dict, target_level: str | None, today: date):
    levels = q.levels or ([target_level] if target_level and q.about_me else [])
    d.used_profile = bool(levels and not q.levels)
    found = []
    for r in records.values():
        s = status(r, today)
        end = as_date(r.get("deadline"))
        if s["status"] == "Closed" or (levels and not set(levels) & set(r["degree_levels"])):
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
    if not found:
        d.say("list_none")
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
    if q.personal or q.about_me:
        d.notes[t("list_unchecked", d.lang)] = True
    d.link("link_discover", "/discover" + (f"?{urlencode(params)}" if params else ""))


# ------------------------------------------------------------------------------ entry point
GREETING = re.compile(
    r"\W*(hi|hello|hey|thanks?( you)?|good (morning|evening)|merhaba|selam|tesekkurler|"
    r"مرحبا|السلام عليكم|اهلا|شكرا)\W*$"
)


def _apply_context(q: Query, context: dict | None):
    """A follow-up such as "and for a PhD?" keeps the scholarship and topic of the last answer."""
    if not context:
        return
    if not (q.families or q.slugs or q.unknown_name or q.search):
        q.families = [f for f in context.get("families", []) if f in FAMILIES]
        q.slugs = [s for s in context.get("slugs", []) if isinstance(s, str)][:3]
        if not q.levels and context.get("level") in LEVEL:
            q.levels = [context["level"]]
        if not q.topics and (q.levels or q.year):
            q.topics = [x for x in context.get("topics", []) if x in CLARIFY_TOPICS]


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
    """``profile`` is passed only when the student switched "Use my profile" on."""
    started = time.perf_counter()
    today = today or date.today()
    records = {r["slug"]: r for r in store.rows(db)}
    q = understand(question, list(records.values()), today)
    if lang:
        q.lang = lang
    follow_up = bool(q.levels or q.topics or q.year)
    if follow_up:
        _apply_context(q, context)
    d = Draft(lang=q.lang)
    targets: list[Target] = []
    unanswered: list[Target] = []
    named = bool(q.families or q.slugs)
    if q.chances:
        d.kind = "refuse"
        d.say("chances")
        d.link("link_applications", "/applications")
    elif named:
        targets, uncovered = targets_for(db, q, records)
        for tgt in targets:
            part = len(d.lines)
            # The level was not named and one level is answered: no long quotes about the other.
            d.brief = bool(part) and not q.levels and len(q.families) == 1
            if d.lines:
                d.lines.append("")
            if not _answer_target(d, db, tgt, q, profile, target_level, today):
                del d.lines[part:]
                unanswered.append(tgt)
        if not d.lines:
            for tgt in unanswered:
                d.say("not_stated", name=tgt.name)
        if not targets:
            d.kind = "none"
            level = pick(LEVEL, q.levels[0], d.lang) if q.levels else ""
            d.say("level_not_covered" if uncovered else "nothing_found", name=uncovered or "", level=level)  # fmt: skip
            d.link("link_discover", "/discover")
    elif "erasmus" in q.folded and not q.levels and not q.search:
        count = sum(r["source_key"] == "erasmus_mundus" for r in records.values())
        d.say("erasmus", count=count)
        d.link("link_discover", "/discover?kind=programme")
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
    elif GREETING.match(q.folded):
        d.kind = "greeting"
        d.say("greeting")
    else:
        d.kind = "none"
        d.say("nothing_found" if q.related else "abstain")
        d.link("link_discover", "/discover")
    if d.notes:
        d.lines += ["", *d.notes]
    for tgt in [x for x in targets if x not in unanswered or len(unanswered) == len(targets)][:2]:
        official = (tgt.record or {}).get("official_url") or (tgt.catalog or {}).get("official_url")
        if official and urlsplit(official).scheme in {"http", "https"}:
            d.link("link_official", official, "official")
        slug = (tgt.record or {}).get("slug")
        if slug:
            d.link("link_details", f"/discover/{slug}")
    return {
        "text": "\n".join(d.lines).strip(),
        "lang": d.lang,
        "kind": d.kind,
        "sources": d.sources,
        "links": d.links[:4],
        "options": d.options,
        "used_profile": d.used_profile,
        "context": {
            "families": q.families,
            "slugs": [s for s in q.slugs if s not in FAMILY_OF_SLUG],
            "level": q.level,
            "topics": q.topics,
        },
        "ms": round((time.perf_counter() - started) * 1000),
    }


def _asks_scholarship(q: Query) -> bool:
    """ "How old is the universe?" has a topic word but nothing to do with scholarships."""
    return len(q.folded.split()) <= 9 or bool(
        re.search(r"scholarship|appl|basvur|burs|منح|تقديم", q.folded)
    )
