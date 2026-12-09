import argparse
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
@page { size: A4; margin: 15mm 15mm 15mm; @top-left { content: "OSTİM TECHNICAL UNIVERSITY · SENG 378 GENERATIVE AI"; color: #287257; font-size: 7.5pt; font-weight: 700; } @top-right { content: "Final project report · 27 December 2026"; color: #31524b; font-size: 7.5pt; } @bottom-right { content: "SCHOLARAI v2.0.3   /   PAGE " counter(page) " OF " counter(pages); color: #31524b; font-size: 7.5pt; } }
* { box-sizing: border-box; }
body { color: #21322d; font: 9pt/1.29 'DejaVu Sans', sans-serif; }
h1 { color: #153d30; font-size: 20pt; line-height: 1.1; margin: 0 0 .35em; }
h2 { color: #20634a; font-size: 13pt; margin: .6em 0 .25em; break-after: avoid; }
h3 { color: #1b5a45; font-size: 10.6pt; margin: .6em 0 .25em; break-after: avoid; }
p, ul, ol { margin: .25em 0 .45em; orphans: 2; widows: 2; }
a { color: #126447; overflow-wrap: anywhere; }
li { margin-bottom: .15em; }
table { width: 100%; border-collapse: collapse; margin: .4em 0 .6em; font-size: 8.5pt; }
th, td { vertical-align: top; padding: .3em .48em; border-bottom: 1px solid #cddcd5; }
th { background: #e6f0ec; color: #173f32; text-align: left; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
table.meta { font-size: 8.6pt; margin: .2em 0 .5em; border-top: 2px solid #20634a; border-bottom: 2px solid #20634a; }
table.meta th { width: 16%; background: #eef5f1; white-space: nowrap; }
table.team { font-size: 8.6pt; margin: -.5em 0 .5em; border-bottom: 2px solid #20634a; }
table.team th { width: 16%; background: #eef5f1; text-align: left; vertical-align: middle; }
table.team td { padding: .22em .48em; }
table.team td.id { width: 14%; font-variant-numeric: tabular-nums; color: #31524b; }
code { font-size: .9em; overflow-wrap: anywhere; }
figure { margin: .35em 0 .55em; break-inside: avoid; }
img { display: block; max-width: 100%; max-height: 52mm; margin: auto; }
img.screens { max-height: 110mm; }
div.pair { display: flex; gap: 4mm; align-items: flex-start; break-inside: avoid; }
div.pair figure { flex: 1 1 0; margin: .2em 0 .4em; }
div.pair img { max-height: 50mm; }
@page { @top-left { font-family: 'DejaVu Sans', sans-serif; } @top-right { font-family: 'DejaVu Sans', sans-serif; } @bottom-right { font-family: 'DejaVu Sans', sans-serif; } }
figcaption { text-align: center; color: #4d665c; font-size: 8.2pt; margin-top: .3em; }
p.formula { break-before: avoid; text-align: center; font-size: 9.6pt; margin: .45em 0; padding: .35em; background: #f1f6f3; }
div.refs ol { font-size: 7.7pt; line-height: 1.2; padding-left: 1.6em; }
div.refs li { margin-bottom: .05em; }
"""
commit = subprocess.run(
    ["git", "rev-parse", "--short=7", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=True
).stdout.strip()
source = (DOCS / "technical-report.md").read_text()
# The submission commit is the commit being packaged; it cannot be written into its own source.
source = source.replace("{{commit}}", commit)
source = source.replace(
    "](takeover-evidence.md)",
    "](https://github.com/faresfadly1/ScholarAI/blob/main/docs/academic/takeover-evidence.md)",
)
# Figures are ordinary Markdown images with repository-relative paths (readable on GitHub too).
source = source.replace("](../../apps/api/eval/results/charts/", f"]({RESULTS.as_uri()}/")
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

