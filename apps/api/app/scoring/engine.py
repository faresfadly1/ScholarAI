"""Deterministic requirement evaluation and a transparent, evidence-aware Fit Score.

Every requirement gets one status:

* SATISFIED (Met) and NOT_SATISFIED (Not met) are decisions backed by evidence.
* MISSING_EVIDENCE: nothing in the applicant's documents or profile shows it yet.
* UNCERTAIN (Unknown): evidence exists but cannot be compared safely (conflicting values,
  different GPA scales, low-confidence extraction).
* MANUAL_REVIEW: the rule itself needs a human judgement or the applicant's own confirmation
  (a "related field", an external country list, an exclusion such as refugee status).
* NOT_APPLICABLE.

Only Met / Not met decisions and document readiness count toward the Fit Score. Missing, unknown
and manual-review requirements are never scored as failures; they lower Evidence Coverage
instead, and the score is shown as provisional together with the range it could still move in.
Eligibility gates (citizenship, age, residence, exclusions) decide eligibility, not fit.
A language model never changes any of these statuses.
"""

import math
import re
from datetime import date

from app.schemas.contracts import Criterion

SAT = "SATISFIED"
FAIL = "NOT_SATISFIED"
MISSING = "MISSING_EVIDENCE"
UNCERTAIN = "UNCERTAIN"
MANUAL = "MANUAL_REVIEW"
NA = "NOT_APPLICABLE"
STATUS_LABELS = {
    SAT: "Met",
    FAIL: "Not met",
    MISSING: "Missing evidence",
    UNCERTAIN: "Unknown",
    MANUAL: "Manual review required",
    NA: "Not applicable",
}
CATEGORY_MAP = {
    "degree": "academic",
    "field_of_study": "academic",
    "graduation": "academic",
    "academic": "academic",
}
GATE_CATEGORIES = {"age", "nationality", "other"}
DEGREE_RANK = {"bachelor": 1, "master": 2, "doctor": 3, "phd": 3}
CEFR_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "NATIVE": 7}
# Lowest score of each CEFR level as published by the test owners (IELTS; ETS, 0-120 scale).
CEFR_SCORES = {
    "ielts": [(8.5, "C2"), (7, "C1"), (5.5, "B2"), (4, "B1")],
    "toefl": [(114, "C2"), (95, "C1"), (72, "B2"), (42, "B1")],
}
# Broad subject areas named by some calls. A subject that is clearly inside the area counts; any
# other subject is left to the programme and is never an automatic "not met".
SUBJECT_AREAS = {
    r"life scien|biological scien|bioscien": r"biolog|biochem|biotech|genetic|microbio|zoolog|botan|"
    r"physiolog|neuroscien|biomedic|life scien",
    r"natural scien": r"physics|chemistry|biolog|geolog|biochem|astronom|natural scien",
    r"social scien": r"sociolog|economic|politic|anthropolog|psycholog|social scien|"
    r"international relations",
    r"^engineering$|engineering disciplin|^stem$": r"engineering",
    r"humanities": r"history|philosoph|literature|linguistic|humanities",
    r"materials? scien": r"materials? (?:scien|engineering)",
    r"computer scien|computing|informatics": r"computer scien|informatics|computing",
}
GENERIC_SUBJECT_WORDS = {
    "engineering", "science", "sciences", "studies", "management", "applied", "general", "and",
    "technology", "systems", "computer",
}  # fmt: skip
LANGUAGE_DOCUMENTS = ["TOEFL certificate", "IELTS certificate", "Language certificate"]
DOCUMENT_ALIASES = {
    "Language certificate": LANGUAGE_DOCUMENTS,
    "Diploma": ["Diploma", "Graduation certificate"],
    "Graduation certificate": ["Graduation certificate", "Diploma"],
}
OTHER_TESTS_REASON = (
    "{} The source also accepts other English tests; upload one of those results if you have it."
)
DISCLAIMER = (
    "Fit Score measures alignment with published requirements. It is not an admission probability."
)
SCORE_METHOD = (
    "Each requirement is Met, Not met, Missing evidence, Unknown, Manual review or Not applicable. "
    "A category score is the weighted share of its Met requirements among requirements that could "
    "be decided (Met or Not met); documents count by readiness (uploaded ÷ required). Missing, "
    "unknown and manual-review requirements are not counted as failures: they reduce Evidence "
    "Coverage. The overall score is the weighted mean of categories with at least one decided "
    "requirement, re-normalised over their weights. Below 100% coverage the score is provisional "
    "and the range shows the result if every open requirement were later Not met (minimum) or Met "
    "(maximum). No score is given only when no qualification requirement can be decided. "
    "Citizenship, age, residence and exclusion "
    "rules decide eligibility and are not part of the score."
)


def degree_rank(value):
    low = str(value).lower()
    for name, rank in sorted(DEGREE_RANK.items(), key=lambda kv: -kv[1]):
        if name in low:
            return rank
    if re.search(r"\bm\.?\s?sc|\bmsc\b|\bma\b|\bmeng\b", low):
        return 2
    if re.search(r"\bb\.?\s?sc|\bbsc\b|\bba\b|\bbeng\b|undergraduate", low):
        return 1
    return None


def first_value(facts, key):
    entries = facts.get(key) or []
    return entries[0]["value"] if entries else None


def evaluate(
    criterion: Criterion,
    facts: dict,
    as_of: str | None = None,
    semantic: dict | None = None,
    scholarship: dict | None = None,
):
    result = {
        "criterion": criterion.model_dump(mode="json"),
        "status": MISSING,
        "reason": "No supporting evidence found.",
        "evidence": [],
        "confidence": 0.0,
        "score": 0.0,
    }
    today = date.fromisoformat(as_of) if as_of else date.today()
    conditions = criterion.conditions or {}

    def finish(status, reason, score=None, confidence=1, scored=None):
        if score is None:
            score = 100 if status == SAT else 0
        counted = status in {SAT, FAIL} if scored is None else scored
        return {
            **result,
            "status": status,
            "status_label": STATUS_LABELS[status],
            "reason": reason,
            "score": round(score, 2),
            "confidence": confidence,
            "scored": counted,
        }

    if not criterion.source_text.strip():
        return finish(UNCERTAIN, "Not found in supplied scholarship source.")
    if criterion.criterion_type in {"any_of", "all_of"}:
        children = [
            evaluate(child, facts, as_of, semantic, scholarship) for child in criterion.children
        ]
        if not children:
            return finish(MANUAL, "No alternatives supplied.")
        result["children"] = children
        result["evidence"] = [item for c in children for item in c["evidence"]]
        statuses = [c["status"] for c in children]
        order = (
            [SAT, UNCERTAIN, MANUAL, MISSING, FAIL]
            if criterion.criterion_type == "any_of"
            else [FAIL, UNCERTAIN, MANUAL, MISSING, SAT]
        )
        status = next(s for s in order if s in statuses)
        if status == FAIL and conditions.get("other_tests"):
            return finish(MISSING, OTHER_TESTS_REASON.format(children[0]["reason"]), confidence=0.5)
        joiner = " OR " if criterion.criterion_type == "any_of" else " AND "
        # Identical reasons (e.g. both alternatives lack evidence) are stated once.
        return finish(status, joiner.join(dict.fromkeys(c["reason"] for c in children)))
    if criterion.criterion_type == "manual_review":
        return manual_review(criterion, facts, finish, result)
    if criterion.confidence < 0.8 and not criterion.admin_verified:
        return finish(
            MANUAL,
            "The requirement was read with low confidence and needs human verification.",
            confidence=criterion.confidence,
        )
    key = criterion.key
    if criterion.criterion_type == "document_required":
        return document_readiness(criterion, facts, finish, result)
    if criterion.criterion_type == "degree_level":
        return degree_requirement(criterion, facts, finish, result, today, scholarship or {})
    if criterion.criterion_type == "language_level":
        return language_level(criterion, facts, finish, result)
    if criterion.criterion_type == "evidence_review":
        return evidence_review(criterion, facts, finish, result)
    if key == "work_experience_months":
        return work_experience(criterion, facts, finish, result)
    if key == "gpa" and criterion.unit == "%":
        return gpa_share(criterion, facts, finish, result)
    if key == "years_since_degree":
        return degree_age(criterion, facts, finish, result, today)
    if key == "nationality" and criterion.criterion_type == "one_of":
        return nationality_list(criterion, facts, finish, result)
    entries = facts.get(key, [])
    if key in {"age", "age_max"}:
        entries = facts.get("date_of_birth", [])
        if entries:
            try:
                born = date.fromisoformat(str(entries[0]["value"]))
                # "not older than 35 on 1 September 2027": the source names the day that counts.
                day = (
                    date.fromisoformat(conditions["on_date"]) if "on_date" in conditions else today
                )
                entries = [
                    {
                        **entries[0],
                        "value": day.year
                        - born.year
                        - ((day.month, day.day) < (born.month, born.day)),
                    }
                ]
            except ValueError:
                return finish(UNCERTAIN, "Invalid birth date.")
        else:
            entries = facts.get("age", [])
    result["evidence"] = entries
    if not entries:
        return finish(MISSING, "No supporting evidence found.", confidence=0)
    if any(e.get("confidence", 1) < 0.8 and not e.get("verified", False) for e in entries):
        return finish(
            UNCERTAIN,
            "Low-confidence extraction needs your verification.",
            confidence=min(e.get("confidence", 1) for e in entries),
        )
    if criterion.criterion_type == "semantic_match":
        required = (
            criterion.required_value
            if isinstance(criterion.required_value, list)
            else re.findall(r"\w{4,}", str(criterion.required_value).lower())
        )
        evidence_text = " ".join(str(e["value"]).lower() for e in entries)
        stop = {"preferred", "experience", "required", "recommended", "research"}
        terms = [str(v).lower() for v in required if str(v).lower() not in stop]
        matched = [term for term in terms if term in evidence_text]
        score = len(matched) / max(len(terms), 1) * 100 if terms else 100
        if semantic and criterion.id in semantic:
            # Advisory only: a semantic assessment may refine the overlap, never a decision.
            score = semantic[criterion.id]["score"]
            result["semantic_assessment"] = semantic[criterion.id]
        result["matched_terms"] = matched
        overlap = f"Evidence overlap: {', '.join(matched) or 'no specific themes'}."
        if criterion.mandatory:
            return finish(
                MANUAL,
                f"{overlap} A qualitative mandatory requirement needs human review; similarity "
                "alone cannot establish eligibility.",
                score,
                0.5,
                scored=True,
            )
        return finish(
            UNCERTAIN, f"{overlap} Qualitative alignment requires review.", score, 0.7, scored=True
        )
    values = {str(e["value"]).lower() for e in entries}
    if len(values) > 1 and key != "field_of_study":
        return finish(
            UNCERTAIN,
            "Conflicting evidence values. Verify or remove outdated documents before rerunning.",
            confidence=0.5,
        )
    value = entries[0]["value"]
    try:
        if key == "gpa":
            scales = facts.get("gpa_scale", [])
            if (
                not criterion.unit
                or not scales
                or any(float(s["value"]) != float(criterion.unit) for s in scales)
            ):
                return finish(
                    UNCERTAIN,
                    "GPA scales differ or are unspecified. No automatic GPA conversion is applied.",
                )
            if not 0 <= float(value) <= float(criterion.unit):
                return finish(UNCERTAIN, "GPA evidence is outside its stated scale.")
        kind = criterion.criterion_type
        if kind in {"numeric_min", "numeric_max"}:
            actual, needed = float(value), float(criterion.required_value)
            if not math.isfinite(actual) or not math.isfinite(needed):
                return finish(UNCERTAIN, "Invalid numeric evidence")
            operator = criterion.operator or (">=" if kind == "numeric_min" else "<=")
            passed = {
                ">": actual > needed,
                ">=": actual >= needed,
                "<": actual < needed,
                "<=": actual <= needed,
            }.get(operator, actual >= needed if kind == "numeric_min" else actual <= needed)
            reason = f"{actual:g} {operator} {needed:g} is {'true' if passed else 'false'}."
            if passed and conditions.get("section_minimum"):
                return finish(
                    MANUAL,
                    f"Your overall score ({actual:g}) meets {needed:g}, but the source also sets a "
                    "minimum for each section. Check your section scores.",
                    confidence=0.5,
                )
        elif kind in {"date_before", "date_after"}:
            actual = date.fromisoformat(str(value))
            needed = date.fromisoformat(str(criterion.required_value))
            passed = (
                (actual <= needed if criterion.operator == "<=" else actual < needed)
                if kind == "date_before"
                else (actual >= needed if criterion.operator == ">=" else actual > needed)
            )
            reason = (
                f"{actual} {'before' if kind == 'date_before' else 'after'} {needed}: "
                f"{'yes' if passed else 'no'}."
            )
        elif kind == "boolean":
            if not isinstance(value, bool):
                return finish(UNCERTAIN, "Evidence is not an explicit true/false fact.")
            passed = value == criterion.required_value
            reason = f"Evidence value: {value}; required: {criterion.required_value}."
        else:
            options = criterion.required_value if kind == "one_of" else [criterion.required_value]
            candidates = [str(e["value"]).lower().strip() for e in entries]
            passed = any(c == str(o).lower().strip() for c in candidates for o in options)
            if key == "degree":
                passed = any(c.startswith(str(o).lower()) for c in candidates for o in options)
            if key == "field_of_study" and not passed:
                # "Computer Science and AI" names the accepted "Computer Science" field.
                passed = any(
                    re.search(r"(?<!\w)" + re.escape(str(o).lower().strip()) + r"(?!\w)", c)
                    for c in candidates
                    for o in options
                )
            if key == "field_of_study" and not passed:
                verdict = subject_match(candidates, [str(o).lower().strip() for o in options])
                if verdict is None:
                    return finish(
                        MANUAL,
                        f"Your field ({entries[0]['value']}) may belong to an accepted subject area "
                        f"({', '.join(map(str, options))}); the programme decides.",
                        confidence=0.5,
                    )
                passed = verdict
            shown = ", ".join(dict.fromkeys(str(e["value"]) for e in entries))
            reason = f"Evidence: {shown}. Accepted: {', '.join(map(str, options))}."
            related = (
                conditions["related_accepted"]  # the extractor read the sentence
                if "related_accepted" in conditions
                else re.search(
                    r"\brelated\b|\bequivalent\b|\bsimilar\b", criterion.source_text, re.I
                )
            )
            if not passed and key == "field_of_study" and related:
                return finish(
                    MANUAL,
                    f"{reason} The source also accepts related fields; whether yours counts is "
                    "a decision for the programme, not an automatic match.",
                    confidence=0.5,
                )
        if not passed and conditions.get("other_tests"):
            return finish(MISSING, OTHER_TESTS_REASON.format(reason), confidence=0.5)
        return finish(
            SAT if passed else FAIL, reason, confidence=min(e.get("confidence", 1) for e in entries)
        )
    except (ValueError, TypeError):
        return finish(UNCERTAIN, "Evidence format cannot be compared safely.")


# ---------------------------------------------------------------------------- rule helpers
def subject_match(candidates, options):
    """True: the subject is inside an accepted broad area. None: it could be, so a person decides.
    False: the accepted subjects are specific and none is close to the applicant's."""
    unclear = False
    for option in options:
        for area, members in SUBJECT_AREAS.items():
            if re.search(area, option):
                if any(re.search(members, c) for c in candidates):
                    return True
                unclear = unclear or area not in {r"computer scien|computing|informatics",
                                                  r"materials? scien"}  # fmt: skip
        words = set(re.findall(r"[a-z]{4,}", option)) - GENERIC_SUBJECT_WORDS
        unclear = unclear or any(words & set(re.findall(r"[a-z]{4,}", c)) for c in candidates)
    return None if unclear else False


def _same_country(value, country):
    value, country = value.lower(), country.lower()
    aliases = {"uk": ["united kingdom", "uk", "great britain", "england"], "türkiye": ["turkey"]}
    names = aliases.get(country, [country])
    return any(n in value or value in n for n in names)


def manual_review(criterion, facts, finish, result):
    conditions = criterion.conditions or {}
    if conditions.get("unread"):
        return finish(
            MANUAL,
            "ScholarAI could not turn this sentence into a rule, so it is not part of the score. "
            "Read it and check it yourself.",
            confidence=0.5,
        )
    if criterion.key == "residence":
        country = str(conditions.get("country") or "").lower()
        location = facts.get("location_country", [])
        result["evidence"] = location
        if (
            conditions.get("at_application")
            and conditions.get("exclusion")
            and location
            and country
            and all(not _same_country(str(e["value"]), country) for e in location)
        ):
            shown = country.upper() if len(country) <= 3 else country.title()
            return finish(
                SAT, f"Your documents place you in {location[0]['value']}, not in {shown}."
            )
        return finish(
            MANUAL,
            "Residence history cannot be verified from your documents. Confirm this rule yourself.",
            confidence=0.5,
        )
    if criterion.key == "nationality":
        result["evidence"] = facts.get("nationality", [])
        known = ", ".join(str(e["value"]) for e in result["evidence"])
        hint = f" Your stated nationality: {known}." if known else ""
        return finish(
            MANUAL,
            (
                "This exclusion depends on your citizenship and status; confirm it yourself."
                if conditions.get("exclusion")
                else "The list of eligible countries is published separately; check it."
            )
            + hint,
            confidence=0.5,
        )
    if conditions.get("exclusion") or conditions.get("declaration"):
        return finish(
            MANUAL, "Confirm this yourself; it cannot be verified from your documents.", 0, 0.5
        )
    if conditions.get("conditional"):
        return finish(
            MANUAL,
            "This rule applies only to some programmes or applicants; check whether it applies "
            "to you.",
            confidence=0.5,
        )
    if conditions.get("exemption"):
        return finish(
            MANUAL,
            "An exemption may apply to some applicants; check whether it covers you.",
            0,
            0.5,
        )
    return finish(
        MANUAL,
        "The requirement is ambiguous or conditional and needs human verification before an "
        "eligibility decision.",
        confidence=criterion.confidence,
    )


def document_readiness(criterion, facts, finish, result):
    names = DOCUMENT_ALIASES.get(criterion.key, [criterion.key])
    entries = [e for name in names for e in facts.get(name, [])]
    result["evidence"] = entries
    if any(e.get("warnings") for e in entries):
        return finish(
            UNCERTAIN,
            "A supporting document has quality or validity warnings. Review the original file.",
            0,
            0.5,
            scored=True,
        )
    count = len(entries)
    needed = max(int(criterion.required_value or 1), 1)
    later = (criterion.conditions or {}).get("later")
    return finish(
        SAT if count >= needed else MISSING,
        f"{min(count, needed)} of {needed} required {criterion.key} document(s) available."
        + (" The source allows submitting it later." if later and count < needed else ""),
        min(100, count / needed * 100),
        1,
        scored=True,
    )


def degree_status(facts, today):
    status = str(first_value(facts, "degree_status") or "").lower()
    graduation = first_value(facts, "graduation_date")
    if graduation:
        try:
            return (
                "in_progress" if date.fromisoformat(str(graduation)) > today else "completed"
            ), graduation
        except ValueError:
            pass
    return status or None, graduation


def degree_requirement(criterion, facts, finish, result, today, scholarship):
    entries = facts.get("degree", [])
    result["evidence"] = entries + facts.get("degree_status", [])
    if not entries:
        return finish(MISSING, "No degree is stated in your documents or profile.", confidence=0)
    required = degree_rank(criterion.required_value) or 1
    ranks = [r for r in (degree_rank(e["value"]) for e in entries) if r]
    if not ranks:
        return finish(UNCERTAIN, "The degree level in your documents could not be read safely.")
    held = max(ranks)
    conditions = criterion.conditions or {}
    status, graduation = degree_status(facts, today)
    name = f"{criterion.required_value}'s degree"
    if held < required:
        return finish(FAIL, f"Your highest stated degree is below the required {name}.")
    if held > required:
        status = "completed"  # a higher degree implies the required one was completed
    deadline = scholarship.get("deadline")
    if status == "in_progress":
        before = conditions.get("completed_before")
        if before and date.fromisoformat(before) < today:
            return finish(
                FAIL,
                f"The degree had to be completed by {before}; your documents show it is still in "
                "progress.",
            )
        years = conditions.get("completed_years_before_deadline")
        if years:
            if deadline:
                limit = date.fromisoformat(deadline)
                if limit.replace(year=limit.year - int(years)) < today:
                    return finish(
                        FAIL,
                        f"The degree must be finished {years:g} years before the deadline "
                        f"({deadline}); yours is still in progress.",
                    )
            return finish(
                MANUAL,
                f"The degree must be finished {years:g} years before the application deadline. "
                "Yours is in progress and the deadline is not stated, so check the dates.",
                confidence=0.5,
            )
        if conditions.get("in_progress_allowed") and not conditions.get("completed_by"):
            return finish(
                SAT,
                f"Your {name} is in progress, and the source accepts applicants who have not yet "
                "graduated (the final certificate is needed later).",
                confidence=0.8,
            )
        allowed = conditions.get("completed_by") or conditions.get("in_progress_allowed")
        when = f" (expected {graduation})" if graduation else ""
        return finish(
            MISSING,
            f"Your {name} is in progress{when}. "
            + (
                "The source accepts a degree completed by the start of the programme; provide "
                "your expected graduation date or certificate."
                if allowed
                else "Provide the degree certificate once it is awarded."
            ),
        )
    years = conditions.get("completed_years_before_deadline")
    if years:
        # The date of the required degree: for a bachelor's degree the earliest one stated.
        ends = [int(e["value"]) for e in facts.get("graduation_year", [])
                if str(e["value"]).isdigit()]  # fmt: skip
        result["evidence"] = entries + facts.get("graduation_year", [])
        if not ends:
            return finish(MISSING, f"The year of your {name} is not stated.", confidence=0)
        end = min(ends) if required == 1 else max(ends)
        until = date.fromisoformat(deadline) if deadline else today
        limit = date(until.year - int(years), until.month, min(until.day, 28))
        if date(end, 12, 31) <= limit:
            return finish(SAT, f"Your {name} ({end}) is at least {years:g} years old.")
        if date(end, 1, 1) > limit and deadline:
            return finish(
                FAIL,
                f"The degree must be at least {years:g} years old at the deadline ({deadline}); "
                f"yours is from {end}.",
            )
        return finish(
            MANUAL,
            f"Whether your {name} ({end}) is {years:g} years old at the deadline depends on the "
            "exact dates.",
            confidence=0.5,
        )
    return finish(
        SAT,
        f"Your documents state a {name}"
        + (f" completed on {graduation}." if graduation else ".")
        + ("" if status == "completed" else " Completion status was not stated."),
        confidence=min(e.get("confidence", 1) for e in entries),
    )


def gpa_share(criterion, facts, finish, result):
    """'At least 75% of the scale maximum' compares the grade with its own stated scale."""
    grades, scales = facts.get("gpa", []), facts.get("gpa_scale", [])
    result["evidence"] = grades + scales
    if not grades:
        return finish(MISSING, "No GPA is stated.", confidence=0)
    if (
        len({float(e["value"]) for e in grades}) > 1
        or len({float(e["value"]) for e in scales}) != 1
    ):
        return finish(UNCERTAIN, "Your GPA and its scale are not stated clearly.", confidence=0.5)
    value, scale = float(grades[0]["value"]), float(scales[0]["value"])
    if not 0 < value <= scale:
        return finish(UNCERTAIN, "GPA evidence is outside its stated scale.")
    share, needed = value / scale * 100, float(criterion.required_value)
    return finish(
        SAT if share >= needed else FAIL,
        f"{value:g} of {scale:g} is {share:.1f}% of the scale; {needed:g}% is required.",
    )


def degree_age(criterion, facts, finish, result, today):
    status, graduation = degree_status(facts, today)
    result["evidence"] = facts.get("degree_status", []) + facts.get("graduation_date", [])
    limit = float(criterion.required_value)
    if status == "in_progress":
        return finish(SAT, f"Your degree is in progress, so it is within {limit:g} years.")
    if graduation:
        try:
            years = (today - date.fromisoformat(str(graduation))).days / 365.25
        except ValueError:
            return finish(UNCERTAIN, "Graduation date cannot be read safely.")
        return finish(
            SAT if years <= limit else FAIL,
            f"Your degree is {years:.1f} years old (limit {limit:g}).",
        )
    years_known = [int(v) for v in (e.get("value") for e in facts.get("graduation_year", []))
                   if str(v).isdigit()]  # fmt: skip
    if years_known:
        # Only the year is known: the degree is at least (today - 31 Dec) and at most
        # (today - 1 Jan) of that year old. Decide only when both bounds agree.
        year = max(years_known)  # the most recent degree
        result["evidence"] = facts.get("graduation_year", [])
        oldest = (today - date(year, 1, 1)).days / 365.25
        newest = (today - date(year, 12, 31)).days / 365.25
        if oldest <= limit:
            return finish(SAT, f"Your most recent degree ({year}) is within {limit:g} years.")
        if newest > limit:
            return finish(
                FAIL, f"Your most recent degree ({year}) is more than {limit:g} years old."
            )
        return finish(
            MANUAL,
            f"Your most recent degree was completed in {year}; whether that is within {limit:g} "
            "years depends on the exact graduation date.",
            confidence=0.5,
        )
    return finish(MISSING, "Your graduation date is not stated.", confidence=0)


def work_experience(criterion, facts, finish, result):
    needed = float(criterion.required_value)
    conditions = criterion.conditions or {}
    total = facts.get("work_experience_months", [])
    result["evidence"] = total
    if conditions.get("after_degree"):
        status = str(first_value(facts, "degree_status") or "").lower()
        after = facts.get("work_experience_months_after_degree", [])
        if status == "in_progress" and not after:
            return finish(
                FAIL,
                "Experience must be gained after the first degree; your degree is still in "
                f"progress, so none counts yet ({needed:g} months required).",
            )
        if after:
            # The CV gives a lower bound (counting from the end of the graduation year) and, when
            # only the year is known, an upper bound (counting from its start).
            months = float(after[0]["value"])
            most = facts.get("work_experience_months_after_degree_max", [])
            upper = float(most[0]["value"]) if most else months
            result["evidence"] = after
            if months >= needed and conditions.get("kind"):
                return finish(
                    MANUAL,
                    f"At least {months:g} months after the degree ({needed:g} required). Whether "
                    f"the work counts as {conditions['kind']} is for the programme to decide.",
                    confidence=0.5,
                )
            if months >= needed:
                return finish(
                    SAT, f"At least {months:g} months after the degree; {needed:g} required."
                )
            if upper < needed:
                return finish(
                    FAIL, f"At most {upper:g} months after the degree; {needed:g} required."
                )
            return finish(
                MANUAL,
                f"Between {months:g} and {upper:g} months after the degree ({needed:g} required); "
                "it depends on your exact graduation date.",
                confidence=0.5,
            )
        if total and float(total[0]["value"]) < needed:
            return finish(
                FAIL,
                f"Your documents show {float(total[0]['value']):g} months of experience in total; "
                f"{needed:g} months after the degree are required.",
            )
        if total:
            return finish(
                MANUAL,
                "Experience after the degree cannot be separated from your total experience; "
                "check the dates.",
                confidence=0.5,
            )
        return finish(MISSING, "No work experience is stated.", confidence=0)
    if not total:
        return finish(MISSING, "No work experience is stated.", confidence=0)
    months = float(total[0]["value"])
    if months >= needed and conditions.get("kind"):
        return finish(
            MANUAL,
            f"{months:g} months of experience stated ({needed:g} required). Whether the work counts "
            f"as {conditions['kind']} is for the programme to decide.",
            confidence=0.5,
        )
    return finish(
        SAT if months >= needed else FAIL,
        f"{months:g} months of experience stated (internships included); {needed:g} required.",
    )


def nationality_list(criterion, facts, finish, result):
    entries = facts.get("nationality", [])
    result["evidence"] = entries
    if not entries:
        return finish(MISSING, "Your nationality is not stated.", confidence=0)
    listed = [str(v).lower() for v in criterion.required_value or []]
    if (criterion.conditions or {}).get("outside"):
        # The list names the countries whose citizens cannot apply.
        inside = [e for e in entries if str(e["value"]).lower() in listed]
        if inside and len(inside) < len(entries):
            return finish(
                MANUAL, "You state several nationalities; ask the programme which counts.", 0, 0.5
            )
        return finish(
            FAIL if inside else SAT,
            f"{entries[0]['value']} is {'inside' if inside else 'outside'} the excluded area.",
        )
    if any(str(e["value"]).lower() in listed for e in entries):
        return finish(SAT, f"{entries[0]['value']} is on the published list.")
    if (criterion.conditions or {}).get("list_complete"):
        return finish(FAIL, f"{entries[0]['value']} is not on the published list.")
    return finish(
        MANUAL,
        f"{entries[0]['value']} was not recognised in the list; check the official list.",
        confidence=0.5,
    )


def language_level(criterion, facts, finish, result):
    entries = facts.get(criterion.key, [])
    result["evidence"] = entries
    required = str(criterion.required_value).upper()
    language = criterion.key.split(":", 1)[-1].title()
    if language == "English":
        for test, levels in CEFR_SCORES.items():
            scores = facts.get(test, [])
            reached = next(
                (c for low, c in levels if scores and float(scores[0]["value"]) >= low), None
            )
            if reached and CEFR_RANK[reached] >= CEFR_RANK.get(required, 9):
                result["evidence"] = scores
                return finish(
                    MISSING,
                    f"{test.upper()} {float(scores[0]['value']):g} corresponds to CEFR {reached} in "
                    f"the test owner's table, and {required} is required. The source does not say "
                    "that it accepts this test, so check before you apply.",
                    confidence=0.5,
                )
    if not entries:
        return finish(MISSING, f"No {language} level is stated.", confidence=0)
    level = str(entries[0]["value"]).upper()
    if CEFR_RANK.get(level, 0) < CEFR_RANK.get(required, 0):
        return finish(FAIL, f"Your stated {language} level is {level}; {required} is required.")
    return finish(
        MISSING,
        f"Your stated {language} level ({level}) meets {required}, but it is self-reported. "
        "Provide an official certificate.",
    )


def evidence_review(criterion, facts, finish, result):
    key = criterion.key
    if key == "language_proof":
        documents = [e for name in LANGUAGE_DOCUMENTS for e in facts.get(name, [])]
        if documents:
            result["evidence"] = documents
            return finish(SAT, "An official language certificate is uploaded.")
        stated = facts.get("toefl", []) + facts.get("ielts", [])
        levels = [e for k, v in facts.items() if k.startswith("language_level:") for e in v]
        result["evidence"] = stated + levels
        if stated:
            return finish(
                MISSING,
                "A test score is mentioned in your CV, but the certificate itself is not uploaded.",
            )
        if levels:
            return finish(
                MISSING,
                "Only self-reported language levels are stated; a self-reported level is not an "
                "official certificate.",
            )
        return finish(MISSING, "No language certificate is uploaded.", confidence=0)
    if key.startswith("language_ability:"):
        language = key.split(":", 1)[1]
        stated = facts.get(f"language_level:{language}", [])
        if language == "english":
            stated = facts.get("ielts", []) + facts.get("toefl", []) + stated
        result["evidence"] = stated
        if not stated:
            return finish(MISSING, f"No {language.title()} level is stated.", confidence=0)
        return finish(
            MANUAL,
            "The source asks for good language skills without a minimum score; the programme "
            "judges them.",
            confidence=0.5,
        )
    if key == "academic_standing":
        grades = facts.get("gpa", []) + facts.get("Transcript", [])
        result["evidence"] = grades
        if not grades:
            return finish(MISSING, "No grades or transcript are available.", confidence=0)
        return finish(
            MANUAL,
            "Whether your grades meet this standard (for example 'upper third' or an ECTS grade) "
            "needs the programme's own conversion; ScholarAI does not convert grades.",
            confidence=0.5,
        )
    if key == "field_of_study":
        fields = facts.get("field_of_study", [])
        result["evidence"] = fields
        if not fields:
            return finish(MISSING, "Your field of study is not stated.", confidence=0)
        return finish(
            MANUAL,
            f"Your field ({fields[0]['value']}) must be judged by the programme as related or "
            "appropriate.",
            confidence=0.5,
        )
    if key == "selection":
        return finish(
            MANUAL, "Selection criterion: assessed by the selection committee, not scored.", 0, 0.5
        )
    entries = facts.get(key, [])
    result["evidence"] = entries
    if not entries:
        return finish(MISSING, "No supporting evidence found.", confidence=0)
    return finish(
        MANUAL,
        "Related evidence exists, but this qualitative requirement needs human review.",
        confidence=0.5,
    )


# ---------------------------------------------------------------------------- aggregation
def fit_category(criterion):
    category = criterion["category"]
    if category in GATE_CATEGORIES:
        return None
    return CATEGORY_MAP.get(category, category)


def is_confirmation(evaluation):
    criterion = evaluation["criterion"]
    conditions = criterion.get("conditions") or {}
    return evaluation["status"] == MANUAL and bool(
        conditions.get("exclusion")
        or conditions.get("declaration")
        or criterion["key"] in {"residence", "nationality"}
    )


def is_preference_only(evaluation):
    conditions = evaluation["criterion"].get("conditions") or {}
    return bool(
        conditions.get("selection") or conditions.get("conditional") or conditions.get("exemption")
    )


def category_scores(evaluations, weights, fill=None):
    """Weighted share of Met requirements per category. ``fill`` scores open (unresolved)
    requirements as 0 or 100 to obtain the lower and upper bound of the range."""
    categories = {}
    for category, weight in weights.items():
        rows, counts = [], {"met": 0, "not_met": 0, "open": 0}
        for e in evaluations:
            if fit_category(e["criterion"]) != category or e["status"] == NA:
                continue
            if is_preference_only(e):
                continue
            if category == "documents" and not e["criterion"]["mandatory"]:
                continue  # optional or later documents do not lower readiness
            if e.get("scored", True):
                rows.append((e["score"], e["criterion"]["weight"]))
                counts["met" if e["status"] == SAT else "not_met"] += 1
            else:
                counts["open"] += 1
                if fill is not None and e["status"] in {MISSING, UNCERTAIN, MANUAL}:
                    rows.append((fill, e["criterion"]["weight"]))
        total = sum(w for _, w in rows)
        raw = sum(s * w for s, w in rows) / total if total else None
        categories[category] = {
            "score": round(raw, 1) if raw is not None else None,
            "raw_score": raw,
            "weight": weight,
            "evaluated": len(rows),
            **counts,
        }
    return categories


def overall(categories):
    available = sum(c["weight"] for c in categories.values() if c["raw_score"] is not None)
    if not available:
        return None, 0
    total = sum(
        c["raw_score"] * c["weight"] for c in categories.values() if c["raw_score"] is not None
    )
    return round(total / available, 1), available


def analyze(snapshot):
    requirements = [Criterion.model_validate(c) for c in snapshot["requirements"]]
    scholarship = snapshot.get("scholarship") or {}
    evaluations = [
        evaluate(
            c,
            snapshot["facts"],
            snapshot["as_of"],
            snapshot.get("semantic_assessments"),
            scholarship,
        )
        for c in requirements
    ]
    weights = dict(snapshot["weights"])
    mandatory = [e for e in evaluations if e["criterion"]["mandatory"]]
    statuses = {e["status"] for e in mandatory}
    judgement = [
        e
        for e in mandatory
        if e["status"] in {MANUAL, UNCERTAIN}
        and not is_confirmation(e)
        and not is_preference_only(e)
    ]
    if not requirements:
        eligibility, eligibility_status = "Insufficient information", "insufficient"
    elif FAIL in statuses:
        eligibility = "Not eligible — a mandatory requirement is not met"
        eligibility_status = "not_eligible"
    elif judgement or any((c.conditions or {}).get("unread") for c in requirements):
        eligibility, eligibility_status = "Manual review required", "manual_review"
    elif statuses & {MISSING, MANUAL, UNCERTAIN}:
        eligibility = "Potentially eligible — missing evidence"
        eligibility_status = "missing_evidence"
    else:
        eligibility, eligibility_status = "Eligible based on available evidence", "eligible"

    categories = category_scores(evaluations, weights)
    for name, category in categories.items():
        category["method"] = (
            "Document readiness (uploaded ÷ required)"
            if name == "documents"
            else "Share of decided requirements that are met"
        )
    score, available_weight = overall(categories)
    low, _ = overall(category_scores(evaluations, weights, fill=0))
    high, _ = overall(category_scores(evaluations, weights, fill=100))
    qualification = [
        e
        for e in evaluations
        if fit_category(e["criterion"]) not in {None, "documents"}
        and e["status"] != NA
        and not is_preference_only(e)
    ]
    decided = [e for e in qualification if e.get("scored", True)]
    coverage = len(decided) / len(qualification) if qualification else 0
    if not decided:
        fit_status = "insufficient"
    elif coverage < 1:
        fit_status = "provisional"
    else:
        fit_status = "complete"
    fit = {
        "status": fit_status,
        "value": score if fit_status != "insufficient" else None,
        "provisional_value": score if fit_status != "insufficient" else None,
        "range": {"min": low, "max": high} if low is not None else None,
        "coverage": round(coverage * 100),
        "decided": len(decided),
        "applicable": len(qualification),
        "open_requirements": [
            {
                "title": e["criterion"]["title"],
                "status": e["status"],
                "category": fit_category(e["criterion"]),
            }
            for e in qualification
            if not e.get("scored", True)
        ],
        "message": (
            "Insufficient information to calculate a reliable Fit Score."
            if fit_status == "insufficient"
            else "Provisional: some requirements still need evidence or review."
            if fit_status == "provisional"
            else ""
        ),
    }

    gaps, strengths, recommendations = [], [], []
    deadline = scholarship.get("deadline")
    days = (
        (date.fromisoformat(deadline) - date.fromisoformat(snapshot["as_of"])).days
        if deadline
        else None
    )
    for evaluation in evaluations:
        criterion = evaluation["criterion"]
        evaluation["fit_category"] = fit_category(criterion)
        evaluation["counted_in_score"] = bool(
            evaluation["fit_category"]
            and evaluation.get("scored", True)
            and not is_preference_only(evaluation)
        )
        status = evaluation["status"]
        if status in {SAT, NA}:
            if status == SAT:
                strengths.append(
                    {
                        "title": criterion["title"],
                        "description": evaluation["reason"],
                        "criterion_id": criterion["id"],
                        "evidence": evaluation["evidence"],
                    }
                )
            continue
        if is_preference_only(evaluation):
            continue
        if status == FAIL:
            prefix = "Not met: "
        elif status == MISSING:
            prefix = "Provide evidence: "
        elif is_confirmation(evaluation):
            prefix = "Confirm: "
        else:
            prefix = "Review: "
        priority = (
            "Critical"
            if criterion["mandatory"] and status == FAIL
            else "High"
            if criterion["mandatory"]
            else "Medium"
        )
        gap = {
            "title": prefix + criterion["title"],
            "description": evaluation["reason"],
            "priority": priority,
            "status": status,
            "category": criterion["category"],
            "criterion_id": criterion["id"],
            "evidence": evaluation["evidence"],
            "source_text": criterion["source_text"],
        }
        gaps.append(gap)
        impact = 100 if priority == "Critical" else 70 if priority == "High" else 40
        urgency = (
            0
            if days is not None and days < 0
            else max(10, 100 - max(days if days is not None else 60, 0))
        )
        description = (
            f"{'Historical application: ' if days is not None and days < 0 else ''}"
            f"{evaluation['reason']} Check the source requirement and upload genuine supporting "
            "evidence."
        )
        recommendations.append(
            {
                **gap,
                "description": description,
                "impact": impact,
                "urgency": urgency,
                "feasibility": 80,
                "priority_score": round(impact * 0.5 + urgency * 0.3 + 80 * 0.2, 1),
                "deadline": deadline,
                "historical": days is not None and days < 0,
            }
        )
    documents = [
        e
        for e in evaluations
        if e["criterion"]["criterion_type"] == "document_required" and e["criterion"]["mandatory"]
    ]
    required_count = sum(max(int(e["criterion"]["required_value"] or 1), 1) for e in documents)
    complete = sum(
        min(len(e["evidence"]), max(int(e["criterion"]["required_value"] or 1), 1))
        for e in documents
    )
    counts = {label: 0 for label in STATUS_LABELS.values()}
    for e in evaluations:
        counts[STATUS_LABELS[e["status"]]] += 1
    return {
        "eligibility": eligibility,
        "eligibility_status": eligibility_status,
        "overall_score": fit["value"],
        "fit": fit,
        "categories": categories,
        "evaluations": evaluations,
        "status_counts": counts,
        "strengths": strengths,
        "gaps": gaps,
        "recommendations": sorted(recommendations, key=lambda r: -r["priority_score"]),
        "documents_complete": complete,
        "documents_required": required_count,
        "critical_gaps": sum(g["priority"] == "Critical" for g in gaps),
        "scoring_coverage": round(available_weight / max(sum(weights.values()), 1) * 100),
        "days_remaining": days,
        "closed": days is not None and days < 0,
        "disclaimer": DISCLAIMER,
        "score_method": SCORE_METHOD,
        "scoring_version": "2.0",
    }
