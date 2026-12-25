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
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DataFlow(Base):
    """Evidence-backed website -> third-party domain communication relationship."""
    __tablename__ = "data_flows"
    __table_args__ = (
        UniqueConstraint("visit_id", "destination_domain_id", "resource_type", name="uq_dataflow_visit_dest_type"),
        CheckConstraint(
            "evidence_level IN ('unverified','tracking_detected','data_storage_confirmed',"
            "'potential_pii_transmission','confirmed_pii_transmission','unauthorised_disclosure')",
            name="ck_dataflow_evidence_level",
        ),
        Index("idx_dataflows_user_time", "user_id", "last_seen_at"),
        Index("idx_dataflows_site_dest", "site_domain_id", "destination_domain_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False
    )
    site_domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    destination_domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    tracker_intel_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tracker_intelligence.id", ondelete="SET NULL"), nullable=True
    )
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_third_party: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    observed_param_names: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    evidence_level: Mapped[str] = mapped_column(String(40), nullable=False, server_default="unverified")
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.5")
    classification: Mapped[str] = mapped_column(String(50), nullable=False, server_default="unknown")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BehaviourBaseline(Base):
    """Historical per-user, per-domain telemetry baseline for anomaly detection."""
    __tablename__ = "behaviour_baselines"
    __table_args__ = (
        UniqueConstraint("user_id", "domain_id", name="uq_baseline_user_domain"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    sample_visit_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    avg_third_party_domains: Mapped[float] = mapped_column(Float, nullable=False, server_default="0")
    avg_known_trackers: Mapped[float] = mapped_column(Float, nullable=False, server_default="0")
    avg_persistent_cookies: Mapped[float] = mapped_column(Float, nullable=False, server_default="0")
    seen_third_party_domains: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RiskScoringWeights(Base):
    """User-configurable weights for the explainable Phase 4 risk scoring engine."""
    __tablename__ = "risk_scoring_weights"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    weights: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TrackerListUpdate(Base):
    """Version & provenance log for external tracker intelligence dataset refreshes."""
    __tablename__ = "tracker_list_updates"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    list_version: Mapped[str] = mapped_column(String(60), nullable=False)
    domains_added: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    domains_updated: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MlModelRegistry(Base):
    """Versioned registry storing real ML model provenance, metrics, and limitations."""
    __tablename__ = "ml_model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "version", name="uq_ml_model_name_version"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_provenance: Mapped[str] = mapped_column(Text, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
