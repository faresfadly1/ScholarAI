"""The student-facing assistant (3.0).

Every answer is first composed by rules from verified records and official passages, so it works on
any device, without a language model. A language model may then rewrite it when the student asked
for that; the rewrite is shown only if it passes the checks in ``writer``.

Kept apart from ``app.genai``: the frozen experiments, their prompts and datasets are not touched.
"""
