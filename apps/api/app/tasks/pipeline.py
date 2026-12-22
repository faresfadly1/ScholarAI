import logging
import re

from sqlalchemy import delete, select

from app.ai.providers import MockProvider, get_provider
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import (
    Analysis,
    AnalysisGap,
    AnalysisStrength,
    CriterionEvaluation,
    Document,
    DocumentChunk,
    DocumentFact,
    DocumentPage,
    FitScore,
    Recommendation,
    Requirement,
    RoadmapTask,
    Scholarship,
    ScholarshipSource,
)
from app.parsers.documents import extract_facts, parse_pages
from app.parsers.metadata import merge_source_metadata
from app.parsers.quality import quality_warnings
from app.parsers.requirements import extract_source, reflow_document_text
from app.schemas.contracts import DocumentExtractionSchema, ScholarshipExtractionSchema
from app.scoring.engine import analyze
from app.services.preferences import external_ai_allowed
from app.services.storage import storage
from app.services.url_fetcher import fetch_public_source

logger = logging.getLogger(__name__)


def process(kind, resource_id):
    if kind == "chat":
        from app.models.entities import ChatMessage
        from app.services.chat import answer_question

        with SessionLocal() as db:
            message = db.get(ChatMessage, resource_id)
            if not message:
                return
            try:
                analysis = db.get(Analysis, message.analysis_id)
                response = answer_question(db, analysis, message.data["question"])
                message.data = {**message.data, **response, "status": "Completed"}
            except Exception as exc:
                logger.error("chat_task_failed", extra={"error_type": type(exc).__name__})
                message.data = {
                    **message.data,
                    "status": "Failed",
                    "answer": "Unable to answer with verified citations. Please retry.",
                }
            db.commit()
        return
    model = {"document": Document, "scholarship": Scholarship, "analysis": Analysis}[kind]
    with SessionLocal() as db:
        item = db.get(model, resource_id)
        if not item:
            return
        try:
            item.status = "Processing"
            db.commit()
            if kind == "document":
                process_document(db, item)
            elif kind == "scholarship":
                process_scholarship(db, item)
            else:
                process_analysis(db, item)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.error(
                "background_task_failed kind=%s id=%s error=%s",
                kind,
                resource_id,
                type(exc).__name__,
            )
            item = db.get(model, resource_id)
            if item:
                item.status = "Failed"
                item.error = (
                    str(exc)[:250]
                    if isinstance(exc, ValueError)
                    else "Processing failed. Check service configuration or upload a clearer file, then retry."
                )
                db.commit()


def chunks_for_pages(db, user_id, pages, document_id=None, scholarship_id=None):
    provider = get_provider() if external_ai_allowed(db, user_id) else MockProvider()
    chunks = [
        {"page": p["page"], "text": p["text"][i : i + 1200]}
        for p in pages
        for i in range(0, len(p["text"]), 1000)
    ]
    for start in range(0, len(chunks), 32):
        batch = chunks[start : start + 32]
        vectors = provider.embed([c["text"] for c in batch])
        for chunk, vector in zip(batch, vectors, strict=True):
            db.add(
                DocumentChunk(
                    user_id=user_id,
                    document_id=document_id,
                    scholarship_id=scholarship_id,
                    text=chunk["text"],
                    page=chunk["page"],
                    embedding=vector,
                )
            )


def process_document(db, item):
    pages = parse_pages(
        storage.get(item.storage_key), item.mime_type, columns=item.document_type == "CV"
    )
    item.progress = 35
    db.commit()
    extraction = extract_facts(pages, item.document_type)
    if settings.llm_provider != "mock" and external_ai_allowed(db, item.user_id):
        import json

        deterministic = extraction
        extraction = get_provider().generate_structured_output(
            "Extract explicit facts with exact source snippets and page numbers. Document category: "
            + item.document_type
            + "\n"
            + json.dumps(pages),
            DocumentExtractionSchema,
        )
        for fact in extraction.facts:
            page = next((p for p in pages if p["page"] == fact.page), None)
            if not page or fact.snippet not in page["text"]:
                raise ValueError(
                    "AI extraction returned a fact without a verifiable source snippet"
                )
        protected = {
            "gpa",
            "gpa_scale",
            "toefl",
            "ielts",
            "test_date",
            "graduation_date",
            "degree",
            "field_of_study",
        }
        extraction.facts = [fact for fact in extraction.facts if fact.key not in protected] + [
            fact for fact in deterministic.facts if fact.key in protected
        ]
    for model in [DocumentPage, DocumentFact, DocumentChunk]:
        db.execute(delete(model).where(model.document_id == item.id))
    for page in pages:
        db.add(DocumentPage(user_id=item.user_id, document_id=item.id, **page))
    for fact in extraction.facts:
        db.add(
            DocumentFact(
                user_id=item.user_id,
                document_id=item.id,
                **fact.model_dump(),
                original_value=fact.value,
            )
        )
    item.parsed_text = "\n\n".join(p["text"] for p in pages)
    item.extraction = {
        **extraction.model_dump(mode="json"),
        "warnings": quality_warnings(pages, item.document_type),
        "embedding_provider": settings.llm_provider
        if external_ai_allowed(db, item.user_id)
        else "local",
    }
    item.page_count = len(pages)
    item.progress = 75
    chunks_for_pages(db, item.user_id, pages, document_id=item.id)
    item.progress, item.status, item.error = 100, "Processed", None


MAX_SOURCES = 5


def source_from_url(url, label="Official page"):
    from app.services.url_fetcher import FetchError

    try:
        fetched = fetch_public_source(url)
    except FetchError as exc:
        return {"label": label, "url": url, "status": "failed", "error": str(exc), "text": ""}
    text = fetched["text"]
    if fetched.get("kind") in {"pdf", "docx"}:
        text = reflow_document_text(text)
    return {
        "label": label,
        "url": fetched.get("final_url") or url,
        "requested_url": url,
        "kind": fetched.get("kind", "html"),
        "title": fetched.get("title", ""),
        "status": "ok",
        "text": text,
        "links": fetched.get("links", [])[:15],
    }


def gather_sources(db, item):
    """The scholarship's official sources, in order: the main URL, uploaded guide or pasted text,
    then any sources the user added later."""
    sources = []
    if item.source_url:
        sources.append(source_from_url(item.source_url))
    elif item.source_document_id:
        doc = db.scalar(
            select(Document).where(
                Document.id == item.source_document_id, Document.user_id == item.user_id
            )
        )
        if not doc or doc.status != "Processed":
            raise ValueError("Scholarship document is not processed yet")
        pages = db.scalars(
            select(DocumentPage)
            .where(DocumentPage.document_id == doc.id, DocumentPage.user_id == item.user_id)
            .order_by(DocumentPage.page)
        ).all()
        text = (
            reflow_document_text("\n".join(f"[[page {p.page}]]\n{p.text}" for p in pages))
            if pages
            else doc.parsed_text
        )
        sources.append(
            {
                "label": doc.filename,
                "kind": "document",
                "status": "ok",
                "text": text,
                "title": "",
                "url": None,
            }  # fmt: skip
        )
    else:
        text = item.data.get("pasted_text") or item.source_text
        sources.append(
            {
                "label": "Pasted requirements",
                "kind": "text",
                "status": "ok",
                "text": text,
                "title": "",
                "url": None,
            }  # fmt: skip
        )
    for extra in (item.data.get("extra_sources") or [])[: MAX_SOURCES - 1]:
        if extra.get("url"):
            sources.append(source_from_url(extra["url"], extra.get("label") or "Additional source"))
        elif extra.get("text"):
            sources.append(
                {
                    "label": extra.get("label") or "Pasted requirements",
                    "kind": "text",
                    "status": "ok",
                    "text": extra["text"],
                    "title": "",
                    "url": None,
                }  # fmt: skip
            )
    return sources


def combine_sources(sources):
    usable = [s for s in sources if s["status"] == "ok" and s["text"].strip()]
    if len(usable) == 1:
        return usable[0]["text"], usable
    parts = []
    for index, source in enumerate(usable, start=1):
        name = source.get("url") or source["label"]
        parts.append(f"[[source {index}: {name}]]\n{source['text']}")
    return "\n".join(parts), usable


def quoted_requirements(item, page="", known=()):
    """Catalog entries carry requirements quoted from the official page, with the page's address.

    When the live page cannot be read, or lists nothing, every quote is used. Otherwise a quote is
    used only when the page still says it word for word but the rules did not pick it up: a page
    that has changed always wins over a stored quote, and nothing is listed twice."""

    def plain(text):
        return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("’", "'")).strip()

    page, read = plain(page), [plain(text) for text in known]
    by_url = {}
    for quote in item.data.get("verified_requirements") or []:
        text = (quote.get("text") or "").strip()
        same = plain(text)
        if not same or (page and same not in page):
            continue
        if not any(same in other or (len(other) > 24 and other in same) for other in read):
            by_url.setdefault(quote.get("url") or item.source_url, []).append(text)
    checked = item.data.get("last_verified") or "the last check"
    return [
        {
            "label": f"Quoted from the official page on {checked}",
            "kind": "quote",
            "status": "ok",
            # Under a heading the extractor recognises, so preferences and duties stay separate.
            "text": "## Eligibility requirements\n" + "\n".join(f"- {text}" for text in texts),
            "title": "",
            "url": url,
        }
        for url, texts in by_url.items()
    ]


def process_scholarship(db, item):
    sources = gather_sources(db, item)
    if item.data.get("verified_requirements"):
        text, usable = combine_sources(sources)
        live = extract_source(text) if usable else None
        if not live or live["report"]["status"] == "insufficient":
            sources += quoted_requirements(item)
        else:
            sources += quoted_requirements(item, text, [c.source_text for c in live["criteria"]])
    failed = [s for s in sources if s["status"] != "ok"]
    text, usable = combine_sources(sources)
    if not usable:
        raise ValueError(failed[0]["error"] if failed else "No readable scholarship text.")
    item.source_text = text
    title = next((s["title"] for s in usable if s.get("title")), "")
    if item.data.get("name_from_source") and title:
        item.name = title[:250]
    item.data = {
        **merge_source_metadata(usable),
        **{k: v for k, v in item.data.items() if v not in (None, "", "Not specified")},
    }
    extraction = extract_source(text, title=title)
    criteria, report = extraction["criteria"], extraction["report"]
    if (
        report["status"] == "insufficient"
        and settings.llm_provider != "mock"
        and external_ai_allowed(db, item.user_id)
    ):
        # A model may only suggest requirements the rules missed. Its suggestions are grounded in
        # the source text and always need human review; they never decide eligibility.
        extracted = get_provider().generate_structured_output(
            "Extract requirements. Every source_text must be an exact excerpt. Use manual_review "
            "for ambiguous requirements. Never assume a minimum or invent a missing criterion.\n"
            + text,
            ScholarshipExtractionSchema,
        )
        criteria = [
            c.model_copy(
                update={
                    "criterion_type": "manual_review",
                    "confidence": 0.5,
                    "conditions": {**c.conditions, "ai_suggested": True},
                }  # fmt: skip
            )
            for c in extracted.requirements
            if c.source_text.strip() and c.source_text in text
        ]
    db.execute(delete(Requirement).where(Requirement.scholarship_id == item.id))
    db.execute(delete(DocumentChunk).where(DocumentChunk.scholarship_id == item.id))

    def validate_source(criterion):
        if not criterion.source_text.strip() or criterion.source_text not in text:
            raise ValueError("Requirement is not grounded in the supplied source")
        for child in criterion.children:
            validate_source(child)

    for criterion in criteria:
        validate_source(criterion)
        index = (criterion.conditions or {}).get("source_index")
        origin = usable[index - 1] if index and index <= len(usable) else usable[0]
        criterion.source_url = origin.get("url") or item.source_url
        db.add(
            Requirement(
                user_id=item.user_id, scholarship_id=item.id, data=criterion.model_dump(mode="json")
            )
        )
    summary = [
        {
            key: source.get(key)
            for key in ("label", "url", "requested_url", "kind", "title", "status", "error")
            if source.get(key) is not None
        }
        | {"characters": len(source.get("text", "")), "linked_documents": source.get("links", [])}
        for source in sources
    ]
    item.data = {**item.data, "extraction": {**report, "sources": summary}}
    db.add(
        ScholarshipSource(
            user_id=item.user_id,
            scholarship_id=item.id,
            data={
                "source_text": text,
                "source_url": item.source_url,
                "type": item.source_type,
                "version": item.version,
                "sources": summary,
            },
        )
    )
    chunks_for_pages(db, item.user_id, [{"page": 1, "text": text}], scholarship_id=item.id)
    item.status, item.error = "Ready", None


def process_analysis(db, item):
    if (
        settings.llm_provider != "mock"
        and item.snapshot["profile"].get("ai_enabled", False)
        and external_ai_allowed(db, item.user_id)
    ):
        from app.services.alignment import semantic_assessments

        item.snapshot = {
            **item.snapshot,
            "semantic_assessments": semantic_assessments(item.snapshot),
        }
    result = analyze(item.snapshot)
    item.result = result
    for model, rows in [
        (CriterionEvaluation, result["evaluations"]),
        (AnalysisStrength, result["strengths"]),
        (AnalysisGap, result["gaps"]),
        (Recommendation, result["recommendations"]),
        (RoadmapTask, result["recommendations"]),
    ]:
        db.execute(delete(model).where(model.analysis_id == item.id))
        for row in rows:
            db.add(model(user_id=item.user_id, analysis_id=item.id, data=row))
    db.execute(delete(FitScore).where(FitScore.analysis_id == item.id))
    db.add(
        FitScore(
            user_id=item.user_id,
            analysis_id=item.id,
            data={"overall": result["overall_score"], "categories": result["categories"]},
        )
    )
    item.status, item.progress, item.error = "Completed", 100, None
