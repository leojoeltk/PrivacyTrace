from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Domain(Base):
    __tablename__ = "domains"
    __table_args__ = (
        Index("idx_domains_etld1", "etld_plus_one"),
        Index("idx_domains_category", "category"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    fqdn: Mapped[str] = mapped_column(CITEXT(), unique=True, nullable=False)
    etld_plus_one: Mapped[str] = mapped_column(CITEXT(), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, server_default="unknown")
    organization: Mapped[str | None] = mapped_column(String(150), nullable=True)
    organisation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("recipient_organisations.id", ondelete="SET NULL"),
        nullable=True,
    )
    ownership_status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unknown")
    service_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    intelligence_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tracker_entries: Mapped[list["TrackerIntelligence"]] = relationship(
        back_populates="domain", cascade="all, delete-orphan"
    )


class TrackerIntelligence(Base):
    __tablename__ = "tracker_intelligence"
    __table_args__ = (
        UniqueConstraint("domain_id", "source_list", name="uq_tracker_domain_source"),
        CheckConstraint("severity_weight BETWEEN 1 AND 10", name="ck_tracker_severity_weight"),
        Index("idx_tracker_intel_active_cat", "is_active", "tracker_category"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    tracker_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_list: Mapped[str] = mapped_column(String(80), nullable=False)
    list_version: Mapped[str] = mapped_column(String(60), nullable=False)
    tracker_category: Mapped[str] = mapped_column(String(60), nullable=False)
    severity_weight: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    owner_company: Mapped[str | None] = mapped_column(String(150), nullable=True)
    privacy_policy_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    domain: Mapped["Domain"] = relationship(back_populates="tracker_entries")
