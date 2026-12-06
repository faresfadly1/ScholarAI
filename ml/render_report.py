import argparse
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs/academic"
RESULTS = ROOT / "apps/api/eval/results/charts"
parser = argparse.ArgumentParser(
    description="Render the technical report with Pandoc and WeasyPrint."
)
parser.add_argument("output", type=Path)
args = parser.parse_args()
args.output.parent.mkdir(parents=True, exist_ok=True)

css = """
@page { size: A4; margin: 16mm 16mm 16mm; @top-left { content: "OSTİM TECHNICAL UNIVERSITY · SENG 378"; color: #287257; font-size: 8pt; font-weight: 700; } @bottom-right { content: "SCHOLARAI 2.0   /   " counter(page) " OF " counter(pages); color: #31524b; font-size: 8pt; } }
* { box-sizing: border-box; }
body { color: #21322d; font: 9.75pt/1.34 'DejaVu Sans', sans-serif; }
h1 { color: #153d30; font-size: 23pt; line-height: 1.1; margin: 0 0 .45em; }
h2 { color: #20634a; font-size: 14pt; margin: .75em 0 .3em; }
h3 { color: #1b5a45; }
p, ul { margin: .34em 0 .62em; orphans: 3; widows: 3; }
a { color: #126447; overflow-wrap: anywhere; }
li { margin-bottom: .27em; }
table { width: 100%; border-collapse: collapse; margin: .45em 0 .7em; font-size: 9.15pt; }
th, td { vertical-align: top; padding: .33em .52em; border-bottom: 1px solid #cddcd5; }
th { background: #e6f0ec; color: #173f32; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
code { font-size: .9em; overflow-wrap: anywhere; }
figure { margin: .4em 0 .65em; break-inside: avoid; }
img { display: block; max-width: 100%; max-height: 59mm; margin: auto; }
figcaption { text-align: center; color: #4d665c; font-size: 8.5pt; margin-top: .4em; }
"""
source = (DOCS / "technical-report.md").read_text()
source = source.replace(
    "](takeover-evidence.md)",
    "](https://github.com/faresfadly1/ScholarAI/blob/generative-ai-final-project/docs/academic/takeover-evidence.md)",
)


def picture(name, caption):
    return f'<figure><img src="{(RESULTS / name).as_uri()}" alt="{caption}"><figcaption>{caption}</figcaption></figure>'


source = re.sub(
    r"```mermaid.*?```",
    picture("architecture_v2.png", "Figure 1. Local system boundaries and evidence flow."),
    source,
    flags=re.DOTALL,
)
source = source.replace(
    "## 6. Evaluation",
    picture(
        "finetune_loss.png",
        "Figure 2. Training windows and validation loss from the observed MLX run.",
    )
    + "\n\n## 6. Evaluation",
)
source = source.replace(
    "## 7. Responsible",
    picture(
        "e7d_independent.png",
        "Figure 3. Corrected E7d measurements from 37 paired cases.",
    )
    + "\n\n## 7. Responsible",
)
with tempfile.TemporaryDirectory() as work:
    cache = Path(work)
    (cache / "report.css").write_text(css)
    body = subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "html5"],
        input=source,
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    (cache / "report.html").write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>ScholarAI 2.0 Technical Report</title></head><body>"
        + body
        + "</body></html>"
    )
    subprocess.run(
        [
            "weasyprint",
            "-s",
            str(cache / "report.css"),
            str(cache / "report.html"),
            str(args.output),
        ],
        check=True,
    )

# WeasyPrint 66 + pydyf 0.12 write an invalid trailer entry "/Info None 0 R" that strict readers
# reject. It sits inside the xref-stream dictionary, so replacing it with the same number of spaces
# keeps every byte offset valid.
data = args.output.read_bytes()
bad = b"/Info None 0 R"
if bad in data:
    args.output.write_bytes(data.replace(bad, b" " * len(bad)))
try:
    import pypdf

    print(f"{args.output}: {len(pypdf.PdfReader(str(args.output)).pages)} pages (validated with pypdf)")
except ImportError:
    print(f"{args.output}: written (pypdf not installed, not validated)")

