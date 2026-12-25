"""Phase 4 Intelligence Engine tables & critical risk tier support.

Revision ID: 0002_intelligence_engine
Revises: 0001_initial_schema
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_intelligence_engine"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Expand risk_category CHECK constraints to support 'critical'
    op.drop_constraint("ck_risk_category", "privacy_risk_assessments", type_="check")
    op.create_check_constraint(
        "ck_risk_category",
        "privacy_risk_assessments",
        "risk_category IN ('low','medium','high','critical')",
    )

    op.drop_constraint("ck_alerts_risk_cat", "alerts", type_="check")
    op.create_check_constraint(
        "ck_alerts_risk_cat",
        "alerts",
        "risk_category IN ('low','medium','high','critical')",
    )

    # Detection confidence & strictly separated ML prediction metadata
    op.add_column(
        "detection_events",
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.7"),
    )
    op.add_column(
        "detection_events",
        sa.Column("ml_prediction", postgresql.JSONB(), nullable=True),
    )

    # Data flows table
    op.create_table(
        "data_flows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tracker_intel_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tracker_intelligence.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resource_type", sa.String(length=30), nullable=False),
        sa.Column("is_third_party", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("observed_param_names", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("evidence_level", sa.String(length=40), nullable=False, server_default="unverified"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("classification", sa.String(length=50), nullable=False, server_default="unknown"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("visit_id", "destination_domain_id", "resource_type", name="uq_dataflow_visit_dest_type"),
        sa.CheckConstraint(
            "evidence_level IN ('unverified','tracking_detected','data_storage_confirmed',"
            "'potential_pii_transmission','confirmed_pii_transmission','unauthorised_disclosure')",
            name="ck_dataflow_evidence_level",
        ),
    )
    op.create_index("idx_dataflows_user_time", "data_flows", ["user_id", "last_seen_at"])
    op.create_index("idx_dataflows_site_dest", "data_flows", ["site_domain_id", "destination_domain_id"])

    # Historical behaviour baselines
    op.create_table(
        "behaviour_baselines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sample_visit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_third_party_domains", sa.Float(), nullable=False, server_default="0"),
        sa.Column("avg_known_trackers", sa.Float(), nullable=False, server_default="0"),
        sa.Column("avg_persistent_cookies", sa.Float(), nullable=False, server_default="0"),
        sa.Column("seen_third_party_domains", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("user_id", "domain_id", name="uq_baseline_user_domain"),
    )

    # User-configurable risk weights
    op.create_table(
        "risk_scoring_weights",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("weights", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )

    # Tracker dataset update history
    op.create_table(
        "tracker_list_updates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_name", sa.String(length=80), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("list_version", sa.String(length=60), nullable=False),
        sa.Column("domains_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("domains_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )

    # ML Model Registry
    op.create_table(
        "ml_model_registry",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("algorithm", sa.String(length=80), nullable=False),
        sa.Column("dataset_provenance", sa.Text(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("trained_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("model_name", "version", name="uq_ml_model_name_version"),
    )


def downgrade() -> None:
    op.drop_table("ml_model_registry")
    op.drop_table("tracker_list_updates")
    op.drop_table("risk_scoring_weights")
    op.drop_table("behaviour_baselines")
    op.drop_table("data_flows")
    op.drop_column("detection_events", "ml_prediction")
    op.drop_column("detection_events", "confidence_score")
    op.drop_constraint("ck_alerts_risk_cat", "alerts", type_="check")
    op.create_check_constraint("ck_alerts_risk_cat", "alerts", "risk_category IN ('low','medium','high')")
    op.drop_constraint("ck_risk_category", "privacy_risk_assessments", type_="check")
    op.create_check_constraint("ck_risk_category", "privacy_risk_assessments", "risk_category IN ('low','medium','high')")
