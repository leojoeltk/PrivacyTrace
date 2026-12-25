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
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DetectionEvent(Base):
    __tablename__ = "detection_events"
    __table_args__ = (
        CheckConstraint(
            "evidence_level IN ('unverified','tracking_detected','data_storage_confirmed',"
            "'potential_pii_transmission','confirmed_pii_transmission','unauthorised_disclosure')",
            name="ck_detection_evidence_level",
        ),
        UniqueConstraint("visit_id", "idempotency_key", name="uq_detection_visit_idem"),
        Index("idx_detection_visit", "visit_id"),
        Index("idx_detection_evidence_time", "evidence_level", "detected_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("browser_devices.id", ondelete="SET NULL"), nullable=True
    )
    visit_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("third_party_requests.id", ondelete="SET NULL"), nullable=True
    )
    destination_domain_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="SET NULL"), nullable=True
    )
    tracker_intel_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tracker_intelligence.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, server_default="unknown")
    detection_source: Mapped[str] = mapped_column(String(80), nullable=False)
    evidence_level: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.7")
    ml_prediction: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrivacyRiskAssessment(Base):
    __tablename__ = "privacy_risk_assessments"
    __table_args__ = (
        CheckConstraint("rule_score BETWEEN 0 AND 70", name="ck_risk_rule_score"),
        CheckConstraint("ml_anomaly_score BETWEEN 0 AND 30", name="ck_risk_ml_score"),
        CheckConstraint("total_score BETWEEN 0 AND 100", name="ck_risk_total_score"),
        CheckConstraint("risk_category IN ('low','medium','high','critical')", name="ck_risk_category"),
        Index("idx_risk_visit", "visit_id"),
        Index("idx_risk_category_time", "risk_category", "assessed_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    visit_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False
    )
    rule_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ml_anomaly_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    total_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False)
    ml_status: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="insufficient_baseline"
    )
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("risk_category IN ('low','medium','high','critical')", name="ck_alerts_risk_cat"),
        CheckConstraint(
            "status IN ('unread','read','dismissed','escalated')", name="ck_alerts_status"
        ),
        Index("idx_alerts_user_status_time", "user_id", "status", "created_at"),
        Index("idx_alerts_user_dedup", "user_id", "dedup_key", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    detection_event_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("detection_events.id", ondelete="SET NULL"), nullable=True
    )
    risk_assessment_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("privacy_risk_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_level: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="unread")
    delivered_ws: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    delivered_extension: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
