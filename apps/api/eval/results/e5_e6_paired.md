# E5/E6 paired comparison

Source: e5_e6_basic_vs_advanced_rag_end_to_end.json (ran_at 2026-12-05T23:25:00.370478+00:00), n = 56

## `basic_rag` vs `advanced_rag|base_model` — correct

* only `basic_rag`: 4 ['q15', 'q34', 'q35', 'q53']
* only `advanced_rag|base_model`: 16 ['q01', 'q02', 'q04', 'q07', 'q09', 'q12', 'q13', 'q18', 'q23', 'q38', 'q46', 'q49', 'q50', 'q51', 'q52', 'q55']
* exact McNemar p = 0.0118

## `basic_rag` vs `advanced_rag|base_model` — behavior_ok

* only `basic_rag`: 5 ['q15', 'q19', 'q34', 'q35', 'q53']
* only `advanced_rag|base_model`: 16 ['q01', 'q02', 'q04', 'q07', 'q09', 'q12', 'q13', 'q18', 'q23', 'q30', 'q38', 'q46', 'q49', 'q51', 'q52', 'q55']
* exact McNemar p = 0.0266

## `advanced_rag|base_model` vs `advanced_rag|finetuned_model` — correct

* only `advanced_rag|base_model`: 14 ['q03', 'q07', 'q09', 'q10', 'q12', 'q17', 'q21', 'q23', 'q24', 'q26', 'q32', 'q33', 'q36', 'q46']
* only `advanced_rag|finetuned_model`: 8 ['q08', 'q27', 'q29', 'q47', 'q48', 'q53', 'q54', 'q56']
* exact McNemar p = 0.2863

## `advanced_rag|base_model` vs `advanced_rag|finetuned_model` — behavior_ok

* only `advanced_rag|base_model`: 15 ['q03', 'q07', 'q09', 'q10', 'q12', 'q17', 'q21', 'q23', 'q24', 'q26', 'q32', 'q33', 'q36', 'q46', 'q49']
* only `advanced_rag|finetuned_model`: 10 ['q08', 'q19', 'q27', 'q29', 'q47', 'q48', 'q50', 'q53', 'q54', 'q56']
* exact McNemar p = 0.4244

## `basic_rag` vs `advanced_rag|finetuned_model` — correct

* only `basic_rag`: 12 ['q03', 'q10', 'q15', 'q17', 'q21', 'q24', 'q26', 'q32', 'q33', 'q34', 'q35', 'q36']
* only `advanced_rag|finetuned_model`: 18 ['q01', 'q02', 'q04', 'q08', 'q13', 'q18', 'q27', 'q29', 'q38', 'q47', 'q48', 'q49', 'q50', 'q51', 'q52', 'q54', 'q55', 'q56']
* exact McNemar p = 0.3616

## `basic_rag` vs `advanced_rag|finetuned_model` — behavior_ok

* only `basic_rag`: 12 ['q03', 'q10', 'q15', 'q17', 'q21', 'q24', 'q26', 'q32', 'q33', 'q34', 'q35', 'q36']
* only `advanced_rag|finetuned_model`: 18 ['q01', 'q02', 'q04', 'q08', 'q13', 'q18', 'q27', 'q29', 'q30', 'q38', 'q47', 'q48', 'q50', 'q51', 'q52', 'q54', 'q55', 'q56']
* exact McNemar p = 0.3616

## Fine-tuned losses against the advanced base arm (answer excerpts)

| case | type | base answer (start) | fine-tuned answer (start) |
|---|---|---|---|
| q03 | numeric | The monthly stipend for Stipendium Hungaricum master's students is HUF 43,700 (approximately EUR 211). The stipend is a contribution to the living exp | Monthly stipend — first phase (4 semesters). The official guideline states (D1, p. 6): "140,000 HUF per month ≈ 20,861 TRY, 379 EUR". 140,000 HUF per  |
| q07 | numeric | The yearly monthly allowance for GKS scholars in the degree program is 16,560,000 KRW (approximately 619,999 USD). This amount is subject to budget av | Monthly allowance — Korean language programme: 14,400,000 KRW per year ≈ 556,402 TRY, 10,101 EUR. 14,400,000 KRW per year ≈ 556,402 TRY, 10,101 EUR. |
| q09 | numeric | The monthly stipend for the Stipendium Hungaricum doctoral scholarship is HUF 140,000 (approximately EUR 1,355 for the first phase of education, 4 sem | Monthly stipend — first phase (4 semesters). The official guideline states (S1, p. 3): "HUF 140,000". HUF 140,000 |
| q10 | numeric | The deadline for the Stipendium Hungaricum Dissertation Scholarship is 30 April 2026, 14:00 CET (S1). The deadline for the Stipendium Hungaricum Disse | Online application deadline. The official guideline states (S5, p. 11): "Applications should be submitted; saved-only applications will not be conside |
| q12 | factual | Yes, the Dissertation Scholarship includes an accommodation contribution. The monthly stipend is HUF 43,700 per month during the scholarship period, a | Accommodation contribution. The official guideline states (S3, p. 2): "HUF 40,000/month (cca EUR 100) to accommodation costs for the whole duration of |
| q17 | numeric | If you fail the Hungarian as a foreign language exam, you cannot be admitted to any Hungarian study programmes. You must complete an obligatory one-ye | Monthly stipend — first phase (4 semesters). The official guideline states (A1, p. 11): "140,000 HUF per month ≈ 20,861 TRY, 379 EUR". 140,000 HUF per |
| q21 | factual | You should not upload your medical certificate to the Stipendium Hungaricum online system. According to the Application Guide, Scholarship holders sho | Medical certificate. The official guideline states (S3, p. 14): "must be issued and signed by a physician to declare the medical condition of the appl |
| q23 | factual | A GKS Embassy Track applicant can choose up to THREE universities under Type A and Type B, and at least one of your choices must be from a Type B univ | Must apply to at least one Type B university. The official guideline states (S1, p. 5): "Must apply to at least one of the universities from Type B ○  |
| q24 | numeric | The GKS Embassy Track online application closes on February 25, 2026, at 6 PM (KST) (S3). The GKS Embassy Track online application closes on February  | Online application deadline. The official guideline states (S1, p. 25): "by Thursday, February 12 at 11 am". by Thursday, February 12 at 11 am |
| q26 | numeric | GKS scholars must achieve at least Level 3 on TOPIK within a yearlong Korean language program to proceed to their degree program. If they have already | TOPIK not required to apply; TOPIK/TOEFL/IBP scores earn extra points. The official guideline states (S1, p. 69): "scholars must take a Korean languag |
| q32 | factual | Dual citizenship is not allowed for the GKS program. Applicants must not hold Korean citizenship. If you have dual citizenship, you are not eligible t | Citizenship of an NIIED designated country. The official guideline states (S1, p. 11): "All applicants must hold citizenship of NIIED designated count |
| q33 | factual | The GKS recommendation letter must be dated within one year of the application deadline. Applicants who have prepared their letters in advance may sub | The official guideline states (S3, p. 54): "must submit their official graduation certificate (or diploma) and final academic transcript to the GKS Ce |
| q36 | factual | No, Dissertation Scholarship holders are not entitled to the HUF 400,000 graduation allowance. According to the call for application, those awarded a  | The current official guideline states (S2, p. 6): "HUF 400,000 graduation allowance upon completion of their defence.". HUF 400,000 graduation allowan |
| q46 | multi_source | The Global Korea Scholarship (GKS) degree allowance per year is 16,560,000 KRW (approximately 556,402 TRY, 10,101 EUR) (S3). The Global Korea Scholars | The current 2026 guideline states "16,560,000 KRW per year" (S3). The official 2026 guideline states "14,400,000 KRW per year" (A1), so use the 2026 v |
