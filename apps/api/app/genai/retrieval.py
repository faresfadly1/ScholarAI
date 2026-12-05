"""Dense (pgvector), sparse (BM25) and hybrid (Reciprocal Rank Fusion) retrieval."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

from pgvector.sqlalchemy import Vector
from sqlalchemy import select, type_coerce

from app.genai.embeddings import get_embedder
from app.genai.sparse import get_bm25
from app.models.knowledge import KB_EMBEDDING_DIMENSIONS, KbChunk, KbDocument


@dataclass
class Filters:
    programs: list[str] | None = None
    source_keys: list[str] | None = None
    current_only: bool = False


@dataclass
class Candidate:
    chunk_id: str
    text: str
    context_header: str
    page_start: int
    page_end: int
    section: str
    document_id: str
    source_key: str
    title: str
    institution: str
    source_url: str
    version_label: str
    paginated: bool
    is_current: bool
    scores: dict = field(default_factory=dict)
    ranks: dict = field(default_factory=dict)

    def citation(self) -> str:
        unit = "p." if self.paginated else "section"
        pages = (
            f"{self.page_start}"
            if self.page_start == self.page_end
            else f"{self.page_start}–{self.page_end}"
        )
        return f"{self.title}, {unit} {pages}"

    def as_dict(self, max_chars: int | None = None):
        data = asdict(self)
        if max_chars:
            data["text"] = data["text"][:max_chars]
        data["citation"] = self.citation()
        return data


def _filtered(query, filters: Filters | None):
    if not filters:
        return query
    if filters.programs:
        query = query.where(KbDocument.program.in_(filters.programs))
    if filters.source_keys:
        query = query.where(KbDocument.source_key.in_(filters.source_keys))
    if filters.current_only:
        query = query.where(KbDocument.is_current.is_(True))
    return query


def _to_candidate(chunk: KbChunk, doc: KbDocument) -> Candidate:
    return Candidate(
        chunk_id=chunk.id,
        text=chunk.text,
        context_header=chunk.context_header,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        section=chunk.section,
        document_id=doc.id,
        source_key=doc.source_key,
        title=doc.title,
        institution=doc.institution,
        source_url=doc.source_url,
        version_label=doc.version_label,
        paginated=bool(doc.meta.get("paginated", True)),
        is_current=doc.is_current,
    )


def dense_search(db, query: str, strategy: str, model: str, k: int, filters=None):
    vector = get_embedder(model).embed_query(query)
    base = (
        select(KbChunk, KbDocument)
        .join(KbDocument, KbDocument.id == KbChunk.document_id)
        .where(KbChunk.strategy == strategy, KbChunk.embedding_model == model)
    )
    base = _filtered(base, filters)
    if db.bind.dialect.name == "postgresql":
        distance = type_coerce(KbChunk.embedding, Vector(KB_EMBEDDING_DIMENSIONS)).cosine_distance(
            vector
        )
        rows = db.execute(base.add_columns(distance.label("d")).order_by(distance).limit(k)).all()
        scored = [(chunk, doc, 1 - float(d)) for chunk, doc, d in rows]
    else:  # SQLite test/dev fallback: exact cosine in Python (vectors are normalised)
        rows = db.execute(base).all()
        scored = sorted(
            ((c, d, sum(a * b for a, b in zip(c.embedding, vector))) for c, d in rows),
            key=lambda x: -x[2],
        )[:k]
    out = []
    for rank, (chunk, doc, score) in enumerate(scored, 1):
        cand = _to_candidate(chunk, doc)
        cand.scores["dense"] = round(score, 4)
        cand.ranks["dense"] = rank
        out.append(cand)
    return out


def _allowed_ids(db, strategy, model, filters):
    if not filters or not (filters.programs or filters.source_keys or filters.current_only):
        return None
    query = (
        select(KbChunk.id)
        .join(KbDocument, KbDocument.id == KbChunk.document_id)
        .where(KbChunk.strategy == strategy, KbChunk.embedding_model == model)
    )
    return set(db.scalars(_filtered(query, filters)))


def sparse_search(db, query: str, strategy: str, model: str, k: int, filters=None):
    index = get_bm25(db, strategy, model)
    hits = index.search(query, k=k, allowed=_allowed_ids(db, strategy, model, filters))
    if not hits:
        return []
    rows = {
        c.id: (c, d)
        for c, d in db.execute(
            select(KbChunk, KbDocument)
            .join(KbDocument, KbDocument.id == KbChunk.document_id)
            .where(KbChunk.id.in_([h[0] for h in hits]))
        ).all()
    }
    out = []
    for rank, (chunk_id, score) in enumerate(hits, 1):
        chunk, doc = rows[chunk_id]
        cand = _to_candidate(chunk, doc)
        cand.scores["bm25"] = round(score, 4)
        cand.ranks["bm25"] = rank
        out.append(cand)
    return out


def rrf_fuse(result_lists: dict[str, list[Candidate]], k: int, rrf_k: int = 60):
    """Reciprocal Rank Fusion: score(d) = Σ_lists 1 / (rrf_k + rank_list(d))."""
    merged: dict[str, Candidate] = {}
    for name, results in result_lists.items():
        for rank, cand in enumerate(results, 1):
            if cand.chunk_id not in merged:
                merged[cand.chunk_id] = replace(
                    cand, scores=dict(cand.scores), ranks=dict(cand.ranks)
                )
            target = merged[cand.chunk_id]
            for key, value in cand.scores.items():
                target.scores[key] = max(target.scores.get(key, value), value)
            for key, value in cand.ranks.items():
                target.ranks[key] = min(target.ranks.get(key, value), value)
            target.scores["rrf"] = target.scores.get("rrf", 0.0) + 1.0 / (rrf_k + rank)
    fused = sorted(merged.values(), key=lambda c: -c.scores["rrf"])[:k]
    for rank, cand in enumerate(fused, 1):
        cand.scores["rrf"] = round(cand.scores["rrf"], 5)
        cand.ranks["hybrid"] = rank
    return fused


def hybrid_search(db, queries: list[str], strategy: str, model: str, k: int, filters=None):
    """Dense + BM25 for every query variant (multi-query), fused with RRF."""
    lists: dict[str, list[Candidate]] = {}
    per_query = {}
    for i, q in enumerate(queries):
        dense = dense_search(db, q, strategy, model, k, filters)
        sparse = sparse_search(db, q, strategy, model, k, filters)
        lists[f"dense_{i}"] = dense
        lists[f"bm25_{i}"] = sparse
        per_query[q] = {"dense": dense, "sparse": sparse}
    return rrf_fuse(lists, k), per_query
