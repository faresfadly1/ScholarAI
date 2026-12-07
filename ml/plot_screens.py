"""Compose the application-screenshot figure of the technical report.

    ml/.venv/bin/python ml/plot_screens.py   # writes apps/api/eval/results/charts/screens_v203.png

Sources are real screenshots taken with synthetic accounts only (no personal data):
docs/screenshots/2.0.3/ (production v2.0.3, 7 Dec 2026) and docs/screenshots/2.0/ (deployed 2.0).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs/screenshots"
OUT = ROOT / "apps/api/eval/results/charts/screens_v203.png"
FONT = ImageFont.truetype(
    str(next((Path(__file__).parent / ".venv").glob("lib/python*/site-packages/matplotlib/"
                                                     "mpl-data/fonts/ttf/DejaVuSans.ttf"))), 30)
INK, EDGE, GAP, LABEL, WIDTH = "#173f35", "#9cc3b5", 28, 52, 2400

panels = [
    [("2.0.3/analysis-desktop-production.png", None, "(a) Scholarship analysis, desktop"),
     ("2.0.3/analysis-mobile-375-production.png", (0, 0, 750, 905), "(b) Mobile, 375 px")],
    [("2.0/assistant-finetuned-webgpu-answer.png", (296, 362, 940, 672),
      "(c) Grounded Assistant (fine-tuned, WebGPU)"),
     ("2.0/ai-lab-desktop.png", (256, 100, 1330, 470), "(d) AI Lab")],
]


def load(rel, box):
    im = Image.open(SHOTS / rel).convert("RGB")
    return im.crop(box) if box else im


rows = []
for row in panels:
    ims = [(load(rel, box), label) for rel, box, label in row]
    # same height in a row, total width fills the figure
    ratio = sum(im.width / im.height for im, _ in ims)
    h = int((WIDTH - GAP * (len(ims) - 1)) / ratio)
    rows.append([(im.resize((int(im.width * h / im.height), h), Image.LANCZOS), label)
                 for im, label in ims])

height = sum(r[0][0].height + LABEL for r in rows) + GAP * (len(rows) - 1)
fig = Image.new("RGB", (WIDTH, height), "white")
draw = ImageDraw.Draw(fig)
y = 0
for r in rows:
    x = 0
    for im, label in r:
        fig.paste(im, (x, y))
        draw.rectangle((x, y, x + im.width - 1, y + im.height - 1), outline=EDGE, width=2)
        draw.text((x + 4, y + im.height + 10), label, font=FONT, fill=INK)
        x += im.width + GAP
    y += r[0][0].height + LABEL + GAP
fig.save(OUT, optimize=True)
print(OUT, fig.size)
