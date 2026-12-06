"""Document loading and cleaning for the public scholarship knowledge base.

PDFs keep their physical page numbers (used for citations). DOCX files have no reliable pages,
so they are split at heading paragraphs into numbered *sections*; ``page`` then holds the
section number and ``section`` its heading, and citations say "section" instead of "page".
"""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass, field

import pymupdf
from docx import Document as Docx

MIN_MEANINGFUL_CHARS = 200


@dataclass
class LoadedPage:
    page: int
    text: str
    section: str = ""
    meaningful: bool = True


@dataclass
class LoadedDocument:
    pages: list[LoadedPage]
    paginated: bool
    meta: dict = field(default_factory=dict)

    @property
    def meaningful_pages(self) -> int:
        return sum(p.meaningful for p in self.pages)


def clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace(" ", " ").replace("", "-")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # de-hyphenate line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d{1,3}(?:\s*/\s*\d{1,3})?$", re.I)


def strip_repeated_lines(pages: list[str]) -> list[str]:
    """Remove running headers/footers: short lines repeated on more than 40% of pages."""
    if len(pages) < 4:
        return pages
    counts = Counter(
        line.strip()
        for text in pages
        for line in set(text.splitlines())
        if 0 < len(line.strip()) <= 80
    )
    threshold = max(3, int(len(pages) * 0.4))
    repeated = {line for line, n in counts.items() if n >= threshold}
    cleaned = []
    for text in pages:
        lines = [
            line
            for line in text.splitlines()
            if line.strip() not in repeated and not PAGE_NUMBER.match(line.strip())
        ]
        cleaned.append("\n".join(lines))
    return cleaned


def load_pdf(data: bytes) -> LoadedDocument:
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported")
        raw = []
        for page in pdf:
            text = page.get_text("text")  # content order keeps table cells together
            if len(text.strip()) < 25:
                # Scanned page: OCR fallback (requires the tesseract binary).
                import pytesseract
                from PIL import Image

                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
                text = pytesseract.image_to_string(
                    Image.open(io.BytesIO(pix.tobytes("png"))), timeout=60
                )
            raw.append(text)
        meta = {k: v for k, v in (pdf.metadata or {}).items() if v}
    texts = [clean_text(t) for t in strip_repeated_lines(raw)]
    pages = [
        LoadedPage(page=i + 1, text=t, meaningful=len(t) >= MIN_MEANINGFUL_CHARS)
        for i, t in enumerate(texts)
    ]
    return LoadedDocument(pages=pages, paginated=True, meta=meta)


HEADING_STYLE = re.compile(r"heading|title", re.I)


def load_docx(data: bytes) -> LoadedDocument:
    doc = Docx(io.BytesIO(data))
    sections: list[tuple[str, list[str]]] = [("Front matter", [])]
    body = doc.element.body
    # Walk paragraphs and tables in document order so table content stays in its section.
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style = para.style.name if para.style is not None else ""
            is_heading = bool(HEADING_STYLE.search(style)) or bool(
                re.match(r"^\d{1,2}\.\s+[A-Z][A-Z &/’'-]{3,}$", text)
            )
            if is_heading and len(text) < 120:
                sections.append((text, []))
            else:
                sections[-1][1].append(text)
        elif tag == "tbl":
            table = Table(child, doc)
            for row in table.rows:
                cells = list(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip()))
                if cells:
                    sections[-1][1].append(" | ".join(cells))
    pages = []
    for heading, lines in sections:
        text = clean_text(heading + "\n" + "\n".join(lines))
        if len(text) < 40:
            continue
        pages.append(
            LoadedPage(
                page=len(pages) + 1,
                text=text,
                section=heading[:300],
                meaningful=len(text) >= MIN_MEANINGFUL_CHARS,
            )
        )
    return LoadedDocument(pages=pages, paginated=False)


def load_document(data: bytes, filename: str) -> LoadedDocument:
    lower = filename.lower()
    if lower.endswith(".pdf") or data.startswith(b"%PDF-"):
        return load_pdf(data)
    if lower.endswith(".docx"):
        return load_docx(data)
    raise ValueError(f"Unsupported knowledge-base format: {filename}")


def page_fingerprint(text: str) -> str:
    """Normalised fingerprint used for near-duplicate page detection across documents."""
    import hashlib

    norm = re.sub(r"\W+", " ", text.lower()).strip()
    return hashlib.sha1(norm.encode()).hexdigest()
