"""Draw Figure 1 of the technical report (system boundaries and evidence flow).

    python3 ml/plot_architecture.py   # writes apps/api/eval/results/charts/architecture_v2.png  (ml/.venv)
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parents[1] / "apps/api/eval/results/charts/architecture_v2.png"
INK, FILL, EDGE, LINE = "#173f35", "#e9f3ef", "#9cc3b5", "#3f7a68"
W, H = 3.3, 0.9
BOXES = {
    "docs": (0.0, 3.0, "Official PDF and DOCX", "Extract → split → embed"),
    "db": (4.0, 3.0, "PostgreSQL / pgvector", "Catalog, vectors, API cache"),
    "ext": (8.0, 3.0, "External data", "ROR · OpenAlex · Frankfurter"),
    "q": (0.0, 1.6, "Student question", "Rewrite, filter, retrieve"),
    "ret": (4.0, 1.6, "Retrieval and evidence", "Dense + BM25 → RRF → rerank\n→ CRAG gate"),
    "llm": (8.0, 1.6, "Qwen2.5-1.5B (local MLX)", "Base default · QLoRA selectable\nNumbered context → JSON"),
    "rules": (8.0, 0.2, "Deterministic rule engine", "Authoritative eligibility verdict;\nflags contradicting answers"),
    "web": (4.0, 0.2, "Next.js workspace", "Citations, checks, tracker, AI Lab"),
}


def anchor(key, side):
    x, y, *_ = BOXES[key]
    return {"l": (x, y + H / 2), "r": (x + W, y + H / 2), "t": (x + W / 2, y + H),
            "b": (x + W / 2, y)}[side]


fig, ax = plt.subplots(figsize=(11.5, 4.4), dpi=200)
for x, y, title, sub in BOXES.values():
    ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=FILL, ec=EDGE, lw=1.4))
    ax.text(x + 0.15, y + H - 0.2, title, fontsize=10.5, weight="bold", color=INK, va="top")
    ax.text(x + 0.15, y + H - 0.48, sub, fontsize=8.6, color=INK, va="top", linespacing=1.3)
for a, b in [(("docs", "r"), ("db", "l")), (("ext", "l"), ("db", "r")), (("db", "b"), ("ret", "t")),
             (("q", "r"), ("ret", "l")), (("ret", "r"), ("llm", "l")), (("llm", "b"), ("rules", "t")),
             (("rules", "l"), ("web", "r"))]:
    ax.annotate("", xy=anchor(*b), xytext=anchor(*a),
                arrowprops=dict(arrowstyle="-|>", color=LINE, lw=1.4))
ax.set_xlim(-0.1, 11.4)
ax.set_ylim(0.1, 4.0)
ax.axis("off")
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
