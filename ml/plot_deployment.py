"""Draw the local-vs-production architecture figure of the technical report (v2.0.3).

    ml/.venv/bin/python ml/plot_deployment.py   # writes apps/api/eval/results/charts/deployment_v203.png

Facts follow docs/deployment/free-webgpu-2.0.md and the v2.0.3 acceptance records.
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parents[1] / "apps/api/eval/results/charts/deployment_v203.png"
INK, FILL, EDGE, LINE = "#173f35", "#e9f3ef", "#9cc3b5", "#3f7a68"
PROD, PEDGE = "#f6f1e4", "#c9b27a"
W, H = 2.75, 1.08
X = [1.55, 4.65, 7.75, 10.85]
BOXES = {
    # local demonstration (one 8 GB laptop)
    "l_web": (X[0], 3.35, "Next.js 16 (local)", "Workspace, Assistant,\nAI Lab", FILL, EDGE),
    "l_api": (X[1], 3.35, "FastAPI (local)", "RAG, eligibility engine,\nFit Score, answer checks", FILL, EDGE),
    "l_db": (X[2], 3.35, "PostgreSQL 18", "pgvector: catalog,\nchunks, HNSW index", FILL, EDGE),
    "l_llm": (X[3], 3.35, "MLX server", "Qwen2.5-1.5B 4-bit;\nQLoRA adapter per call", FILL, EDGE),
    # public production ($0 per month)
    "p_web": (X[0], 1.6, "Visitor's browser", "UI; WebLLM on WebGPU\ngenerates the text", PROD, PEDGE),
    "p_vercel": (X[1], 1.6, "Vercel Hobby", "Next.js 16; /api proxy\nwith shared secret", PROD, PEDGE),
    "p_api": (X[2], 1.6, "Render Free", "FastAPI, 512 MB: RAG,\neligibility, Fit Score", PROD, PEDGE),
    "p_db": (X[3], 1.6, "Supabase Free", "PostgreSQL + pgvector;\nprivate Storage", PROD, PEDGE),
    "p_hf": (X[0], 0.2, "Hugging Face", "Pinned MLC models:\nbase and QLoRA", PROD, PEDGE),
    "p_ext": (X[2], 0.2, "External services", "ROR, OpenAlex,\nFrankfurter, Brevo", PROD, PEDGE),
}


def anchor(key, side):
    x, y, *_ = BOXES[key]
    return {"l": (x, y + H / 2), "r": (x + W, y + H / 2), "t": (x + W / 2, y + H),
            "b": (x + W / 2, y)}[side]


fig, ax = plt.subplots(figsize=(11.8, 4.6), dpi=200)
for x, y, title, sub, fc, ec in BOXES.values():
    ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=1.4))
    ax.text(x + 0.12, y + H - 0.14, title, fontsize=11.5, weight="bold", color=INK, va="top")
    ax.text(x + 0.12, y + H - 0.44, sub, fontsize=9.8, color=INK, va="top", linespacing=1.18)
arrows = [("l_web", "r", "l_api", "l"), ("l_api", "r", "l_db", "l"),
          ("p_web", "r", "p_vercel", "l"), ("p_vercel", "r", "p_api", "l"),
          ("p_api", "r", "p_db", "l"), ("p_hf", "t", "p_web", "b"), ("p_ext", "t", "p_api", "b")]
for a, sa, b, sb in arrows:
    ax.annotate("", xy=anchor(b, sb), xytext=anchor(a, sa),
                arrowprops=dict(arrowstyle="-|>", color=LINE, lw=1.4))
ax.annotate("", xy=anchor("l_llm", "t"), xytext=anchor("l_api", "t"),
            arrowprops=dict(arrowstyle="-|>", color=LINE, lw=1.4,
                            connectionstyle="arc3,rad=-0.16"))
for y, text in [(3.35 + H / 2, "LOCAL\n8 GB Apple M2\n(demo)"),
                (1.6 + H / 2, "PRODUCTION\n$0 per month"),
                (0.2 + H / 2, "")]:
    ax.text(1.35, y, text, fontsize=11, weight="bold", color=INK, ha="right", va="center",
            linespacing=1.3)
ax.plot([0.0, 13.7], [2.95, 2.95], color=EDGE, lw=1, ls=(0, (4, 3)))
ax.set_xlim(0.0, 13.7)
ax.set_ylim(0.1, 5.15)
ax.axis("off")
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
