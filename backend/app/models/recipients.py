from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RecipientOrganisation(Base):
    """Verified, inferred, unknown, or user-registered entity behind third-party domains."""
    __tablename__ = "recipient_organisations"
    __table_args__ = (
        CheckConstraint(
            "ownership_status IN ('verified','inferred','unknown','manual')",
            name="ck_recipient_org_ownership_status",
        ),
        Index("idx_recipient_org_creator", "created_by_user_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(CITEXT(), unique=True, nullable=False)
    parent_organisation: Mapped[str | None] = mapped_column(String(150), nullable=True)
    legal_entity_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    legal_entity_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    category: Mapped[str] = mapped_column(String(60), nullable=False, server_default="unknown")
    service_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ownership_status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="verified")
    ownership_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    intelligence_source: Mapped[str] = mapped_column(String(100), nullable=False)
    official_website_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_policy_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_policy_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_request_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dpo_contact_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_management_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    supported_api_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    supported_api_endpoint: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_user_registered: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.9")
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class WebsiteRecipientRelationship(Base):
    """Aggregated historical relationship between a user's visited site and a third-party domain."""
    __tablename__ = "website_recipient_relationships"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "site_domain_id",
            "recipient_domain_id",
            name="uq_site_recipient_rel",
        ),
        Index("idx_site_recipient_user_last", "user_id", "last_seen_at"),
        Index("idx_site_recipient_dest", "recipient_domain_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    site_domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    recipient_domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    total_requests: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_known_tracker: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    prev_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    latest_category: Mapped[str] = mapped_column(String(50), nullable=False, server_default="unknown")
    classification_changed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    evidence_level: Mapped[str] = mapped_column(String(40), nullable=False, server_default="unverified")
