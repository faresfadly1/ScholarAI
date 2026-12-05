"""Knowledge-base ingestion: fetch → verify → load → clean → dedupe → chunk → embed → index.

Usage (from apps/api):
    uv run python -m app.genai.ingest --fetch            # download missing official files
    uv run python -m app.genai.ingest                    # index default strategy + model
    uv run python -m app.genai.ingest --strategy fixed --strategy section --model BAAI/bge-small-en-v1.5

Indexing is incremental: a (document sha256, strategy, embedding model) combination that is
already indexed is skipped, and changing the embedding model creates a separate index instead of
mixing incompatible vectors.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import time
from datetime import date
from pathlib import Path

import httpx
import yaml
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.db.session import SessionLocal
from app.genai.chunking import STRATEGIES, chunk_document, get_tokenizer
from app.genai.embeddings import get_embedder
from app.genai.loaders import load_document, page_fingerprint
from app.models.knowledge import KbChunk, KbDocument, KbPage

logger = logging.getLogger("scholarai.ingest")
API_ROOT = Path(__file__).resolve().parents[2]


def manifest() -> dict:
    return yaml.safe_load((API_ROOT / settings.kb_manifest).read_text())


def raw_path(entry) -> Path:
    return API_ROOT / settings.kb_raw_dir / entry["file"]


def fetch_missing(timeout: float = 120) -> list[str]:
    fetched = []
    folder = API_ROOT / settings.kb_raw_dir
    folder.mkdir(parents=True, exist_ok=True)
    for entry in manifest()["documents"]:
        path = raw_path(entry)
        if path.exists():
            continue
        response = httpx.get(
            entry["url"],
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "ScholarAI-academic-corpus/1.0"},
        )
        response.raise_for_status()
        digest = hashlib.sha256(response.content).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(
                f"{entry['key']}: checksum mismatch — the publisher changed the file. "
                "Review the new version before updating sources.yaml."
            )
        path.write_bytes(response.content)
        fetched.append(entry["key"])
    return fetched


def upsert_documents(db) -> list[KbDocument]:
    data = manifest()
    retrieved = data.get("retrieved_at") or date.today()
    superseded = {e.get("superseded_by") and e["key"] for e in data["documents"]}
    seen_fingerprints: dict[str, str] = {}
    docs = []
    for entry in data["documents"]:
        path = raw_path(entry)
        if not path.exists():
            raise FileNotFoundError(f"{path} missing — run with --fetch")
        blob = path.read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"{entry['key']}: local file does not match pinned checksum")
        doc = db.scalar(select(KbDocument).where(KbDocument.sha256 == digest))
        if doc is None:
            # A new version of the same source key replaces older rows (version management).
            for old in db.scalars(select(KbDocument).where(KbDocument.source_key == entry["key"])):
                db.delete(old)
            loaded = load_document(blob, entry["file"])
            doc = KbDocument(
                source_key=entry["key"],
                title=entry["title"],
                institution=entry["institution"],
                program=entry["program"],
                source_url=entry["url"],
                publication_date=str(entry.get("publication_date") or ""),
                retrieved_at=retrieved,
                version_label=entry["version"],
                doc_format=path.suffix.lstrip(".").lower(),
                sha256=digest,
                page_count=len(loaded.pages),
                meaningful_pages=loaded.meaningful_pages,
                is_current=entry["key"] not in superseded,
                supersedes_key=None,
                license_note=entry.get("license_note", ""),
                meta={"paginated": loaded.paginated, "pdf_metadata": loaded.meta},
            )
            db.add(doc)
            db.flush()
            for page in loaded.pages:
                fp = page_fingerprint(page.text)
                duplicate_of = seen_fingerprints.get(fp)
                seen_fingerprints.setdefault(fp, doc.source_key)
                db.add(
                    KbPage(
                        document_id=doc.id,
                        page=page.page,
                        section=page.section,
                        text=page.text,
                        char_count=len(page.text),
                        is_meaningful=page.meaningful and duplicate_of is None,
                    )
                )
        else:
            doc.is_current = entry["key"] not in superseded
            doc.title, doc.source_url = entry["title"], entry["url"]
            for page in db.scalars(select(KbPage).where(KbPage.document_id == doc.id)):
                seen_fingerprints.setdefault(page_fingerprint(page.text), doc.source_key)
        if entry.get("superseded_by"):
            doc.meta = {**doc.meta, "superseded_by": entry["superseded_by"]}
        docs.append(doc)
    db.commit()
    return docs


def index_documents(db, strategy: str, model_name: str, force: bool = False) -> dict:
    from app.genai.loaders import LoadedPage

    cfg = STRATEGIES[strategy]
    embedder = get_embedder(model_name)
    tokenizer = get_tokenizer(model_name)
    stats = {"strategy": strategy, "model": model_name, "documents": 0, "chunks": 0}
    started = time.perf_counter()
    for doc in db.scalars(select(KbDocument).order_by(KbDocument.source_key)):
        existing = db.scalar(
            select(func.count())
            .select_from(KbChunk)
            .where(
                KbChunk.document_id == doc.id,
                KbChunk.strategy == strategy,
                KbChunk.embedding_model == model_name,
            )
        )
        if existing and not force:
            continue
        db.execute(
            delete(KbChunk).where(
                KbChunk.document_id == doc.id,
                KbChunk.strategy == strategy,
                KbChunk.embedding_model == model_name,
            )
        )
        pages = [
            LoadedPage(page=p.page, text=p.text, section=p.section)
            for p in db.scalars(
                select(KbPage)
                .where(KbPage.document_id == doc.id, KbPage.is_meaningful.is_(True))
                .order_by(KbPage.page)
            )
        ]
        chunks = chunk_document(pages, tokenizer, cfg, doc_title=doc.title, embedder=embedder)
        vectors = embedder.embed_passages([c.embed_text for c in chunks])
        for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
            db.add(
                KbChunk(
                    document_id=doc.id,
                    strategy=strategy,
                    strategy_config=cfg.as_dict(),
                    embedding_model=model_name,
                    chunk_index=i,
                    text=chunk.text,
                    context_header=chunk.context_header,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    section=chunk.section,
                    token_count=chunk.token_count,
                    embedding=vector,
                )
            )
        db.commit()
        stats["documents"] += 1
        stats["chunks"] += len(chunks)
    stats["seconds"] = round(time.perf_counter() - started, 2)
    from app.genai.sparse import invalidate_bm25

    invalidate_bm25()
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--strategy", action="append")
    parser.add_argument("--model", action="append")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--skip-catalog", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.fetch:
        print("fetched:", fetch_missing())
    with SessionLocal() as db:
        docs = upsert_documents(db)
        print(
            f"documents: {len(docs)}; pages: {sum(d.page_count for d in docs)}; "
            f"meaningful pages: {sum(d.meaningful_pages for d in docs)}"
        )
        for model in args.model or [settings.kb_embedding_model]:
            for strategy in args.strategy or [settings.kb_default_strategy]:
                print(index_documents(db, strategy, model, force=args.force))
        if not args.skip_catalog:
            from app.genai.catalog import seed_catalog

            print("catalog:", seed_catalog(db))


if __name__ == "__main__":
    main()
