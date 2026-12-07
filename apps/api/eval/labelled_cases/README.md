# Labelled-case evaluation (v2.0.3)

56 cases = 8 synthetic CVs × 7 scholarship texts. Five texts are shortened adaptations of official
pages (Chevening, EMECS Erasmus Mundus, DAAD EPOS, DAAD Master Studies; URLs in `cases.json`); two are
synthetic. The CVs are fictional people; no real applicant's data is used.

For every case `cases.json` holds, written by hand before the first run:

- the facts a reader would take from each CV (77 facts),
- the status of every requirement (232 decisions): Met / Not met / Missing evidence / Manual review,
- the mandatory-eligibility outcome,
- the Fit Score, worked out by hand with the published formula.

The cases cover suitable, unsuitable, partially suitable and insufficient-evidence situations: completed
and in-progress degrees, year-only dates, self-reported language levels, tests below a threshold,
"related field" judgements, residence rules, nationality lists and a CV with almost no information.

```bash
cd apps/api
python -m eval.labelled_cases.evaluate    # prints the metrics, writes results.json
```

`tests/test_labelled_cases.py` runs the same evaluation in CI and requires every metric to stay at 100%
and every safety count at 0.

## Results

| Metric | Blind run | After code fixes | After label review |
| --- | --- | --- | --- |
| CV extraction accuracy (77 facts) | 92.2% | 100% | 100% |
| Requirement precision | 100% | 100% | 100% |
| Requirement recall | 93.1% | 96.6% | 100% |
| Requirement status accuracy (232) | 77.2% | 91.4% | 100% |
| Mandatory eligibility accuracy (56) | 75.0% | 92.9% | 100% |
| Fit Score accuracy (hand-computed) | 78.6% | 89.3% | 100% |
| Scoring maths reproduced independently | 100% | 100% | 100% |
| Citation accuracy (exact excerpts) | 100% | 100% | 100% |
| Open requirements decided as Not met | 0 / 92 | 0 / 92 | 0 / 104 |
| False critical gaps | 0 | 0 | 0 |
| False "not eligible" | 0 | 0 | 0 |
| Missed "not eligible" | 9 | 3 | 0 |

"Scoring maths reproduced" re-implements the published formula independently and applies it to the
engine's own decisions; it checks the arithmetic, separately from whether the decisions are right.

### Code fixes made after the blind run (general rules, not case-specific)

- CV: nationality and language vocabularies broadened (Serbian, Swahili, Vietnamese and ~100 more);
  "M.Sc." with a trailing dot no longer loses the field; every degree is recorded, so graduation years
  are available; single-word job titles ("Engineer, Company, dates") are recognised.
- CV: experience after the first degree is computed from the job dates with a lower bound (from the end
  of the graduation year) and an upper bound (from its start).
- Engine: a degree's age and post-degree experience are decided only when both bounds agree, otherwise
  Manual review; "preliminary transcripts are accepted" lets an in-progress degree satisfy the degree
  requirement.
- Extraction: an explicit "citizens of A, B, C or D" list is complete, so other nationalities are Not
  met; a non-English CEFR level stated as "is required" is a requirement.

### Label corrections (12 labels, listed with reasons in `cases.json` → `label_corrections`)

All three kinds of correction were labelling errors by the annotator, not changes made to match the
program:

- **Year-only graduation** (2 labels): a job starting in the graduation year cannot be shown to be
  "after the degree" without the month.
- **DAAD residence rule** (6 labels): "resident in Germany for longer than 15 months" concerns residence
  history, which a CV does not state; the pre-registered real-source labels already called this Manual
  review.
- **IELTS-or-TOEFL alternatives** (4 labels): a TOEFL below the threshold fails one route, but an IELTS
  score is unknown, so the requirement is Missing evidence, not Not met (unknown is never failed).

One excerpt was also corrected: the DAAD Master text had lost the official page's "Who can apply?"
heading.

## Limitations

- After the fixes and label review the 100% figures are in-sample: the same cases revealed the defects.
  The blind-run column is the honest estimate for unseen texts.
- CVs are clean, single-column text. Real PDFs (two columns, letter-spacing, tables) are handled by the
  PDF layer and checked separately; scanned CVs without a text layer are not supported.
- "Related field", residence history and declarations are deliberately left to a human.
