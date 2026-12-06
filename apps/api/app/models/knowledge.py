"""Shared (non-tenant) knowledge base, verified scholarship catalog and AI experiment records.

Private student documents stay in ``documents``/``document_chunks`` (tenant-owned). The tables
here hold *public, official* scholarship documentation and the structured catalog derived from
it, so they are readable by every authenticated user but writable only by operators.
"""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.entities import Identity, Owned, utcnow

KB_EMBEDDING_DIMENSIONS = 384  # bge-small-en-v1.5 and e5-small-v2 both emit 384-d vectors


class KbDocument(Identity, Base):
    __tablename__ = "kb_documents"
    source_key: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(String(300))
    institution: Mapped[str] = mapped_column(String(200))
    program: Mapped[str] = mapped_column(String(120), index=True)
    source_url: Mapped[str] = mapped_column(Text)
    publication_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    retrieved_at: Mapped[date] = mapped_column(Date)
    version_label: Mapped[str] = mapped_column(String(60))
    doc_format: Mapped[str] = mapped_column(String(10))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    meaningful_pages: Mapped[int] = mapped_column(Integer, default=0)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    supersedes_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_note: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class KbPage(Identity, Base):
    __tablename__ = "kb_pages"
    document_id: Mapped[str] = mapped_column(
        ForeignKey("kb_documents.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(300), default="")
    text: Mapped[str] = mapped_column(Text)
    char_count: Mapped[int] = mapped_column(Integer)
    is_meaningful: Mapped[bool] = mapped_column(Boolean, default=True)


class KbChunk(Identity, Base):
    __tablename__ = "kb_chunks"
    __table_args__ = (Index("ix_kb_chunks_index_key", "strategy", "embedding_model"),)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("kb_documents.id", ondelete="CASCADE"), index=True
    )
    strategy: Mapped[str] = mapped_column(String(40))
    strategy_config: Mapped[dict] = mapped_column(JSON, default=dict)
    embedding_model: Mapped[str] = mapped_column(String(120))
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    context_header: Mapped[str] = mapped_column(Text, default="")
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(300), default="")
    token_count: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[list] = mapped_column(
        JSON().with_variant(Vector(KB_EMBEDDING_DIMENSIONS), "postgresql")
    )


class University(Identity, Base):
    __tablename__ = "universities"
    name: Mapped[str] = mapped_column(String(250), unique=True)
    country_code: Mapped[str] = mapped_column(String(2), index=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    website: Mapped[str | None] = mapped_column(Text, nullable=True)
    ror_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    openalex_id: Mapped[str | None] = mapped_column(String(60), nullable=True)


class CatalogScholarship(Identity, Base):
    __tablename__ = "catalog_scholarships"
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(250))
    provider: Mapped[str] = mapped_column(String(250))
    host_country: Mapped[str] = mapped_column(String(2), index=True)
    degree_levels: Mapped[list] = mapped_column(JSON, default=list)
    cycle: Mapped[str] = mapped_column(String(40))
    application_opens: Mapped[date | None] = mapped_column(Date, nullable=True)
    application_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline_note: Mapped[str] = mapped_column(Text, default="")
    official_url: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text)
    eligible_nationalities: Mapped[list] = mapped_column(JSON, default=list)
    nationality_rule: Mapped[str] = mapped_column(Text, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=True)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    last_verified_at: Mapped[date] = mapped_column(Date)
    host_university_id: Mapped[str | None] = mapped_column(
        ForeignKey("universities.id", ondelete="SET NULL"), nullable=True
    )


class CatalogRequirement(Identity, Base):
    __tablename__ = "catalog_requirements"
    scholarship_id: Mapped[str] = mapped_column(
        ForeignKey("catalog_scholarships.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30), index=True)
    label: Mapped[str] = mapped_column(String(300))
    degree_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    operator: Mapped[str | None] = mapped_column(String(10), nullable=True)
    value_num: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    source_page: Mapped[int] = mapped_column(Integer)
    source_quote: Mapped[str] = mapped_column(Text)


class CatalogFunding(Identity, Base):
    __tablename__ = "catalog_funding"
    scholarship_id: Mapped[str] = mapped_column(
        ForeignKey("catalog_scholarships.id", ondelete="CASCADE"), index=True
    )
    item: Mapped[str] = mapped_column(String(200))
    degree_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    period: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    source_page: Mapped[int] = mapped_column(Integer)
    source_quote: Mapped[str] = mapped_column(Text)


class SavedScholarship(Owned, Base):
    """Application tracker row: a student's progress on one catalog scholarship."""

    __tablename__ = "saved_scholarships"
    __table_args__ = (UniqueConstraint("user_id", "scholarship_id"),)
    scholarship_id: Mapped[str] = mapped_column(
        ForeignKey("catalog_scholarships.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(30), default="Interested")
    notes: Mapped[str] = mapped_column(Text, default="")
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ExternalApiCache(Identity, Base):
    __tablename__ = "external_api_cache"
    __table_args__ = (UniqueConstraint("provider", "cache_key"),)
    provider: Mapped[str] = mapped_column(String(40))
    cache_key: Mapped[str] = mapped_column(String(300))
    payload: Mapped[dict] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RagTrace(Identity, Base):
    __tablename__ = "rag_traces"
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    question: Mapped[str] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSON)
    trace: Mapped[dict] = mapped_column(JSON)
    latency_ms: Mapped[int] = mapped_column(Integer)


class EvalRun(Identity, Base):
    __tablename__ = "eval_runs"
    experiment: Mapped[str] = mapped_column(String(80), index=True)
    config: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    n_cases: Mapped[int] = mapped_column(Integer)
    results_path: Mapped[str] = mapped_column(Text, default="")
