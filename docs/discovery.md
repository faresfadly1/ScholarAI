# Scholarship discovery

"Add a scholarship" opens a search over real scholarships collected from official pages. A student
can filter them, save one to the tracker, or add it to their own scholarships, which starts the
same extraction, CV analysis and Fit Score as an imported page. Importing a URL, PDF, Word file or
pasted text works as before (second tab).

## Data

| File | Content |
|---|---|
| `apps/api/knowledge/discovery_curated.yaml` | 45 scholarships read by hand on official pages (Chevening, Stipendium Hungaricum, Türkiye Bursları, Global Korea Scholarship, DAAD, university portals and others) |
| `apps/api/knowledge/discovery_lists/erasmus_mundus.json` | 191 programmes of the Erasmus Mundus Catalogue (European Commission, EACEA), with dates and requirements quoted from each programme's own site |
| `apps/api/knowledge/discovery_lists/euraxess.json` | 5 dated calls for students from EURAXESS |
| `apps/api/knowledge/discovery_excluded.json` | 9 catalogue programmes whose own page says there is no Erasmus Mundus scholarship for the coming intake, with the quote |
| `apps/api/knowledge/discovery.json` | Generated from the files above; loaded into the database when its version changes |

`scripts/build_discovery.py` builds the last two. It stops if a quote of a curated entry is not on
its official page, if a record breaks a rule in `app/discovery/records.py`, or if two records
describe the same scholarship.

This data is **separate from the academic corpus and evaluation sets** (`knowledge/sources.yaml`,
`catalog.yaml`, `eval/`). It has its own tables (`discovery_*`) and is never used by the RAG
pipeline or the experiments in the report.

## Rules

- Every date, opening status and funding class has a quote and the address it came from. What a page does not
  state is shown as "Not available" or "Unknown".
- The status is computed from the dates on the day of the search, never stored: a scholarship whose
  deadline has passed is always "Closed".
- "Fully funded" means the page says that tuition is covered **and** a living allowance is paid, or
  calls the award fully funded. Anything less is "Partially funded" or "Not available".
- Universities are listed only when the complete consortium list was read.
- Each result shows its source and the date it was last verified.

## Adding a scholarship

`POST /api/discovery/{slug}/add` makes one private copy per student (a second click returns the
same one) and reads the live official page. If the page cannot be read or lists no requirements,
the stored quotes are used and labelled with the date of the check. A quote is also used when the
live page still contains it but the rules missed it. A page that has changed always wins.

## Automatic refresh

`.github/workflows/keepalive.yml` calls `POST /api/discovery/refresh` once a day. The endpoint takes
no input and starts at most one run every 20 hours, in a thread of its own:

1. re-read the pages of the 20 records checked longest ago. If a quote is gone, the values it
   supported are removed and the student is told that the page changed;
2. weekly, re-read the Erasmus Mundus list; every two days, the EURAXESS list. New entries are added
   with only the values their page states. Withdrawn ones are hidden, not deleted, because a student
   may be tracking them. A list that was only half read changes nothing.

Requests are sent one at a time with a pause (2.5 s; 25 s for EURAXESS detail pages) through the same
SSRF-protected reader as imports. No key, paid service or personal computer is involved.

## Limits

- It is a catalogue of selected sources, not every scholarship in the world.
- Dates and eligibility were last checked on the date shown. The official page decides.
- DAAD's sites have been offline since a cyberattack on 17 December 2026, so its entries say so and
  their status is "Unknown".
- The accuracy of reading requirements automatically is measured in
  [`apps/api/eval/independent_catalog`](../apps/api/eval/independent_catalog/README.md).
