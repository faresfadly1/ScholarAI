import io
import re
import zipfile

import fitz
import pytesseract
from docx import Document as Docx
from PIL import Image

from app.schemas.contracts import DocumentExtractionSchema, ExtractedFact

TYPES = [
    "CV",
    "Transcript",
    "Diploma",
    "Enrollment certificate",
    "Graduation certificate",
    "TOEFL certificate",
    "IELTS certificate",
    "GRE certificate",
    "GMAT certificate",
    "Recommendation letter",
    "Statement of Purpose",
    "Research paper",
    "Passport",
    "Scholarship guide",
    "Other",
]
Image.MAX_IMAGE_PIXELS = 25000000


def detect_mime(data: bytes):
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > 50000000 or len(z.infolist()) > 2000:
                    raise ValueError("Document archive exceeds safe extraction limits")
                if "word/document.xml" in z.namelist() and not any(
                    "vbaProject" in n for n in z.namelist()
                ):
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        except zipfile.BadZipFile:
            pass
    raise ValueError("Only valid PDF, DOCX, PNG and JPG files are supported")


def column_text(page):
    """Reading order for a two-column CV: the main column (with the header) first, then the
    narrow sidebar. Returns None when the page is not a two-column layout."""
    width = page.rect.width
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"]).strip()
            if text:
                lines.append((line["bbox"], text))
    if len(lines) < 12:
        return None
    left = [ln for ln in lines if ln[0][2] <= 0.36 * width]
    right = [ln for ln in lines if ln[0][0] >= 0.30 * width and ln[0][2] > 0.36 * width]
    spanning = [ln for ln in lines if ln not in left and ln not in right]
    if len(left) < 5 or len(right) < 5 or len(spanning) > 0.1 * len(lines):
        return None
    left_width = max(b[2] for b, _ in left) - min(b[0] for b, _ in left)
    right_width = max(b[2] for b, _ in right) - min(b[0] for b, _ in right)
    main, sidebar = (
        (right + spanning, left) if right_width >= left_width else (left + spanning, right)
    )

    def ordered(group):
        rows = []
        for bbox, text in sorted(group, key=lambda ln: (round(ln[0][1]), ln[0][0])):
            if rows and abs(rows[-1][0] - bbox[1]) <= 3:
                rows[-1][1].append(text)
            else:
                rows.append([bbox[1], [text]])
        return "\n".join(" ".join(parts) for _, parts in rows)

    # Europass and similar CVs keep the headings and dates in the narrow column, next to the text
    # they belong to. There the page is read row by row.
    from app.parsers.cv import heading, only_dates

    def labels(group):
        return sum(
            only_dates(text) or heading(text) in {"education", "experience"} for _, text in group
        )

    if labels(sidebar) >= 3 and labels(sidebar) > 2 * labels(main):
        rows = sorted(lines, key=lambda ln: (round(ln[0][1] / 4), ln[0][0]))
        return "\n".join(text for _, text in rows)
    return ordered(main) + "\n" + ordered(sidebar)


def cv_docx_lines(document):
    """A CV in Word, in reading order. Many use a table with the label in the first column."""
    from app.parsers.cv import heading

    for item in document.iter_inner_content():
        if not hasattr(item, "rows"):
            yield item.text
            continue
        for row in item.rows:
            cells = []
            for cell in row.cells:  # a merged cell is returned once per column
                value = cell.text.strip()
                if value and value not in cells:
                    cells.append(value)
            if len(cells) == 2 and "\n" not in cells[0] and heading(cells[0]):
                yield from cells
            elif len(cells) == 2 and len(cells[0]) <= 30 and "\n" not in cells[0]:
                yield f"{cells[0].rstrip(':')}: {cells[1]}"
            elif cells:
                yield from cells if any("\n" in c for c in cells) else [" | ".join(cells)]


def parse_pages(data, mime, columns=False):
    pages = []
    if mime == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.is_encrypted or len(pdf) > 100:
                raise ValueError("PDF must be unencrypted and at most 100 pages")
            for i, page in enumerate(pdf):
                text = (column_text(page) if columns else None) or page.get_text()
                if len(text.strip()) < 25:
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
                    text = pytesseract.image_to_string(
                        Image.open(io.BytesIO(pix.tobytes("png"))), timeout=30
                    )
                pages.append({"page": i + 1, "text": normalize(text)})
    elif "wordprocessingml" in mime:
        document = Docx(io.BytesIO(data))
        if columns:
            text = "\n".join(cv_docx_lines(document))
        else:
            text = "\n".join(p.text for p in document.paragraphs)
            for table in document.tables:
                text += "\n" + "\n".join(
                    " | ".join(c.text for c in row.cells) for row in table.rows
                )
        # DOCX layout is not paginated reliably; page 1 denotes the extracted text section.
        pages = [{"page": 1, "text": normalize(text)}]
    else:
        with Image.open(io.BytesIO(data)) as image:
            text = pytesseract.image_to_string(image, timeout=30)
        pages = [{"page": 1, "text": normalize(text)}]
    if not any(p["text"].strip() for p in pages):
        raise ValueError("No readable text found. Upload a clearer file.")
    if sum(len(p["text"]) for p in pages) > 500000:
        raise ValueError("Extracted text exceeds processing limit")
    return pages


def normalize(text):
    return re.sub(r"[ \t]+", " ", text.replace("\x00", "")).strip()


DEGREE = (
    r"(?<![A-Za-z])(Bachelor(?:'s)?(?: of (?:Science|Engineering|Arts))?"
    r"|B\.\s?Sc\.?|BSc|B\.\s?Eng\.?|BEng|B\.S\.|B\.A\.)(?![A-Za-z])"
)
PATTERNS = {
    "gpa": r"(?:(?:cumulative\s+)?C?GPA|grade point average|not ortalamas[ıi]|\bG?ANO)\s*[:=|]?\s*"
    r"(\d+(?:[.,]\d+)?)\s*(?:/|out of)\s*(\d+(?:[.,]\d+)?)",
    "toefl": r"(?:TOEFL(?:\s+iBT)?(?:\s+Total)?\s*(?:Score)?|Total\s+Score)\s*[:=]?\s*(\d{2,3})",
    "ielts": r"(?:IELTS(?:\s+Academic)?(?:\s+Overall)?(?:\s+Band)?(?:\s+Score)?|Overall Band Score)\s*[:=]?\s*(\d(?:\.\d)?)",
    "graduation_date": r"(?:Expected\s+)?Graduation(?:\s+Date)?\s*:\s*(\d{4}-\d{2}-\d{2})",
    "test_date": r"Test Date\s*:\s*(\d{4}-\d{2}-\d{2})",
    "field_of_study": r"(?:Major|Field of Study|"
    + DEGREE
    + r"(?:\s*\(Hons\))?\s+in)\b\s*:?\s*([^\n]+)",
    "degree": DEGREE,
}
# A self-reported score in a CV names its test explicitly; a bare "Total Score" is not enough.
CV_LANGUAGE = {
    "toefl": r"TOEFL(?:\s+iBT)?(?:\s+Total)?(?:\s+Score)?\s*[:=(|–-]?\s*(\d{2,3})",
    "ielts": r"IELTS(?:\s+Academic)?\s*[:=(|–-]?\s*(?:Overall)?(?:\s+Band)?(?:\s+Score)?\s*[:=(|–-]?\s*(\d(?:\.\d)?)",
}
LANGUAGE_DOCUMENTS = {"toefl": "TOEFL certificate", "ielts": "IELTS certificate"}


def clean_field(value):
    """Keep the field name only: drop the institution, dates and anything after a separator."""
    value = re.split(r"\s*(?:[,;|(–—]|\s-\s|\bat\b|\bfrom\b|\d{4})", value, maxsplit=1)[0]
    return value.strip(" .:-")


SKILLS = [
    "Python",
    "Machine Learning",
    "Deep Learning",
    "Computer Vision",
    "PyTorch",
    "TensorFlow",
    "Scikit-learn",
    "Pandas",
    "Docker",
    "Kubernetes",
    "SQL",
    "Java",
    "C++",
    "Cybersecurity",
    "AWS",
    "Azure",
]


def extract_facts(pages, document_type, today=None):
    from app.parsers.cv import PLANNED_TEST, cv_facts

    facts = []
    extras = {}
    if document_type == "CV":
        cv, extras = cv_facts(pages, today)
        facts.extend(cv)
    for page in pages:
        for key, pattern in PATTERNS.items():
            if key in LANGUAGE_DOCUMENTS and document_type != LANGUAGE_DOCUMENTS[key]:
                if document_type != "CV":
                    continue
                pattern = CV_LANGUAGE[key]
            for match in re.finditer(pattern, page["text"], re.I):
                if document_type == "CV" and key in LANGUAGE_DOCUMENTS:
                    start = page["text"].rfind("\n", 0, match.start()) + 1
                    if PLANNED_TEST.search(page["text"][start : match.start()]):
                        continue
                value = match.group(match.lastindex or 1)
                if key in {"gpa", "toefl", "ielts"}:
                    value = float(match.group(1).replace(",", "."))
                elif key == "degree":
                    # Every bachelor spelling is one level; the snippet keeps the original wording.
                    value = "Bachelor"
                elif key == "field_of_study":
                    value = clean_field(value)
                    if not value:
                        continue
                else:
                    value = value.strip()
                if (
                    key == "toefl"
                    and not 0 <= value <= 120
                    or key == "ielts"
                    and not 0 <= value <= 9
                ):
                    continue
                facts.append(
                    ExtractedFact(
                        key=key,
                        value=value,
                        page=page["page"],
                        snippet=match.group(0),
                        confidence=0.96,
                    )
                )
                if key == "gpa":
                    facts.append(
                        ExtractedFact(
                            key="gpa_scale",
                            value=float(match.group(2).replace(",", ".")),
                            page=page["page"],
                            snippet=match.group(0),
                            confidence=0.96,
                        )
                    )
        skills = [
            skill
            for skill in SKILLS
            if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", page["text"], re.I)
        ]
        for key, values in [
            ("skills", skills),
            (
                "research",
                [
                    line
                    for line in page["text"].splitlines()
                    if re.search(r"research|thesis|graduation project|publication", line, re.I)
                ],
            ),
            (
                "experience",
                []
                if document_type == "CV"  # section-aware CV parsing records experience entries
                else [
                    line
                    for line in page["text"].splitlines()
                    if re.search(r"internship|intern at|employed|work experience", line, re.I)
                ],
            ),
        ]:
            for value in values:
                snippet = next(
                    (line for line in page["text"].splitlines() if value.lower() in line.lower()),
                    value,
                )
                facts.append(
                    ExtractedFact(
                        key=key, value=value, page=page["page"], snippet=snippet, confidence=0.9
                    )
                )
    return DocumentExtractionSchema(
        facts=facts,
        skills=[str(f.value) for f in facts if f.key == "skills"],
        education=[
            {"field": f.value, "source_page": f.page} for f in facts if f.key == "field_of_study"
        ],
        research=[str(f.value) for f in facts if f.key == "research"],
        experience=[str(f.value) for f in facts if f.key == "experience"],
        projects=extras.get("projects", []),
        certifications=extras.get("certifications", []),
    )
