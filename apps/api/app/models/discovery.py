"""Scholarship discovery: real opportunities a student can search, add and track.

Kept apart from the frozen academic corpus (``kb_*``), the verified evaluation catalog
(``catalog_*``) and every evaluation dataset, so refreshing this data can never change a reported
experiment. The tables are additive: nothing existing was altered.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.entities import Identity, Owned, utcnow


class DiscoveryScholarship(Identity, Base):
    __tablename__ = "discovery_scholarships"
    slug: Mapped[str] = mapped_column(String(160), unique=True)
    dedupe_key: Mapped[str] = mapped_column(String(300), unique=True)
    source_key: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(300))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    opens: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_verified: Mapped[date] = mapped_column(Date)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class DiscoverySource(Identity, Base):
    """One row per upstream source (and one for the bundled snapshot), for attribution and to
    decide when the next refresh is due."""

    __tablename__ = "discovery_sources"
    key: Mapped[str] = mapped_column(String(40), unique=True)
    version: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(30), default="ok")
    message: Mapped[str] = mapped_column(Text, default="")
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiscoveryTracking(Owned, Base):
    """Application-tracker row for a discovered scholarship."""

    __tablename__ = "discovery_tracking"
    __table_args__ = (UniqueConstraint("user_id", "discovery_id"),)
    discovery_id: Mapped[str] = mapped_column(
        ForeignKey("discovery_scholarships.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(30), default="Interested")
    notes: Mapped[str] = mapped_column(Text, default="")
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
