"""v2.0.3: evidence-aware Fit Score, section-aware extraction, multi-source scholarships, CV parsing.

All scholarship text is synthetic or a short excerpt; expected values are worked out by hand in the
comments, never copied from the program's output."""

from datetime import date

import pytest

from app.parsers.documents import extract_facts
from app.parsers.metadata import (
    extract_page_metadata,
    find_country,
    find_deadline,
    merge_source_metadata,
)
from app.parsers.requirements import extract_source
from app.schemas.contracts import Criterion
from app.scoring.engine import analyze, evaluate

WEIGHTS = {"academic": 25, "research": 20, "technical": 20, "language": 15, "experience": 10,
           "documents": 10}  # fmt: skip
TODAY = date(2026, 12, 7)


def facts_from(cv_text):
    facts = {}
    for f in extract_facts([{"page": 1, "text": cv_text}], "CV", today=TODAY).facts:
        facts.setdefault(f.key, []).append(
            {"value": f.value, "confidence": f.confidence, "snippet": f.snippet}
        )
    return facts


def run(scholarship_text, facts, as_of="2026-12-07", scholarship=None):
    criteria = extract_source(scholarship_text)["criteria"]
    requirements = [{**c.model_dump(mode="json"), "id": str(i)} for i, c in enumerate(criteria)]
    return analyze(
        {
            "requirements": requirements,
            "facts": facts,
            "weights": WEIGHTS,
            "as_of": as_of,
            "scholarship": scholarship or {},
        }  # fmt: skip
    )


def status_of(result, key):
    return next(e["status"] for e in result["evaluations"] if e["criterion"]["key"] == key)


CV = """Jane Doe
Education
B.Sc. in Computer Science, Cairo University, 2019-2023
GPA: 3.4 / 4.0
Experience
Software Engineer at XYZ, January 2025 - December 2025
Languages: English (C1)
"""
SCHOLARSHIP = """Eligibility requirements:
- Minimum GPA of 3.0 on a 4.0 scale
- IELTS 6.5 or TOEFL iBT 90
- At least two years of professional experience
Required documents:
- Transcript
"""


# ---------------------------------------------------------------- Fit Score maths


def test_provisional_score_is_shown_with_its_range_and_exact_maths():
    result = run(SCHOLARSHIP, facts_from(CV))
    assert status_of(result, "gpa") == "SATISFIED"  # 3.4 >= 3.0
    assert status_of(result, "work_experience_months") == "NOT_SATISFIED"  # 12 < 24 months
    assert status_of(result, "") == "MISSING_EVIDENCE"  # self-reported C1 is no IELTS/TOEFL
    assert status_of(result, "Transcript") == "MISSING_EVIDENCE"  # not uploaded
    fit = result["fit"]
    # Scored categories: academic 100 (w25), experience 0 (w10), documents 0 (w10).
    # value = 2500 / 45 = 55.56; language is open (w15): min 2500/60 = 41.67, max 4000/60 = 66.67
    assert fit["status"] == "provisional"
    assert fit["value"] == pytest.approx(55.6, abs=0.05)
    assert fit["range"] == {
        "min": pytest.approx(41.7, abs=0.05),
        "max": pytest.approx(66.7, abs=0.05),
    }
    assert (fit["decided"], fit["applicable"]) == (2, 3)
    assert result["overall_score"] == fit["value"]
    assert result["eligibility_status"] == "not_eligible"  # a mandatory requirement is not met
    gap = next(g for g in result["gaps"] if "experience" in g["title"].lower())
    assert gap["priority"] == "Critical"


def test_low_coverage_still_shows_a_provisional_score():
    # Only 1 of 4 qualification requirements can be decided (25% coverage, below the old 50% cut).
    text = """Eligibility requirements:
- Minimum GPA of 3.0 on a 4.0 scale
- IELTS 6.5 or TOEFL iBT 90
- At least two years of professional experience
- Applicants must have research experience
"""
    facts = facts_from("Jane Doe\nGPA: 3.2 / 4.0\n")
    fit = run(text, facts)["fit"]
    assert fit["status"] == "provisional"
    assert fit["value"] == 100.0  # the only decided requirement is met; nothing is invented
    assert fit["coverage"] == 25
    assert fit["range"]["min"] < fit["value"]  # the open items could still lower it


def test_score_is_unavailable_only_when_nothing_can_be_decided():
    fit = run("Eligibility requirements:\n- IELTS 6.5 or TOEFL iBT 90\n", {})["fit"]
    assert fit["status"] == "insufficient"
    assert fit["value"] is None and fit["provisional_value"] is None
    assert fit["range"] == {"min": 0.0, "max": 100.0}


def test_unknown_is_never_counted_as_failed():
    base = run("Eligibility requirements:\n- Minimum GPA of 3.0 on a 4.0 scale\n",
               facts_from("Jane Doe\nGPA: 3.4 / 4.0\n"))  # fmt: skip
    more = run(
        "Eligibility requirements:\n- Minimum GPA of 3.0 on a 4.0 scale\n- IELTS 6.5\n",
        facts_from("Jane Doe\nGPA: 3.4 / 4.0\n"),
    )
    assert base["fit"]["value"] == more["fit"]["value"] == 100.0
    assert more["eligibility_status"] == "missing_evidence"
    assert not more["critical_gaps"]


def test_no_requirements_means_insufficient_not_zero():
    result = run("The DAAD is the world's largest funding organisation for exchange.", {})
    assert result["fit"]["status"] == "insufficient"
    assert result["overall_score"] is None
    assert result["eligibility_status"] == "insufficient"


# ---------------------------------------------------------------- deterministic eligibility


def test_self_reported_level_is_not_a_certificate_but_a_lower_level_fails():
    rule = Criterion(category="language", title="English C1", criterion_type="language_level",
                     key="language_level:english", required_value="C1",
                     source_text="English C1")  # fmt: skip
    self_reported = evaluate(rule, {"language_level:english": [{"value": "C1", "confidence": 0.9}]})
    assert self_reported["status"] == "MISSING_EVIDENCE"
    lower = evaluate(rule, {"language_level:english": [{"value": "B1", "confidence": 0.9}]})
    assert lower["status"] == "NOT_SATISFIED"


@pytest.mark.parametrize("deadline,expected", [("2025-10-01", "NOT_SATISFIED"),
                                               ("2027-10-01", "MISSING_EVIDENCE")])  # fmt: skip
def test_degree_in_progress_against_a_completion_date(deadline, expected):
    rule = Criterion(category="degree", title="Bachelor completed", criterion_type="degree_level",
                     key="degree", required_value="Bachelor", source_text="Bachelor completed",
                     conditions={"completed_before": deadline})  # fmt: skip
    facts = {"degree": [{"value": "Bachelor", "confidence": 0.9}],
             "degree_status": [{"value": "in_progress", "confidence": 0.9}]}  # fmt: skip
    assert evaluate(rule, facts, as_of="2026-12-07")["status"] == expected


# ---------------------------------------------------------------- extraction


def test_plain_colon_headings_start_sections():
    keys = [c.key for c in extract_source(SCHOLARSHIP)["criteria"]]
    assert keys == ["gpa", "", "work_experience_months", "Transcript"]


def test_post_award_duties_are_not_eligibility_requirements():
    text = """Eligibility requirements:
- Applicants must hold a Bachelor's degree
- Nominated applicants must obtain a medical certificate signed by a physician.
- All awardees are required to attend the orientation week.
"""
    criteria = extract_source(text)["criteria"]
    assert [c.key for c in criteria] == ["degree"]


def test_english_proof_for_english_taught_courses_is_a_language_requirement():
    text = """Eligibility requirements:
- For courses in English: official proof of English proficiency (IELTS or TOEFL).
"""
    [criterion] = extract_source(text)["criteria"]
    assert criterion.key == "language_proof" and criterion.mandatory
    assert criterion.conditions.get("applies_if")


def test_extracted_citations_are_exact_excerpts():
    text = SCHOLARSHIP.replace("\n", "\n\n")
    for criterion in extract_source(text)["criteria"]:
        assert criterion.source_text in text


def test_organisation_page_has_no_requirements():
    report = extract_source(
        "## Who we are\nWe are the largest funding organisation for international exchange.",
        title="Who we are",
    )["report"]
    assert report["status"] == "insufficient" and report["requirement_count"] == 0


# ---------------------------------------------------------------- metadata


def test_deadline_must_be_stated_as_a_deadline():
    date_, quote = find_deadline("The application deadline is 15 January 2026 (14:00 CET).")
    assert date_.isoformat() == "2026-01-15" and "15 January 2026" in quote
    assert find_deadline("Funding is available until 31 August 2026.")[0] is None


def test_host_country_needs_dominance_and_respects_the_domain():
    assert find_country("Study in Hungary. Universities in Hungary welcome you.",
                        "https://example.hu/apply") == "Hungary"  # fmt: skip
    listed = "Eligible countries: Egypt, Jordan, Kenya, Morocco, Nigeria, Hungary, Hungary."
    assert not find_country(listed, "https://example.org")


def test_metadata_is_read_per_source_and_merged():
    sources = [
        {"url": "https://example.hu/apply", "text": "Study in Hungary. Life in Hungary."},
        {"url": "https://example.hu/call.pdf",
         "text": "Sending partners: Egypt, Jordan, Kenya, Morocco, Nigeria, Vietnam.\n"
                 "The application deadline is 15 January 2026."},
    ]  # fmt: skip
    merged = merge_source_metadata(sources)
    assert merged["country"] == "Hungary"
    assert merged["deadline"] == "2026-01-15"
    combined = extract_page_metadata("\n".join(s["text"] for s in sources), sources[0]["url"])
    assert combined.get("deadline") == "2026-01-15"


# ---------------------------------------------------------------- CV parsing


def test_cv_title_is_not_a_name_and_role_at_company_counts():
    facts = facts_from(
        "Curriculum Vitae\nJane Doe\nExperience\nSoftware Engineer at XYZ, January 2025 - December 2025\n"
    )
    assert [f["value"] for f in facts["name"]] == ["Jane Doe"]
    assert [f["value"] for f in facts["work_experience_months"]] == [12]  # Jan-Dec inclusive


def test_open_range_counts_whole_months_until_today():
    facts = facts_from(
        "Jane Doe\nExperience\nIT Intern, Example University, March 2026 - Present\n"
    )
    assert [f["value"] for f in facts["work_experience_months"]] == [9]  # 1 Mar - 7 Dec 2026


# ---------------------------------------------------------------- multi-source API


def test_scholarship_sources_can_be_added_and_removed(signed_in):
    c = signed_in
    item = c.post(
        "/api/scholarships/manual",
        json={"name": "Two-page scholarship",
              "text": "Eligibility requirements:\n- Minimum GPA of 3.0 on a 4.0 scale\n"},
    ).json()  # fmt: skip
    assert item["status"] == "Ready", item
    added = c.post(
        f"/api/scholarships/{item['id']}/sources",
        json={"text": "Required documents:\n- Transcript\n- Two recommendation letters\n",
              "label": "Documents page"},
    )  # fmt: skip
    assert added.status_code == 202, added.text
    detail = c.get(f"/api/scholarships/{item['id']}").json()
    keys = {r["data"]["key"] for r in detail["requirements"]}
    assert {"gpa", "Transcript", "Recommendation letter"} <= keys
    assert len(detail["data"]["extraction"]["sources"]) == 2
    removed = c.delete(f"/api/scholarships/{item['id']}/sources/0")
    assert removed.status_code == 200, removed.text
    keys = {
        r["data"]["key"] for r in c.get(f"/api/scholarships/{item['id']}").json()["requirements"]
    }
    assert keys == {"gpa"}
    assert c.delete(f"/api/scholarships/{item['id']}/sources/5").status_code == 404


def test_source_input_needs_exactly_one_kind(signed_in):
    item = signed_in.post(
        "/api/scholarships/manual",
        json={
            "name": "Source kinds",
            "text": "Eligibility requirements:\n- Minimum GPA of 3.0 on a 4.0 scale\n",
        },
    ).json()
    both = signed_in.post(f"/api/scholarships/{item['id']}/sources",
                          json={"url": "https://example.org", "text": "x"})  # fmt: skip
    assert both.status_code == 422
    private = signed_in.post(f"/api/scholarships/{item['id']}/sources",
                             json={"url": "http://127.0.0.1/admin"})  # fmt: skip
    assert private.status_code == 422


def test_analysis_without_requirements_explains_instead_of_scoring_zero(signed_in):
    item = signed_in.post(
        "/api/scholarships/manual",
        json={
            "name": "About us",
            "text": "We are a foundation that supports international students.",
        },
    ).json()
    response = signed_in.post("/api/analyses", json={"scholarship_id": item["id"]})
    assert response.status_code == 409
    assert "requirement" in response.json()["detail"].lower()


def test_url_scholarship_combines_pages_and_takes_the_official_title(signed_in, monkeypatch):
    from app.tasks import pipeline

    pages = {
        "https://example.org/programme": {
            "title": "Example Master Scholarship", "kind": "html", "links": [],
            "text": "## Eligibility requirements\n- Minimum GPA of 3.0 on a 4.0 scale\n",
        },
        "https://example.org/documents": {
            "title": "Documents", "kind": "html", "links": [],
            "text": "## Required documents\n- Transcript\n",
        },
    }  # fmt: skip
    monkeypatch.setattr(pipeline, "fetch_public_source",
                        lambda url: {**pages[url], "final_url": url})  # fmt: skip
    monkeypatch.setattr("app.api.scholarships.validate_url", lambda url: None)
    item = signed_in.post(
        "/api/scholarships/from-url",
        json={
            "url": "https://example.org/programme",
            "extra_urls": ["https://example.org/documents"],
        },
    ).json()
    assert item["status"] == "Ready", item
    assert item["name"] == "Example Master Scholarship"
    detail = signed_in.get(f"/api/scholarships/{item['id']}").json()
    by_key = {r["data"]["key"]: r["data"] for r in detail["requirements"]}
    assert by_key["gpa"]["source_url"] == "https://example.org/programme"
    assert by_key["Transcript"]["source_url"] == "https://example.org/documents"


# ---------------------------------------------------------------- year-only dates and lists


def test_degree_age_with_only_a_graduation_year():
    rule = Criterion(category="graduation", title="Degree not older than 6 years",
                     criterion_type="numeric_max", key="years_since_degree", required_value=6,
                     operator="<=", source_text="not more than six years old")  # fmt: skip

    def status(year):
        facts = {"graduation_year": [{"value": year, "confidence": 0.85}],
                 "degree_status": [{"value": "completed", "confidence": 0.85}]}  # fmt: skip
        return evaluate(rule, facts, as_of="2026-12-07")["status"]

    assert status(2021) == "SATISFIED"  # at most 5.9 years
    assert status(2019) == "NOT_SATISFIED"  # at least 6.9 years
    assert status(2020) == "MANUAL_REVIEW"  # 5.9 to 6.9 years: depends on the month


def test_experience_after_degree_uses_both_bounds():
    facts = facts_from(
        "Jane Doe\nEducation\nB.Sc. in Physics, Example University, 2018-2022\n"
        "Experience\nEngineer, Example Ltd, July 2022 - June 2024\n"
    )
    # Graduated sometime in 2022: between 18 (from Jan 2023) and 24 (from Jan 2022) months after.
    assert facts["work_experience_months_after_degree"][0]["value"] == 18
    assert facts["work_experience_months_after_degree_max"][0]["value"] == 24
    text = "Eligibility requirements:\n- At least two years of professional experience after the first degree\n"
    assert status_of(run(text, facts), "work_experience_months") == "MANUAL_REVIEW"
    one_year = "Eligibility requirements:\n- At least one year of professional experience after the first degree\n"
    assert status_of(run(one_year, facts), "work_experience_months") == "SATISFIED"


def test_preliminary_transcripts_accept_a_degree_in_progress():
    text = ("## Required degree\nThe applicant must hold at least a B.Sc. degree in Computer "
            "Science. At the time of application preliminary transcripts are accepted.\n")  # fmt: skip
    facts = facts_from(
        "Jane Doe\nEducation\nB.Sc. in Computer Science, Example University, 2023 - Present\n"
    )
    assert status_of(run(text, facts), "degree") == "SATISFIED"


def test_an_enumerated_citizenship_list_is_complete():
    text = "Eligibility requirements:\n- Applicants must be citizens of Egypt, Kenya, Vietnam, Brazil or Jordan\n"
    [criterion] = extract_source(text)["criteria"]
    assert criterion.conditions["list_complete"] is True
    other = facts_from("Jane Doe\nNationality: Serbian\n")
    assert status_of(run(text, other), "nationality") == "NOT_SATISFIED"
    linked = "Eligibility requirements:\n- Applicants must be citizens of the following countries: Egypt, Kenya, Vietnam\n"
    assert extract_source(linked)["criteria"][0].conditions["list_complete"] is False


def test_required_non_english_level_is_a_requirement():
    [criterion] = extract_source(
        "Eligibility requirements:\n- German language level A2 (CEFR) is required\n"
    )["criteria"]
    assert (criterion.key, criterion.required_value, criterion.mandatory) == (
        "language_level:german",
        "A2",
        True,
    )
