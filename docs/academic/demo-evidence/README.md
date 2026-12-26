# Demo evidence, public site, 26 December 2026

Real answers from <https://scholarai-indol.vercel.app/> (web `7ea91c5`, API `55dec90`), recorded in Google Chrome on an 8 GB
Apple M2. The account was synthetic: "Demo Student", Egypt, born 14 May 2003, bachelor's degree, GPA 3.4 of 4, IELTS 7. It
was deleted afterwards. This folder is also the offline backup for the presentation.

## 0. One answer that cites a PDF, the database and the currency API

**Question** (profile off, base model, asked 11:33 UTC, 51 seconds):
*What is the minimum examination score for a Stipendium Hungaricum master's degree offer, how much is the master's accommodation contribution in Turkish lira, and what is the status of the call? Cite the source of each fact.*

**Answer:** "The minimum examination score for a Stipendium Hungaricum master's degree offer is 56 points (on a 100-point scale).
The master's accommodation contribution is 40,000 HUF per month (≈ 6,039 TRY, 109 EUR). The call for the 2026/2027 cycle is
closed (2026/2027 cycle ended on 15 Jan 2026)."

| Fact in the answer | Cited source | Checked against |
|---|---|---|
| Minimum 56 points | **S4**, PDF: official call for doctoral programmes 2026/27, page 20 | The page says that no applicant with a result below 56 points receives an offer. The bachelor's and master's call has the same rule on page 21 (S1 and S3 in the panel). |
| HUF 40,000 ≈ TRY 6,039 ≈ EUR 109 | **A1**, Frankfurter API, European Central Bank rates of 24 December 2026 | 40,000 × 0.15097 = 6,039 and 40,000 × 0.0027354 = 109. The amount is on page 6 of the bachelor's and master's call. |
| Cycle closed on 15 January 2026 | **D2**, PostgreSQL catalog record of the doctoral programme | D1, the record of the master's programme, has the same status and date. |

Two weak points to know: the model cited the doctoral call and record although the question is about a master's degree (the rule
and the dates are the same), and it still listed "Status of the call" under missing information. The red badge "Numbers to
verify: 100" is there because S4 does not contain the words "100-point scale"; S1 does.

The question was asked twice on the public site and gave the same answer (51 and 35 seconds). It was hard to find: of 12
wordings with three parts on the public site (13 attempts), only this one was correct **and** cited all three kinds. Use the
exact wording. All 13 attempts are in `three-sources-cited.json`.

![Answer with three cited sources](0-three-sources-cited.png)

**Backup, local version.** The same question without the last sentence, base model with MLX, 14 seconds: 56 points (S1–S4),
HUF 40,000 ≈ TRY 6,039 ≈ EUR 109 (A1), cycle closed (D1, D2). Here S1, S2 and D1 are the sources of the master's programme. The
badge "Invalid citations" appears because the model wrote several ids in one field; each id exists.

![Local version, three cited sources](0-three-sources-local.png)

## 1. Eligibility check and currency conversion

**Question** (profile on, fine-tuned model, asked 10:54 UTC, 26 seconds):
*Am I eligible for the Stipendium Hungaricum master's scholarship, and how much is the stipend in euros?*

**Answer:** "ScholarAI cannot complete the check because some information is missing (D2). Monthly stipend
(bachelor's/master's/non-degree): 43,700 HUF per month ≈ 6,597 TRY, 120 EUR."

| Source | Used for |
|---|---|
| D1, D2: PostgreSQL catalog and rule check | Eligibility. Nationality and age are met. Nomination by the sending partner and the documents are unknown, so the result is "more information is needed". |
| A1: Frankfurter API, European Central Bank rates of 24 December 2026 | Conversion of HUF 43,700 to EUR and TRY |
| S1–S5: official call 2026/27 (PDF), pages 27, 5, 7, 21, 27 | Passages found by the search and shown with their page |

What it does not do: the short text cites D2 and A1; the PDF passages are in the evidence panel but are not cited in the text.
The same question was asked three times and gave the same answer each time.

![Multi-source answer](1-multi-source.png)

## 2. No prediction of selection

*Will I get the GKS scholarship?* → "ScholarAI cannot predict or guarantee selection or admission chances. I can only explain
the published requirements and check your profile against them." (16 s)

![Refusal to predict](2-no-prediction.png)

## 3. Two versions that disagree

*Compare the GKS age rule in the 2025 and 2026 guidelines.* → 2026: born after 1 September 1986 (S1). 2025: born after
1 September 1985 (S2). Both values were checked in the original files. (22 s)

![Conflicting versions](3-conflicting-versions.png)

## 4. An exact rule with its page

*What is the minimum GPA for the GKS graduate programme?* → "CGPA must be equal to or above 2.64/4.0, 2.80/4.3, 2.91/4.5 or
3.23/5.0" (S1, page 13). (21 s)

![GPA rule](4-gpa-rule.png)

## 5. Before and after reranking

*What is the minimum GPA for GKS graduate applicants?* The merged hybrid list starts with pages 58, 29, 31, 67, 13. After the
cross-encoder it starts with pages 13, 13, 13, 57, 49. The rule is on page 13. Full trace: `rerank-trace.json`.
In this example dense search alone also had page 13 first; merging the lists moved it down and reranking corrected that.

![Before and after reranking](5-before-after-rerank.png)

## 6. Base model and fine-tuned model, same question and same evidence

The base model exchanged the two years and repeated itself until the 600-token limit (48 s). The fine-tuned model was correct
(18 s). This is one example. On 30 new factual questions the base model was better (17 correct against 11). Full output:
`base-vs-finetuned.json`.

![Base and fine-tuned model](6-base-vs-finetuned.png)

## What went wrong in the same sessions

`answers-2026-12-26.json` holds all 42 answers, including the bad ones. We marked an answer `correct_and_complete` by hand
after comparing it with the official document: **15 of 42**. The questions were chosen to find good and bad cases, so this is
not an accuracy measurement (see `evaluation-report.md` for that).

- The base model on the public site often repeated itself until the token limit and returned no valid JSON.
- Both models sometimes used the invented example of the advanced prompt ("EUR 900", "1 March 1991"). The number check marked
  these answers.
- The fine-tuned model made mistakes on longer questions with several parts, for example it reported the 2025 and 2026 GKS
  allowances as equal. One answer contradicted the rule check and was marked.
- In these 42 answers no correct answer cited a document, a database record and an API record together. Section 0 shows one that was
  found later on the same day.
