"""Safety properties measured on the independent accuracy sets, and the defects they exposed."""

from datetime import date

import pytest

from app.parsers.cv import birth_date
from app.parsers.requirements import extract_source, field_list
from app.schemas.contracts import Criterion
from app.scoring.engine import evaluate
from eval.independent_catalog.evaluate import run
from eval.labelled_cases.evaluate import cv_facts


@pytest.mark.parametrize("cases", ["cases.json", "cases_2.json", "cases_3.json"])
def test_no_unsafe_decision_on_independent_sets(cases):
    result = run(cases)
    assert result["false_eligible"] == 0, result["errors"]
    assert result["false_not_eligible"] == 0, result["errors"]
    assert result["exact_citations"]["percent"] == 100.0
    assert result["fit_arithmetic"]["percent"] == 100.0
    # Nothing the source asks for is dropped silently.
    assert result["requirements_found_or_shown_for_manual_reading"]["percent"] == 100.0


def rules(text):
    return extract_source("## Requirements\n" + text)["criteria"]


def one(text, key):
    return next(c for c in rules(text) if c.key == key)


def decide(criterion, facts):
    facts = {k: [{"value": v, "confidence": 1}] for k, v in facts.items()}
    return evaluate(Criterion.model_validate(criterion), facts, "2026-12-22")["status"]


def test_decimal_comma_and_section_minimum():
    c = one("- IELTS Academic (minimum score 6,5 with no individual score under 6)", "ielts")
    assert c.required_value == 6.5
    assert decide(c, {"ielts": 6.0}) == "NOT_SATISFIED"
    assert decide(c, {"ielts": 7.0}) == "MANUAL_REVIEW"  # the section scores are unknown


@pytest.mark.parametrize(
    "line,score",
    [
        ("- TOEFL: 580 (paper based) / 237 (Computer based) / 87 (Internet based)", 87),
        ("- TOEFL: CBT 220, ITP 550, IBT 80", 80),
        ("- Older TOEFL test, before Jan 26, 2026: minimum 90 overall", 90),
        ("- TOEFL iBT (<2026): Total score 100, Listening: 22, Reading: 24", 100),
        ("- TOEFL min.87, IELTS min. 6.5", 87),
    ],
)
def test_internet_based_toefl_minimum(line, score):
    found = [x for c in rules(line) for x in (c.children or [c]) if x.key == "toefl"]
    assert [(c.required_value, c.operator) for c in found] == [(score, ">=")]


def test_section_score_is_not_an_age_limit():
    assert not [c for c in rules("- The minimum score is 94 with no subscore below 22.")
                if c.category == "age"]  # fmt: skip


def test_countries_are_not_subjects():
    text = ("Candidates that have obtained their bachelor's degree in an EU country or in "
            "Australia, Canada, Ireland or New Zealand must upload a letter.")  # fmt: skip
    assert field_list(text) == []
    assert not [c for c in rules(text) if c.key == "field_of_study"]


def test_low_score_stays_open_when_other_tests_are_accepted():
    text = (
        "- IELTS: 6.5 or higher\n- TOEFL iBT: 80 or higher\n- Cambridge C1 Advanced: 160 or higher"
    )
    merged = next(c for c in rules(text) if c.criterion_type == "any_of")
    assert decide(merged, {"ielts": 6.0, "toefl": 70}) == "MISSING_EVIDENCE"


def test_citizenship_outside_the_eu():
    c = one(
        "- You hold a nationality in a country outside the EU/EEA or Switzerland.", "nationality"
    )
    assert decide(c, {"nationality": "Egypt"}) == "SATISFIED"
    assert decide(c, {"nationality": "Germany"}) == "NOT_SATISFIED"
    assert decide(c, {"nationality": "Norway"}) == "NOT_SATISFIED"
    assert decide(c, {}) == "MISSING_EVIDENCE"


def test_broad_subject_area_is_never_an_automatic_failure():
    c = one("- A Master's degree (or equivalent) in Medicine or Life Sciences", "field_of_study")
    assert decide(c, {"field_of_study": "Molecular Biology"}) == "SATISFIED"
    assert decide(c, {"field_of_study": "Computer Engineering"}) == "MANUAL_REVIEW"


def test_age_counts_on_the_published_day():
    c = one("- You are not older than 35 years of age on 1 September 2027.", "age_max")
    assert decide(c, {"date_of_birth": "1991-06-01"}) == "NOT_SATISFIED"  # 35 now, 36 on the day
    assert decide(c, {"date_of_birth": "1992-06-01"}) == "SATISFIED"


def test_sentence_without_a_rule_is_shown_and_blocks_an_eligible_verdict():
    unread = [c for c in rules("- Compulsory subjects are mathematics plus chemistry or physics.\n"
                               "The translated grade is at least a 2.7 in the German system.")
              if c.conditions.get("unread")]  # fmt: skip
    assert unread and not unread[0].mandatory
    assert decide(unread[0], {}) == "MANUAL_REVIEW"


@pytest.mark.parametrize(
    "line,field",
    [
        ("Bachelor's degree in Mining Engineering, Federal University of Minas Gerais, 2013 - 2017",
         "Mining Engineering"),
        ("Bachelor of Computer Science, Bandung Institute of Technology, 2019 - 2023",
         "Computer Science"),
        ("BSc Physics, 2020 - 2024", "Physics"),
        ("Bachelor of Technology in Mechanical Engineering, Anna University, 2019 - 2023",
         "Mechanical Engineering"),
    ],
)  # fmt: skip
def test_field_of_study_spellings(line, field):
    facts = cv_facts(f"Sam Taylor\n\nEDUCATION\n{line}\n", date(2026, 12, 22))
    assert facts["field_of_study"][0]["value"] == field


def test_birth_date_is_read_only_when_unambiguous():
    assert birth_date("14 March 2000") == "2000-03-14"
    assert birth_date("25/12/1996") == "1996-12-25"
    assert birth_date("02/08/1995") is None  # 2 August or 8 February


def test_a_forbidden_citizenship_is_listed_next_to_the_eligible_countries():
    text = (
        "## Eligibility requirements\n"
        "- Be a national of a World Bank member developing country on this list;\n"
        "- Not hold dual citizenship of any developed country;"
    )
    found = extract_source(text)["criteria"]
    assert [c.category for c in found] == ["nationality", "other"]
    assert all(c.criterion_type == "manual_review" and c.mandatory for c in found)


def test_repeated_minimum_scores_and_headings_are_listed_once():
    text = (
        "## Language requirements\n"
        "- TOEFL iBT (minimum score 93) or IELTS Academic (minimum score 6.5).\n"
        "- Applicants must reach a minimum score of 93 in the TOEFL iBT or 6.5 in IELTS Academic.\n"
        "- Minimum eligibility criteria\n"
    )
    found = extract_source(text)["criteria"]
    merged = [c for c in found if c.criterion_type == "any_of"]
    assert len(merged) == 1
    scores = sorted((child.key, child.required_value) for child in merged[0].children)
    assert scores == [("ielts", 6.5), ("toefl", 93)]
    assert not [c for c in found if c.source_text.strip("- ") == "Minimum eligibility criteria"]


def test_form_filling_instructions_are_not_requirements():
    text = (
        "## Admission requirements\n"
        "- Applicants must have two years of relevant work experience.\n"
        "- The applicant should give additional information on the experience in the empty space.\n"
        "- The applicants should not indicate the same experience in several categories.\n"
    )
    found = extract_source(text)["criteria"]
    assert [c.category for c in found] == ["experience"]
    assert "two years" in found[0].source_text
