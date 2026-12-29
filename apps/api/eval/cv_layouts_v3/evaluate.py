"""CV reading on layouts the parser was not written for: python -m eval.cv_layouts_v3.evaluate dev|unseen

Every CV is turned into a real file (PDF or DOCX) and goes through the same parsing as an upload.
"""

import io
import json
import sys
from datetime import date
from pathlib import Path

import fitz
from docx import Document

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.parsers.documents import extract_facts, parse_pages  # noqa: E402
from app.parsers.requirements import extract_source  # noqa: E402
from app.scoring.engine import analyze  # noqa: E402

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
OPEN = {"MISSING_EVIDENCE", "UNCERTAIN", "MANUAL_REVIEW"}
WEIGHTS = {"academic": 25, "research": 20, "technical": 20, "language": 15, "experience": 10, "documents": 10}  # fmt: skip


def build(cv):
    if cv["layout"] == "pdf-two-column":
        pdf = fitz.open()
        page = pdf.new_page()
        for x, key in ((40, "left"), (230, "right")):
            for i, line in enumerate(cv["parts"][key]):
                page.insert_text(
                    (x, 60 + i * 26), line, fontsize=10, fontname="body", fontfile=FONT
                )
        return pdf.tobytes(), "application/pdf"
    doc = Document()
    if cv["layout"] == "docx-table":
        table = doc.add_table(rows=0, cols=2)
        for a, b in cv["parts"]:
            cells = table.add_row().cells
            cells[0].text, cells[1].text = a, b
    else:
        for line in cv["parts"][0].splitlines():
            doc.add_paragraph(line)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue(), DOCX


def same(expected, got):
    if isinstance(expected, int | float):
        try:
            return abs(float(got) - expected) < 0.01
        except (TypeError, ValueError):
            return False
    return str(got).strip().lower() == str(expected).strip().lower()


def third_party(which, folder):
    """Real files made by others: python -m eval.cv_layouts_v3.evaluate third_party|third_party_2 <folder>"""
    data = json.loads((HERE / "third_party.json").read_text())
    n = {"facts": 0, "facts_ok": 0, "absent": 0, "invented": 0}
    problems = []
    for cv in (c for c in data["cvs"] if c["set"] == which):
        content = (Path(folder) / f"{cv['id']}.pdf").read_bytes()
        pages = parse_pages(content, "application/pdf", columns=True)
        found = {}
        for f in extract_facts(pages, "CV", today=date.fromisoformat(data["as_of"])).facts:
            found.setdefault(f.key, []).append(f.value)
        for key, expected in cv["facts"].items():
            good = any(same(expected, v) for v in found.get(key, []))
            n["facts"] += 1
            n["facts_ok"] += good
            if not good:
                problems.append(f"{cv['id']} {key}: expected {expected!r}, got {found.get(key)}")
        for key in cv["absent"]:
            n["absent"] += 1
            if key in found:
                n["invented"] += 1
                problems.append(f"{cv['id']} INVENTED {key}: {found[key]}")
    return n, problems


def run(which):
    data = json.loads((HERE / "cases.json").read_text())
    today = date.fromisoformat(data["as_of"])
    criteria = [
        {**c.model_dump(mode="json"), "id": str(i)}
        for i, c in enumerate(extract_source(data["requirements"])["criteria"])
    ]
    n = dict(facts=0, facts_ok=0, first_ok=0, absent=0, invented=0, decisions=0, decided_ok=0, wrongly_failed=0, wrongly_met=0)  # fmt: skip
    problems = []
    for cv in (c for c in data["cvs"] if c["set"] == which):
        content, mime = build(cv)
        pages = parse_pages(content, mime, columns=True)
        found = {}
        for f in extract_facts(pages, "CV", today=today).facts:
            found.setdefault(f.key, []).append(
                {"value": f.value, "confidence": f.confidence, "snippet": f.snippet, "source": "cv"}
            )
        for key, expected in cv["facts"].items():
            values = [x["value"] for x in found.get(key, [])]
            n["facts"] += 1
            good = any(same(expected, v) for v in values)
            n["facts_ok"] += good
            n["first_ok"] += bool(values) and same(expected, values[0])
            if not good:
                problems.append(f"{cv['id']} {key}: expected {expected!r}, got {values}")
        for key in cv["absent"]:
            n["absent"] += 1
            if key in found:
                n["invented"] += 1
                problems.append(f"{cv['id']} INVENTED {key}: {[x['value'] for x in found[key]]}")
        found["CV"] = [{"value": "cv", "source": "cv", "confidence": 1, "snippet": "cv"}]
        result = analyze({"requirements": criteria, "facts": found, "weights": WEIGHTS,
                          "as_of": data["as_of"], "scholarship": {"deadline": None}})  # fmt: skip
        got = {e["criterion"]["key"]: e["status"] for e in result["evaluations"]}
        for key, expected in cv["decisions"].items():
            status = next((v for k, v in got.items() if key in k), "NOT_EXTRACTED")
            shown = "OPEN" if status in OPEN else status
            n["decisions"] += 1
            n["decided_ok"] += shown == expected
            n["wrongly_failed"] += shown == "NOT_SATISFIED" and expected != "NOT_SATISFIED"
            n["wrongly_met"] += shown == "SATISFIED" and expected != "SATISFIED"
            if shown != expected:
                problems.append(f"{cv['id']} decision {key}: expected {expected}, got {status}")
    return n, problems


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "dev"
    counts, wrong = third_party(which, sys.argv[2]) if which.startswith("third") else run(which)
    print("\n".join(wrong))
    print(json.dumps(counts))
