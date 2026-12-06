"""Verified scholarship catalog: seeding (with quote verification), queries and deterministic
eligibility checks against a student's structured profile.

The deterministic checks here are authoritative for numeric/date rules. The language model may
explain them but never overrides them (the pipeline reports any disagreement).
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.models.knowledge import (
    CatalogFunding,
    CatalogRequirement,
    CatalogScholarship,
    KbDocument,
    KbPage,
    University,
)

API_ROOT = Path(__file__).resolve().parents[2]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().lower()


def seed_catalog(db) -> dict:
    data = yaml.safe_load((API_ROOT / settings.kb_catalog).read_text())
    verified_at = data["last_verified_at"]
    for uni in data["universities"]:
        row = db.scalar(select(University).where(University.name == uni["name"]))
        if row is None:
            db.add(University(**uni))
    db.flush()
    problems: list[str] = []
    loaded = 0
    for item in data["scholarships"]:
        doc = db.scalar(select(KbDocument).where(KbDocument.source_key == item["source_key"]))
        if doc is None:
            problems.append(f"{item['slug']}: source document {item['source_key']} not ingested")
            continue
        pages = {
            p.page: _norm(p.text)
            for p in db.scalars(select(KbPage).where(KbPage.document_id == doc.id))
        }

        def verify(row, slug=item["slug"]):
            if _norm(row["quote"]) not in pages.get(row["page"], ""):
                problems.append(f"{slug}: quote not found on page {row['page']}: {row['quote']!r}")
                return False
            return True

        scholarship = db.scalar(
            select(CatalogScholarship).where(CatalogScholarship.slug == item["slug"])
        )
        fields = {
            k: item[k]
            for k in [
                "name",
                "provider",
                "host_country",
                "degree_levels",
                "cycle",
                "application_opens",
                "application_deadline",
                "deadline_note",
                "official_url",
                "source_key",
                "summary",
                "eligible_nationalities",
                "nationality_rule",
            ]
        }
        if scholarship is None:
            scholarship = CatalogScholarship(
                slug=item["slug"], last_verified_at=verified_at, **fields
            )
            db.add(scholarship)
            db.flush()
        else:
            for k, v in fields.items():
                setattr(scholarship, k, v)
            scholarship.last_verified_at = verified_at
        db.execute(
            delete(CatalogRequirement).where(CatalogRequirement.scholarship_id == scholarship.id)
        )
        db.execute(delete(CatalogFunding).where(CatalogFunding.scholarship_id == scholarship.id))
        for req in item.get("requirements", []):
            if not verify(req):
                continue
            db.add(
                CatalogRequirement(
                    scholarship_id=scholarship.id,
                    kind=req["kind"],
                    label=req["label"],
                    degree_level=req.get("degree_level"),
                    operator=req.get("operator"),
                    value_num=req.get("value_num"),
                    value_text=req.get("value_text"),
                    scale=req.get("scale"),
                    mandatory=req.get("mandatory", True),
                    source_page=req["page"],
                    source_quote=req["quote"],
                )
            )
        for fund in item.get("funding", []):
            if not verify(fund):
                continue
            db.add(
                CatalogFunding(
                    scholarship_id=scholarship.id,
                    item=fund["item"],
                    degree_level=fund.get("degree_level"),
                    amount=fund.get("amount"),
                    currency=fund.get("currency"),
                    period=fund["period"],
                    note=fund.get("note", ""),
                    source_page=fund["page"],
                    source_quote=fund["quote"],
                )
            )
        loaded += 1
    db.commit()
    if problems:
        raise ValueError("Catalog verification failed:\n" + "\n".join(problems))
    return {"scholarships": loaded, "universities": len(data["universities"])}


def cycle_status(s: CatalogScholarship, today: date | None = None) -> dict:
    today = today or date.today()
    if s.application_deadline and s.application_deadline < today:
        return {
            "status": "Closed",
            "label": f"Closed — the {s.cycle} cycle ended on {s.application_deadline:%d %b %Y}. "
            "Check the official site for the next call.",
        }
    if s.application_opens and s.application_opens > today:
        return {"status": "Upcoming", "label": f"Opens {s.application_opens:%d %b %Y}"}
    if s.application_deadline:
        days = (s.application_deadline - today).days
        return {"status": "Open", "label": f"Open — {days} days left", "days_left": days}
    return {"status": "Unknown", "label": "Deadline not published in the source"}


def serialize_scholarship(db, s: CatalogScholarship, detail: bool = False) -> dict:
    doc = db.scalar(select(KbDocument).where(KbDocument.source_key == s.source_key))
    out = {
        "id": s.id,
        "slug": s.slug,
        "name": s.name,
        "provider": s.provider,
        "host_country": s.host_country,
        "degree_levels": s.degree_levels,
        "cycle": s.cycle,
        "application_opens": s.application_opens.isoformat() if s.application_opens else None,
        "application_deadline": s.application_deadline.isoformat()
        if s.application_deadline
        else None,
        "deadline_note": s.deadline_note,
        "official_url": s.official_url,
        "summary": s.summary,
        "verified": s.verified,
        "synthetic": s.synthetic,
        "last_verified_at": s.last_verified_at.isoformat(),
        "nationality_rule": s.nationality_rule,
        **cycle_status(s),
        "source": {
            "key": s.source_key,
            "title": doc.title if doc else None,
            "url": doc.source_url if doc else None,
            "version": doc.version_label if doc else None,
        },
    }
    if detail:
        out["requirements"] = [
            {
                "id": r.id,
                "kind": r.kind,
                "label": r.label,
                "degree_level": r.degree_level,
                "mandatory": r.mandatory,
                "page": r.source_page,
                "quote": r.source_quote,
            }
            for r in db.scalars(
                select(CatalogRequirement)
                .where(CatalogRequirement.scholarship_id == s.id)
                .order_by(CatalogRequirement.kind)
            )
        ]
        out["funding"] = [
            {
                "item": f.item,
                "amount": f.amount,
                "currency": f.currency,
                "period": f.period,
                "note": f.note,
                "degree_level": f.degree_level,
                "page": f.source_page,
                "quote": f.source_quote,
            }
            for f in db.scalars(select(CatalogFunding).where(CatalogFunding.scholarship_id == s.id))
        ]
    return out


def search_catalog(
    db, q=None, country=None, degree=None, status=None, nationality=None, funding=None
):
    query = select(CatalogScholarship).order_by(CatalogScholarship.name)
    if country:
        query = query.where(CatalogScholarship.host_country == country.upper())
    rows = list(db.scalars(query))
    if q:
        terms = q.lower().split()
        rows = [
            r for r in rows if all(t in f"{r.name} {r.provider} {r.summary}".lower() for t in terms)
        ]
    if degree:
        rows = [r for r in rows if degree in r.degree_levels]
    if funding:
        fund_rows = db.scalars(
            select(CatalogFunding).where(CatalogFunding.scholarship_id.in_([r.id for r in rows]))
        )
        terms = {
            "tuition": ("tuition",),
            "stipend": ("stipend", "allowance"),
            "housing": ("accommodation", "housing"),
        }[funding]
        matching = {
            row.scholarship_id
            for row in fund_rows
            if any(term in row.item.casefold() for term in terms)
            and (not degree or not row.degree_level or degree == row.degree_level)
        }
        rows = [r for r in rows if r.id in matching]
    out = [serialize_scholarship(db, r) for r in rows]
    if nationality:
        # Verified nationality lists are PARTIAL: absence means "check the official list", never
        # "ineligible", so we annotate rather than exclude.
        nat = nationality.upper()
        for r, item in zip(rows, out, strict=True):
            item["nationality_check"] = (
                "no_restriction_recorded"
                if not r.eligible_nationalities
                else "listed"
                if nat in r.eligible_nationalities
                else "check_official_list"
            )
    if status:
        out = [r for r in out if r["status"].lower() == status.lower()]
    return out


def catalog_stats(db) -> dict:
    """Aggregations used by the dashboard (relational GROUP BY queries)."""
    by_country = db.execute(
        select(CatalogScholarship.host_country, func.count()).group_by(
            CatalogScholarship.host_country
        )
    ).all()
    by_kind = db.execute(
        select(CatalogRequirement.kind, func.count()).group_by(CatalogRequirement.kind)
    ).all()
    return {
        "scholarships": db.scalar(select(func.count()).select_from(CatalogScholarship)),
        "requirements": db.scalar(select(func.count()).select_from(CatalogRequirement)),
        "funding_items": db.scalar(select(func.count()).select_from(CatalogFunding)),
        "universities": db.scalar(select(func.count()).select_from(University)),
        "by_country": {c: n for c, n in by_country},
        "requirements_by_kind": {k: n for k, n in by_kind},
    }


# ------------------------------------------------------------------ deterministic eligibility
DEGREE_ORDER = {"high-school": 0, "bachelor": 1, "master": 2, "doctoral": 3}


def check_eligibility(db, s: CatalogScholarship, profile: dict, level: str | None = None):
    """Return per-requirement verdicts: met / not_met / unknown, with source page + quote.

    ``profile`` keys (all optional): gpa, gpa_scale, birth_date (YYYY-MM-DD), nationality (ISO2),
    highest_degree, expected_graduation (YYYY-MM-DD), percentile, languages {toefl, ielts, topik}.
    Missing profile data always yields ``unknown`` — never an assumed pass or fail.
    """
    level = level or (s.degree_levels[0] if s.degree_levels else None)
    results, missing = [], []
    reqs = list(
        db.scalars(select(CatalogRequirement).where(CatalogRequirement.scholarship_id == s.id))
    )
    gpa_rules = [r for r in reqs if r.kind == "gpa"]
    for r in reqs:
        if r.degree_level and level and r.degree_level != level:
            continue
        if r.kind == "gpa":
            continue  # handled jointly below (any accepted scale satisfies the rule)
        verdict, reason = "unknown", ""
        if r.kind == "age" and r.value_text:
            birth = profile.get("birth_date")
            if not birth:
                missing.append("date of birth")
                reason = "Date of birth not provided."
            else:
                limit = date.fromisoformat(r.value_text)
                born = date.fromisoformat(str(birth))
                ok = born > limit if r.operator == ">" else born <= limit
                verdict = "met" if ok else "not_met"
                reason = f"Born {born.isoformat()}; rule: born {'after' if r.operator == '>' else 'on or before'} {limit.isoformat()}."
        elif r.kind == "degree" and r.value_text:
            have = profile.get("highest_degree")
            if not have:
                missing.append("highest completed or expected degree")
                reason = "Degree not provided."
            else:
                ok = DEGREE_ORDER.get(have, -1) >= DEGREE_ORDER.get(r.value_text, 99)
                verdict = "met" if ok else "not_met"
                reason = f"Holds/expects {have}; {level} requires {r.value_text}."
        elif r.kind == "graduation" and r.value_text:
            grad = profile.get("expected_graduation")
            if not grad:
                reason = "Graduation date not provided (only needed if not yet graduated)."
                missing.append("graduation date")
            else:
                ok = date.fromisoformat(str(grad)) <= date.fromisoformat(r.value_text)
                verdict = "met" if ok else "not_met"
                reason = f"Graduation {grad}; must be on or before {r.value_text}."
        elif r.kind == "nationality" and s.eligible_nationalities:
            nat = (profile.get("nationality") or "").upper()
            if not nat:
                missing.append("nationality")
                reason = "Nationality not provided."
            elif nat in s.eligible_nationalities:
                verdict, reason = "met", f"{nat} is listed as an eligible Sending Partner."
            else:
                reason = f"{nat} not in the verified partial list — check the official list."
        else:
            reason = "Requires manual confirmation against the cited source."
            if not r.mandatory:
                verdict = "informational"
        results.append(_row(r, verdict, reason))
    if gpa_rules:
        results.append(_gpa_verdict(gpa_rules, profile, missing))
    summary = {
        "met": sum(x["status"] == "met" for x in results),
        "not_met": sum(x["status"] == "not_met" for x in results),
        "unknown": sum(x["status"] == "unknown" for x in results),
    }
    overall = (
        "not_eligible"
        if summary["not_met"]
        else "needs_information"
        if summary["unknown"]
        else "meets_checked_requirements"
    )
    return {
        "scholarship": s.slug,
        "level": level,
        "results": results,
        "missing_information": sorted(set(missing)),
        "summary": summary,
        "overall": overall,
        "disclaimer": "Checks cover only the structured rules listed. Meeting them does not "
        "predict or guarantee selection.",
    }


def _row(r, verdict, reason):
    return {
        "requirement": r.label,
        "kind": r.kind,
        "status": verdict,
        "reason": reason,
        "page": r.source_page,
        "quote": r.source_quote,
        "mandatory": r.mandatory,
    }


def _gpa_verdict(rules, profile, missing):
    gpa, scale = profile.get("gpa"), profile.get("gpa_scale")
    percentile = profile.get("percentile")
    label = "Minimum CGPA / percentile"
    first = rules[0]
    if gpa is None and percentile is None:
        missing.append("cumulative GPA and its scale")
        return {
            "requirement": label,
            "kind": "gpa",
            "status": "unknown",
            "reason": "GPA not provided.",
            "page": first.source_page,
            "quote": first.source_quote,
            "mandatory": True,
        }
    for r in rules:
        if gpa is not None and scale and r.scale and abs(r.scale - float(scale)) < 1e-6:
            ok = float(gpa) >= r.value_num
            return {
                "requirement": r.label,
                "kind": "gpa",
                "status": "met" if ok else "not_met",
                "reason": f"GPA {gpa}/{scale} vs minimum {r.value_num}/{r.scale}.",
                "page": r.source_page,
                "quote": r.source_quote,
                "mandatory": True,
            }
        if percentile is not None and r.scale == 100:
            ok = float(percentile) >= r.value_num
            return {
                "requirement": r.label,
                "kind": "gpa",
                "status": "met" if ok else "not_met",
                "reason": f"Percentile {percentile} vs minimum {r.value_num}.",
                "page": r.source_page,
                "quote": r.source_quote,
                "mandatory": True,
            }
    return {
        "requirement": label,
        "kind": "gpa",
        "status": "unknown",
        "reason": f"GPA scale {scale} is not one of the accepted scales; a converted transcript is required.",
        "page": first.source_page,
        "quote": first.source_quote,
        "mandatory": True,
    }
