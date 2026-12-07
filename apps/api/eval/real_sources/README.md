# Real-source extraction evaluation (v2.0.3)

`ground_truth.json` holds hand-made labels for seven official scholarship sources (eleven URLs:
DAAD, DAAD EPOS, EMECS Erasmus Mundus, Stipendium Hungaricum page + Call PDF + documents PDF, a
DAAD organisation page, the Chevening hub page and the Chevening eligibility + work-experience
pages). The labels were written from the official pages **before** the v2.0.3 extractor was run
against them. `evaluate.py` fetches the sources through the production fetcher (SSRF-safe, same PDF
reflow and multi-source combination as the pipeline) and scores the rule-based extractor.

```bash
cd apps/api
python -m eval.real_sources.evaluate --cache /tmp/scholarai-sources   # live fetch, cached locally
```

Fetched page text is third-party content and is not committed; `results.json` holds only the
metrics and the titles of any missed or extra items.

## Results (live fetch, 2026-12-07)

| Metric | First blind run | After fixes |
| --- | --- | --- |
| Requirement precision | 97.4% (38/39) | 100% (38/38) |
| Requirement recall | 100% (38/38) | 100% (38/38) |
| Document precision / recall | 100% / 100% (20) | 100% / 100% (20) |
| Citation accuracy (exact excerpt) | 100% (85/85) | 100% (84/84) |
| Metadata accuracy | 92.9% (13/14) | 100% (14/14) |
| Page-type accuracy | 100% (7/7) | 100% (7/7) |

The blind run found two defects, both on Stipendium Hungaricum, and both were fixed with general
rules rather than source-specific ones:

1. A sentence telling *nominated applicants* to obtain a medical certificate was extracted as an
   eligibility requirement. Post-award duties ("nominated applicants", "awardees") are now skipped,
   like the existing "scholarship holders" rule.
2. The host country was lost because metadata was read from the combined text, where the Call PDF's
   list of sending-partner countries outweighs the host. Metadata is now read per source and merged
   (first source that states a detail wins).

**Limitation:** after these fixes the 100% figures are measured on the same seven sources that
revealed the defects, so they are not an independent estimate. The independent check is the
labelled-case suite in `apps/api/eval/labelled_cases/`, which was written separately.
