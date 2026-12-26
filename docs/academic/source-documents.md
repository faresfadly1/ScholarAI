# Source documents of the RAG corpus

The corpus is six official files, retrieved on 5 December 2026 and pinned by SHA-256 in
`apps/api/knowledge/sources.yaml`. On 26 December 2026 the four Stipendium Hungaricum files were no
longer on the publisher's website (HTTP 404), so `python -m app.genai.ingest --fetch` stops at the
first of them on a new computer.

The Internet Archive holds copies whose SHA-256 is **identical** to the pinned value (downloaded and
compared on 26 December 2026). The submission package also contains the six files in
`09-source-documents/`, for the review of this project only; they belong to their publishers and are
not in the public repository.

## Rebuild the corpus

Copy the six files into `apps/api/knowledge/raw/` with the names below (from the package or from the
archive links), then run, in `apps/api`:

```bash
uv run python -m app.genai.ingest
```

Files that are already present are not downloaded again. Compare the checksums with `shasum -a 256`.

| File | Official address on 26 December 2026 | Archived copy with the same SHA-256 | SHA-256 |
|---|---|---|---|
| `gks_g_2026_guidelines.pdf` | online: <https://www.esteri.it/wp-content/uploads/2026/02/2026-GKS-G-Application-Guidelines-English.pdf> | <https://web.archive.org/web/20260418140923id_/https://www.esteri.it/wp-content/uploads/2026/02/2026-GKS-G-Application-Guidelines-English.pdf> | `265bf19e864a51809937625ba23358945865ae10ddfc894646d4c1966be8ed1a` |
| `gks_g_2025_guidelines.docx` | online: <https://www.esteri.it/wp-content/uploads/2025/02/2025-GKS-G-Application-Guidelines-English.docx> | no archived copy found; the official file is online | `7c0dbea35649de3603cd9d097851941241e88e86407a44f579e8f2170dfd90ec` |
| `sh_ba_ma_call_2026_27.pdf` | removed (404): <https://stipendiumhungaricum.hu/wp-content/uploads/2025/10/BA_MA_OTM_Call_for_Applications_2026_27.pdf> | <https://web.archive.org/web/20251222193334id_/https://stipendiumhungaricum.hu/wp-content/uploads/2025/10/BA_MA_OTM_Call_for_Applications_2026_27.pdf> | `3e6c44716f3dfb0972f17e92e3d29cd16abf408ceab6ec139f98306b89d32649` |
| `sh_phd_call_2026_27.pdf` | removed (404): <https://stipendiumhungaricum.hu/wp-content/uploads/2025/10/PhD_Call_for_Applications_2026_27.pdf> | <https://web.archive.org/web/20251222193331id_/https://stipendiumhungaricum.hu/wp-content/uploads/2025/10/PhD_Call_for_Applications_2026_27.pdf> | `67553e54b6a8e851b90d83f4fbb0b9877a4457021b378d3527b3bceecd9ba975` |
| `sh_application_guide_2026_27.pdf` | removed (404): <https://stipendiumhungaricum.hu/wp-content/uploads/2025/11/Application_Guide_for_the_Stipendium_Hungaricum_Programme_2026_27_final.pdf> | <https://web.archive.org/web/20251111175315id_/https://stipendiumhungaricum.hu/wp-content/uploads/2025/11/Application_Guide_for_the_Stipendium_Hungaricum_Programme_2026_27_final.pdf> | `fbd675af57594534299e45d864bed9db0436aea1e7ae046e91afd5c73feea61b` |
| `sh_dissertation_call.pdf` | removed (404): <https://stipendiumhungaricum.hu/wp-content/uploads/2026/03/SH_Dissertation_Scholarship_Call_for_Applications.pdf> | <https://web.archive.org/web/20260417153446id_/https://stipendiumhungaricum.hu/wp-content/uploads/2026/03/SH_Dissertation_Scholarship_Call_for_Applications.pdf> | `d0117a4f0d4d6c084ac63375966f2726b818c63d3cbeb8b903466b41be2a17c9` |

The deployed application is not affected: its database already holds the text, the vectors and the
page numbers. Only the "Open official source" links of Stipendium Hungaricum passages lead to a
page that no longer exists.
