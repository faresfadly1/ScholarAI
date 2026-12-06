# Checkpoint and routing study (uncontaminated validation pack only)

SFT validation split audit: {'near_duplicate': 46, 'shared_fact': 4} — not used.

| candidate | success | fact (12) | compare (4) | abstain (4) | valid JSON | invalid citations | mean latency ms |
|---|---|---|---|---|---|---|---|
| base | 10/20 | 7/12 | 3/4 | 0/4 | 20/20 | 0 | 1800 |
| checkpoint-300 | 6/20 | 5/12 | 0/4 | 1/4 | 16/20 | 0 | 2614 |
| checkpoint-400 | 3/20 | 2/12 | 0/4 | 1/4 | 20/20 | 0 | 2029 |
| scholarai-qlora-checkpoint-500 | 10/20 | 7/12 | 0/4 | 3/4 | 20/20 | 0 | 2074 |
| checkpoint-600 | 6/20 | 5/12 | 0/4 | 1/4 | 16/20 | 0 | 3681 |

Rule 1 — selected checkpoint: **scholarai-qlora-checkpoint-500**

Rule 2 — routing table:

* chances: **base** (no uncontaminated validation evidence)
* eligibility: **base** (no uncontaminated validation evidence)
* out_of_scope_risk: **finetuned** (pack abstain: base 0/4, fine-tuned 3/4)
* conflict: **base** (pack compare: base 3/4, fine-tuned 0/4)
* fact: **base** (pack fact: base 7/12, fine-tuned 7/12)

Rule 3 — routed differs from base: **True**
