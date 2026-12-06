"""Chunking strategies compared in the final-project experiments.

* ``fixed``    — fixed-size token windows with overlap over the continuous document stream
                 (ignores structure; a window may span pages).
* ``section``  — structure-aware recursive splitting: detect headings, keep each chunk inside one
                 section, split recursively on paragraph → line → sentence boundaries, merge tiny
                 pieces, and prefix every chunk with a contextual header (document › section).
* ``semantic`` — experimental: sentence embeddings, break where adjacent-sentence similarity
                 drops below a percentile threshold (bounded by a max token size).

All strategies use the embedding model's own tokenizer so ``max_tokens`` respects the model's
512-token input limit, and every chunk records ``page_start``/``page_end`` for citations.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache

from app.genai.loaders import LoadedPage


@dataclass
class ChunkConfig:
    strategy: str = "section"
    max_tokens: int = 320
    overlap_tokens: int = 48
    min_tokens: int = 40
    contextual_header: bool = True
    semantic_percentile: float = 20.0

    def as_dict(self):
        return asdict(self)


@dataclass
class Chunk:
    text: str
    page_start: int
    page_end: int
    section: str = ""
    context_header: str = ""
    token_count: int = 0
    meta: dict = field(default_factory=dict)

    @property
    def embed_text(self) -> str:
        return f"{self.context_header}\n{self.text}" if self.context_header else self.text


@lru_cache(maxsize=4)
def get_tokenizer(model_name: str):
    from app.genai import require_ml_stack

    require_ml_stack()
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_name)


def count_tokens(tokenizer, text: str) -> int:
    return len(tokenizer(text, add_special_tokens=False)["input_ids"])


# ---------------------------------------------------------------- fixed-size token windows
def fixed_chunks(pages: list[LoadedPage], tokenizer, cfg: ChunkConfig) -> list[Chunk]:
    stream: list[tuple[int, int, int]] = []  # (page_index, char_start, char_end)
    for index, page in enumerate(pages):
        enc = tokenizer(page.text, add_special_tokens=False, return_offsets_mapping=True)
        stream.extend((index, s, e) for s, e in enc["offset_mapping"])
    step = max(1, cfg.max_tokens - cfg.overlap_tokens)
    chunks = []
    for start in range(0, len(stream), step):
        window = stream[start : start + cfg.max_tokens]
        if len(window) < cfg.min_tokens and chunks:
            break
        parts, by_page = [], {}
        for page_index, s, e in window:
            lo, hi = by_page.get(page_index, (s, e))
            by_page[page_index] = (min(lo, s), max(hi, e))
        for page_index, (s, e) in sorted(by_page.items()):
            parts.append(pages[page_index].text[s:e])
        page_numbers = [pages[i].page for i in by_page]
        chunks.append(
            Chunk(
                text="\n".join(parts).strip(),
                page_start=min(page_numbers),
                page_end=max(page_numbers),
                section=pages[min(by_page)].section,
                token_count=len(window),
            )
        )
        if start + cfg.max_tokens >= len(stream):
            break
    return chunks


# ---------------------------------------------------------------- section-aware recursive
HEADING = re.compile(
    r"^(?:"
    r"\d{1,2}(?:\.\d{1,2}){0,3}\.?\s+[A-Z][^\n]{2,90}"  # 2.5. Language of Study Programmes
    r"|[■◈►▶]\s*[^\n]{2,80}"  # ◈ Age / ■ Eligibility (GKS style)
    r"|[A-Z][A-Z0-9 &,’'()/:-]{5,80}"  # ELIGIBILITY / APPENDIX A
    r"|APPENDIX\s+[A-Z][^\n]{0,80}"
    r")$"
)


def is_heading(line: str) -> bool:
    line = line.strip()
    if not 3 <= len(line) <= 95 or line.endswith((",", ";")):
        return False
    if re.fullmatch(r"[\d\s.,/%-]+", line):
        return False
    return bool(HEADING.match(line))


def split_sections(pages: list[LoadedPage]) -> list[tuple[str, list[tuple[int, str]]]]:
    """Return [(heading, [(page, paragraph_text), ...]), ...] preserving page provenance."""
    sections: list[tuple[str, list[tuple[int, str]]]] = []
    current_heading = ""
    current: list[tuple[int, str]] = []
    for page in pages:
        if page.section:  # DOCX pseudo-pages are already sections
            if current:
                sections.append((current_heading, current))
            sections.append((page.section, [(page.page, page.text)]))
            current_heading, current = page.section, []
            continue
        buffer: list[str] = []
        for line in page.text.splitlines():
            if is_heading(line):
                if buffer:
                    current.append((page.page, "\n".join(buffer)))
                    buffer = []
                if current:
                    sections.append((current_heading, current))
                current_heading, current = line.strip(" ■◈►▶"), []
            else:
                buffer.append(line)
        if buffer:
            current.append((page.page, "\n".join(buffer)))
    if current:
        sections.append((current_heading, current))
    return sections


SEPARATORS = ["\n\n", "\n", ". ", "; ", " "]


def recursive_split(text: str, tokenizer, max_tokens: int, level: int = 0) -> list[str]:
    if count_tokens(tokenizer, text) <= max_tokens or level >= len(SEPARATORS):
        return [text]
    sep = SEPARATORS[level]
    pieces = [p for p in text.split(sep) if p.strip()]
    if len(pieces) == 1:
        return recursive_split(text, tokenizer, max_tokens, level + 1)
    out, current = [], ""
    for piece in pieces:
        candidate = f"{current}{sep}{piece}" if current else piece
        if count_tokens(tokenizer, candidate) <= max_tokens:
            current = candidate
            continue
        if current:
            out.append(current)
        if count_tokens(tokenizer, piece) > max_tokens:
            out.extend(recursive_split(piece, tokenizer, max_tokens, level + 1))
            current = ""
        else:
            current = piece
    if current:
        out.append(current)
    return out


def section_chunks(
    pages: list[LoadedPage], tokenizer, cfg: ChunkConfig, doc_title: str = ""
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, paragraphs in split_sections(pages):
        units: list[tuple[int, str]] = []
        for page_no, para in paragraphs:
            for piece in recursive_split(para, tokenizer, cfg.max_tokens):
                units.append((page_no, piece.strip()))
        # Greedily pack units (never crossing the section boundary) up to max_tokens.
        packed: list[tuple[list[int], str]] = []
        for page_no, text in units:
            if not text:
                continue
            if packed:
                pages_so_far, prev = packed[-1]
                candidate = prev + "\n" + text
                if count_tokens(tokenizer, candidate) <= cfg.max_tokens:
                    packed[-1] = (pages_so_far + [page_no], candidate)
                    continue
            packed.append(([page_no], text))
        # Merge undersized trailing pieces into their predecessor within the section.
        merged: list[tuple[list[int], str]] = []
        for page_list, text in packed:
            if merged and count_tokens(tokenizer, text) < cfg.min_tokens:
                prev_pages, prev = merged[-1]
                merged[-1] = (prev_pages + page_list, prev + "\n" + text)
            else:
                merged.append((page_list, text))
        header = " › ".join(x for x in [doc_title, heading] if x) if cfg.contextual_header else ""
        for page_list, text in merged:
            chunks.append(
                Chunk(
                    text=text,
                    page_start=min(page_list),
                    page_end=max(page_list),
                    section=heading[:300],
                    context_header=header,
                    token_count=count_tokens(tokenizer, text),
                )
            )
    return [c for c in chunks if c.token_count >= 8]


# ---------------------------------------------------------------- semantic (experimental)
SENTENCE = re.compile(r"(?<=[.!?:])\s+|\n+")


def semantic_chunks(
    pages: list[LoadedPage], tokenizer, cfg: ChunkConfig, embedder, doc_title: str = ""
) -> list[Chunk]:
    import numpy as np

    sentences: list[tuple[int, str]] = [
        (p.page, s.strip()) for p in pages for s in SENTENCE.split(p.text) if len(s.strip()) > 3
    ]
    if not sentences:
        return []
    vectors = np.asarray(embedder.embed_passages([s for _, s in sentences]))
    sims = (vectors[:-1] * vectors[1:]).sum(axis=1) if len(vectors) > 1 else np.array([])
    threshold = float(np.percentile(sims, cfg.semantic_percentile)) if len(sims) else 0.0
    chunks, current, current_pages = [], [], []
    for i, (page_no, sentence) in enumerate(sentences):
        candidate = " ".join(current + [sentence])
        breakpoint_here = i > 0 and sims[i - 1] < threshold
        too_long = count_tokens(tokenizer, candidate) > cfg.max_tokens
        if current and (too_long or (breakpoint_here and len(current) >= 2)):
            text = " ".join(current)
            chunks.append(
                Chunk(
                    text=text,
                    page_start=min(current_pages),
                    page_end=max(current_pages),
                    context_header=doc_title if cfg.contextual_header else "",
                    token_count=count_tokens(tokenizer, text),
                )
            )
            current, current_pages = [], []
        current.append(sentence)
        current_pages.append(page_no)
    if current:
        text = " ".join(current)
        chunks.append(
            Chunk(
                text=text,
                page_start=min(current_pages),
                page_end=max(current_pages),
                context_header=doc_title if cfg.contextual_header else "",
                token_count=count_tokens(tokenizer, text),
            )
        )
    return chunks


STRATEGIES = {
    "fixed": ChunkConfig(
        strategy="fixed", max_tokens=256, overlap_tokens=48, min_tokens=24, contextual_header=False
    ),
    "section": ChunkConfig(
        strategy="section", max_tokens=320, overlap_tokens=0, min_tokens=40, contextual_header=True
    ),
    "semantic": ChunkConfig(
        strategy="semantic",
        max_tokens=320,
        overlap_tokens=0,
        contextual_header=True,
        semantic_percentile=20.0,
    ),
}


def chunk_document(pages, tokenizer, cfg: ChunkConfig, doc_title="", embedder=None):
    usable = [p for p in pages if p.text.strip()]
    if cfg.strategy == "fixed":
        return fixed_chunks(usable, tokenizer, cfg)
    if cfg.strategy == "section":
        return section_chunks(usable, tokenizer, cfg, doc_title)
    if cfg.strategy == "semantic":
        if embedder is None:
            raise ValueError("Semantic chunking needs an embedder")
        return semantic_chunks(usable, tokenizer, cfg, embedder, doc_title)
    raise ValueError(f"Unknown chunking strategy {cfg.strategy}")
