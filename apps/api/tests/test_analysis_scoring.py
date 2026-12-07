"""Regression tests: a realistic CV analysed against a typical scholarship must not collapse to 0."""

import pytest

from app.parsers.documents import extract_facts
from app.parsers.requirements import extract_requirements
from app.schemas.contracts import Criterion
from app.scoring.engine import analyze, evaluate
from app.services.analysis import profile_facts

CV = """Curriculum Vitae
Education
B.Sc. in Computer Science, Cairo University, 2019-2023
GPA: 3.4 / 4.0
Experience
Software Engineering Intern at Valeo, 2022
Machine learning engineer, employed at XYZ, 2023-2025
Skills: Python, PyTorch, SQL, Docker
Research: graduation project on computer vision for medical imaging
Languages: Arabic (native), English (IELTS 7.0)
"""
SCHOLARSHIP = """Eligibility requirements:
- Applicants must hold a Bachelor's degree in Computer Science, Engineering or a related field
- Minimum GPA of 3.0 on a 4.0 scale
- English proficiency: IELTS 6.5 or TOEFL iBT 90
- At least two years of professional experience after graduation
- Strong motivation and research interest in sustainable development
Required documents:
- Two recommendation letters
- Transcript
"""
WEIGHTS = {
    "academic": 30,
    "language": 15,
    "research": 15,
    "technical": 15,
    "experience": 10,
    "documents": 15,
}


def cv_facts(text=CV):
    facts = {}
    for fact in extract_facts([{"page": 1, "text": text}], "CV").facts:
        facts.setdefault(fact.key, []).append(
            {"value": fact.value, "confidence": fact.confidence, "snippet": fact.snippet}
        )
    return facts


def snapshot(facts, text=SCHOLARSHIP):
    requirements = [
        {**c.model_dump(mode="json"), "id": str(i)}
        for i, c in enumerate(extract_requirements(text))
    ]
    return {
        "requirements": requirements,
        "facts": facts,
        "weights": WEIGHTS,
        "as_of": "2026-12-07",
        "scholarship": {},
    }


def by_key(result, key):
    return next(e for e in result["evaluations"] if e["criterion"]["key"] == key)


@pytest.mark.parametrize(
    "line,field",
    [
        ("B.Sc. in Computer Science, Cairo University, 2019-2023", "Computer Science"),
        (
            "Bachelor of Engineering in Computer Engineering - Ain Shams University",
            "Computer Engineering",
        ),
        ("Major: Electrical Engineering (2018-2022)", "Electrical Engineering"),
        ("Bachelor in Computer Engineering", "Computer Engineering"),
    ],
)
def test_field_of_study_stops_at_institution_and_dates(line, field):
    assert [f["value"] for f in cv_facts(line)["field_of_study"]] == [field]


@pytest.mark.parametrize(
    "line",
    [
        "B.Sc. in Computer Science",
        "BSc Computer Science",
        "BEng (Hons) Mechanical",
        "Bachelor of Science",
    ],
)
def test_degree_abbreviations_are_recognised(line):
    assert {f["value"] for f in cv_facts(line)["degree"]} == {"Bachelor"}


def test_language_score_written_in_a_cv_is_evidence():
    assert [f["value"] for f in cv_facts()["ielts"]] == [7.0]
    assert [f["value"] for f in cv_facts("TOEFL iBT: 95")["toefl"]] == [95.0]


def test_gpa_requirement_keeps_its_scale():
    criterion = extract_requirements("Minimum GPA of 3.0 on a 4.0 scale")[0]
    assert (criterion.key, criterion.required_value, float(criterion.unit)) == ("gpa", 3.0, 4.0)


def test_field_match_accepts_listed_field_inside_a_longer_name():
    rule = Criterion(
        category="field_of_study",
        title="Field",
        criterion_type="one_of",
        key="field_of_study",
        required_value=["Computer Science", "Engineering"],
        source_text="Bachelor's degree in Computer Science, Engineering or a related field",
    )
    ok = evaluate(rule, {"field_of_study": [{"value": "Computer Science and AI", "confidence": 1}]})
    assert ok["status"] == "SATISFIED"
    related = evaluate(rule, {"field_of_study": [{"value": "Data Science", "confidence": 1}]})
    assert related["status"] == "MANUAL_REVIEW"  # "related field" is a human decision


def test_mandatory_qualitative_match_keeps_its_overlap_score():
    rule = Criterion(
        category="research",
        title="Research",
        criterion_type="semantic_match",
        key="research",
        required_value="Research experience in computer vision",
        source_text="Research experience in computer vision",
    )
    result = evaluate(rule, {"research": [{"value": "Thesis on computer vision", "confidence": 1}]})
    assert result["status"] == "MANUAL_REVIEW"
    assert result["score"] > 0


def test_requirements_needing_human_review_do_not_drag_the_score_to_zero():
    result = analyze(
        snapshot(
            {"toefl": [{"value": 100, "confidence": 1}]},
            "TOEFL >= 90\nApplicants must be citizens of an eligible country",
        )
    )
    assert result["categories"]["language"]["score"] == 100
    assert result["categories"]["academic"]["score"] is None
    assert result["overall_score"] == 100
    # Citizenship is an eligibility gate the applicant confirms; it is not part of the Fit Score.
    assert any(g["title"].startswith("Confirm:") for g in result["gaps"])
    assert result["fit"]["coverage"] == 100


def test_profile_fills_gaps_but_never_overrides_documents():
    profile = {
        "degree": "Bachelor of Science",
        "field_of_study": "Computer Science",
        "gpa": 3.5,
        "gpa_scale": 4,
        "english_test": "IELTS",
        "english_score": 7.5,
    }
    facts = profile_facts(profile, existing={"gpa": [{"value": 3.4}]})
    assert "gpa" not in facts and "gpa_scale" not in facts
    assert facts["ielts"][0]["value"] == 7.5
    assert facts["degree"][0]["value"] == "Bachelor of Science"
    assert facts["field_of_study"][0]["source"] == "Profile (self-reported)"
    assert profile_facts({"english_test": "Other", "english_score": 100}, {}) == {}


def test_realistic_cv_and_scholarship_score_above_zero():
    facts = cv_facts()
    result = analyze(snapshot(facts))
    assert by_key(result, "field_of_study")["status"] == "SATISFIED"
    assert by_key(result, "degree")["status"] == "SATISFIED"
    assert by_key(result, "gpa")["status"] == "SATISFIED"
    language = next(e for e in result["evaluations"] if e["criterion"]["category"] == "language")
    assert language["status"] == "SATISFIED"
    assert result["eligibility"] != "Eligibility issue detected"
    assert result["overall_score"] >= 50
