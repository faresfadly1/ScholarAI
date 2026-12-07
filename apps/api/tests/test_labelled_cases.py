"""Regression guard: the 56 hand-labelled cases in eval/labelled_cases must stay correct.

Deterministic rules are expected to agree with every label; the safety counts must stay at zero."""

import contextlib
import io

from eval.labelled_cases.evaluate import run


def test_labelled_cases_match_every_label():
    with contextlib.redirect_stdout(io.StringIO()):
        summary = run(write=False)
    assert summary["cases"] >= 50
    for metric in (
        "cv_extraction_accuracy", "requirement_precision", "requirement_recall",
        "status_accuracy_exact", "eligibility_accuracy", "fit_score_accuracy",
        "scoring_maths_reproduced", "citation_accuracy",
    ):  # fmt: skip
        assert summary[metric] == 100.0, (metric, summary)
    assert summary["open_requirements_decided_as_not_met"].startswith("0/")
    assert summary["false_critical_gaps"] == 0
    assert summary["false_not_eligible"] == 0
    assert summary["missed_not_eligible"] == 0
