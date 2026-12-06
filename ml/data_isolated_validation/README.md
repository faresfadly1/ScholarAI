# Isolated validation for future model selection

This 20-case pack uses curated paraphrases of two official Erasmus Mundus application guides
verified on 6 December 2026. The programmes and source URLs are absent from the prior training,
validation, and frozen E7d inputs. Six questions target each programme, four compare the two,
and four require abstention based on the supplied source excerpts. It is a limited,
context-provided validation pack, not a ranking benchmark or an estimate of broad generalization.

Freeze the YAML before inference. Use this pack to compare candidate checkpoints with identical
prompt templates, context order, and decoding. Evaluate on E7d only after freezing any new
configuration, without using its results to tune. The original checkpoint-500 decision and
recorded E7d run predate this pack. No training or final-test score is claimed for these cases.

Run each candidate separately using the cached MLX server. Keep result filenames distinct:

```bash
cd apps/api
LLM_FINETUNED_ADAPTER=/absolute/path/to/candidate \
  .venv/bin/python -m eval.validate_checkpoint /absolute/path/to/candidate-validation.json
```

Score uses valid typed JSON, expected answer phrases, and the required source IDs. An absent
answer requires an explicit abstention without asserted facts. Treat the count as a rubric
proxy and review raw mistakes before using it for checkpoint selection.
