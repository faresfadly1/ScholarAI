# Independent accuracy test (December 2026)

How accurate is the scholarship analysis on official pages and CVs that were **never used to build
it**? Three sets were labelled by hand. In every round the labels were committed to git **before**
the program was run on them, so the order can be checked in the history.

| Set | Official pages | CVs (fictional) | Pairs | Requirements | Labels committed in | First run committed in |
|---|---|---|---|---|---|---|
| 1 `cases.json` | 8 (short exact excerpts) | 6 | 48 | 27 | `5465552` | `8cf6c20` |
| 2 `cases_2.json` | 6 (long exact excerpts) | 5 | 30 | 26 | `c28030e` | next commit |
| 3 `cases_3.json` | 5 (long exact excerpts) | 4 | 20 | 19 | `ff756bc` | `ad09fb9` |

## Blind results (first run on each set)

| Measure | Set 1 | Set 2 | Set 3 |
|---|---|---|---|
| CV facts read correctly | 24/27 (88.9%) | 26/27 (96.3%) | 20/20 (100%) |
| Requirements turned into a rule | 23/27 (85.2%) | 15/26 (57.7%) | 12/19 (63.2%) |
| Requirement decisions equal to the label | 86/162 (53.1%) | 64/130 (49.2%) | 38/76 (50.0%) |
| Eligibility outcome equal to the label | 26/48 (54.2%) | 19/30 (63.3%) | 15/20 (75.0%) |
| False "eligible" | 2 | 2 | 0 |
| False "not eligible" | 0 | 1 | 4 (one page) |
| Open question decided as "not met" | 0/80 | 1/80 | 0/42 |
| Citations that are exact excerpts | 100% | 100% | 100% |

**These are the numbers to quote for unseen pages.** Most differences are requirements that the
program left open or did not find, not wrong decisions.

## What was corrected, and the result on the same pages afterwards

Each round exposed general defects (a decimal comma read as a whole number, the paper-based TOEFL
score used as the internet-based one, section minimums ignored, whole sections skipped because of
their heading, countries read as subjects, a completed degree's age not checked). They were corrected
as general rules. The sets are no longer independent after that, so these results show that the
defects are fixed; they do **not** estimate accuracy on new pages.

| Measure (after the corrections) | Set 1 | Set 2 | Set 3 |
|---|---|---|---|
| Requirements turned into a rule | 27/27 | 25/26 | 17/19 |
| Turned into a rule or shown as "not read automatically" | 27/27 | 26/26 | 19/19 |
| Requirement decisions equal to the label | 140/162 (86.4%) | 125/130 (96.2%) | 52/76 (68.4%) |
| Eligibility outcome equal to the label | 41/48 (85.4%) | 28/30 (93.3%) | 19/20 (95.0%) |
| False "eligible" / false "not eligible" | 0 / 0 | 0 / 0 | 0 / 0 |
| Fit Score arithmetic (independent implementation) | 48/48 | 30/30 | 20/20 |
| Fit Score equal to the one computed from the labels | 36/48 | 21/30 | 10/20 |

Because no rule set reads every page, a condition that matches no rule is now **shown to the user as
"not read automatically"**. It is not scored, and the program does not say "eligible" while such a
sentence exists.

The remaining Fit Score differences come from requirements left open and from required documents,
which the labels do not include but the score does.

`tests/test_independent_catalog.py` keeps the safety properties: no false "eligible", no false "not
eligible", exact citations, correct arithmetic, nothing dropped silently.

## Limits

- 19 pages and 15 fictional CVs, labelled by one annotator. The numbers have wide uncertainty.
- Pages are English texts; most are Erasmus Mundus programmes.
- Some labels are debatable. They were **not** changed after the runs. Example: a TOEFL score below
  the minimum is labelled "not met" in set 1, while the program keeps it open when the page accepts
  another test.

Run: `python -m eval.independent_catalog.evaluate --cases cases_3.json --name my_run`
