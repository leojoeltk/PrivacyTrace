from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WebsiteVisit(Base):
    __tablename__ = "website_visits"
    __table_args__ = (
        UniqueConstraint("user_id", "client_visit_id", name="uq_visits_user_client_id"),
        Index("idx_visits_user_started", "user_id", "started_at"),
        Index("idx_visits_domain_started", "domain_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("browser_devices.id", ondelete="SET NULL"), nullable=True
    )
    domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    client_visit_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    page_url_sanitized: Mapped[str] = mapped_column(Text, nullable=False)
    page_title_truncated: Mapped[str | None] = mapped_column(String(200), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    third_party_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    known_tracker_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ThirdPartyRequest(Base):
    __tablename__ = "third_party_requests"
    __table_args__ = (
        UniqueConstraint("visit_id", "idempotency_key", name="uq_tp_req_visit_idem"),
        Index("idx_tp_req_visit", "visit_id"),
        Index("idx_tp_req_dest_time", "destination_domain_id", "observed_at"),
        Index("idx_tp_req_is_tp", "visit_id", "is_third_party"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    visit_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False
    )
    destination_domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_third_party: Mapped[bool] = mapped_column(Boolean, nullable=False)
    http_method: Mapped[str] = mapped_column(String(12), nullable=False, server_default="GET")
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False)
    sanitized_path: Mapped[str] = mapped_column(Text, nullable=False)
    query_param_names: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    identifier_indicators: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    referer_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    initiator_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    redacted_header_names: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    evidence_level: Mapped[str] = mapped_column(String(40), nullable=False, server_default="unverified")
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.3")
    status_code: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    request_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CookieMetadata(Base):
    __tablename__ = "cookies_metadata"
    __table_args__ = (
        CheckConstraint(
            "storage_type IN ('cookie','local_storage','session_storage','indexed_db')",
            name="ck_cookies_storage_type",
        ),
        UniqueConstraint("visit_id", "domain_id", "storage_type", "key_name", name="uq_cookie_meta_key"),
        Index("idx_cookies_visit", "visit_id"),
        Index("idx_cookies_domain_tp", "domain_id", "is_third_party"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    visit_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    storage_type: Mapped[str] = mapped_column(String(20), nullable=False, server_default="cookie")
    key_name: Mapped[str] = mapped_column(String(255), nullable=False)
    was_name_redacted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_third_party: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_session: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    is_secure: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_http_only: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    same_site: Mapped[str | None] = mapped_column(String(24), nullable=True)
    lifetime_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    approx_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
