# Fine-tuned end-to-end regression — diagnosis

## Training data (ml/data/train.jsonl, 468 examples)

* targets using the single-quote template: 240 / 468
* prompts containing document sources S#: 468, catalog records D#: 104, external-API records A#: 0

## E5/E6 live contexts (56 cases)

* mean sources per case: S 5.0, D 1.3, A 1.2 (training fact prompts contained S only)

| arm | answers using template | correct with template | correct without | cites D# | cites A# | mean output chars | JSON valid |
|---|---|---|---|---|---|---|---|
| advanced_rag|base_model | 0/46 | — | 29/46 | 0 | 0 | 992 | 48/56 |
| advanced_rag|finetuned_model | 37/46 | 16/37 | 4/9 | 8 | 4 | 572 | 54/56 |

## Fine-tuned losses vs advanced base (14 cases)

| case | type | template? | fine-tuned cites | answer start |
|---|---|---|---|---|
| q03 | numeric | yes | D,S | Monthly stipend — first phase (4 semesters). The official guideline states (D1, p. 6): "140,000 HUF per month  |
| q07 | numeric | no | A | Monthly allowance — Korean language programme: 14,400,000 KRW per year ≈ 556,402 TRY, 10,101 EUR. 14,400,000 K |
| q09 | numeric | yes | S | Monthly stipend — first phase (4 semesters). The official guideline states (S1, p. 3): "HUF 140,000". HUF 140, |
| q10 | numeric | yes | S | Online application deadline. The official guideline states (S5, p. 11): "Applications should be submitted; sav |
| q12 | factual | yes | S | Accommodation contribution. The official guideline states (S3, p. 2): "HUF 40,000/month (cca EUR 100) to accom |
| q17 | numeric | yes | A,S | Monthly stipend — first phase (4 semesters). The official guideline states (A1, p. 11): "140,000 HUF per month |
| q21 | factual | yes | S | Medical certificate. The official guideline states (S3, p. 14): "must be issued and signed by a physician to d |
| q23 | factual | yes | S | Must apply to at least one Type B university. The official guideline states (S1, p. 5): "Must apply to at leas |
| q24 | numeric | yes | S | Online application deadline. The official guideline states (S1, p. 25): "by Thursday, February 12 at 11 am". b |
| q26 | numeric | yes | S | TOPIK not required to apply; TOPIK/TOEFL/IBP scores earn extra points. The official guideline states (S1, p. 6 |
| q32 | factual | yes | S | Citizenship of an NIIED designated country. The official guideline states (S1, p. 11): "All applicants must ho |
| q33 | factual | yes | S | The official guideline states (S3, p. 54): "must submit their official graduation certificate (or diploma) and |
| q36 | factual | no | S | The current official guideline states (S2, p. 6): "HUF 400,000 graduation allowance upon completion of their d |
| q46 | multi_source | no | A,S | The current 2026 guideline states "16,560,000 KRW per year" (S3). The official 2026 guideline states "14,400,0 |
