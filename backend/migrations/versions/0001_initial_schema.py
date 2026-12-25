"""Initial PRIVACYTRACE normalized schema (13 core entities + refresh_tokens).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
    op.execute("CREATE EXTENSION IF NOT EXISTS citext;")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("identifier_salt", sa.String(length=64), nullable=False),
        sa.Column("alert_preferences", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        sa.CheckConstraint("retention_days BETWEEN 7 AND 730", name="ck_users_retention_days"),
    )

    op.create_table(
        "domains",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fqdn", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("etld_plus_one", postgresql.CITEXT(), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False, server_default="unknown"),
        sa.Column("organization", sa.String(length=150), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_domains_etld1", "domains", ["etld_plus_one"])
    op.create_index("idx_domains_category", "domains", ["category"])

    op.create_table(
        "browser_devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_name", sa.String(length=120), nullable=False),
        sa.Column("browser_family", sa.String(length=40), nullable=False, server_default="chrome"),
        sa.Column("extension_version", sa.String(length=30), nullable=False, server_default="0.2.0"),
        sa.Column("token_hash", sa.String(length=128), nullable=False, unique=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("monitoring_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_browser_devices_user_id", "browser_devices", ["user_id"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False, unique=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("idx_refresh_tokens_expires", "refresh_tokens", ["expires_at"])

    op.create_table(
        "tracker_intelligence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tracker_name", sa.String(length=150), nullable=False),
        sa.Column("source_list", sa.String(length=80), nullable=False),
        sa.Column("list_version", sa.String(length=60), nullable=False),
        sa.Column("tracker_category", sa.String(length=60), nullable=False),
        sa.Column("severity_weight", sa.SmallInteger(), nullable=False),
        sa.Column("owner_company", sa.String(length=150), nullable=True),
        sa.Column("privacy_policy_url", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("domain_id", "source_list", name="uq_tracker_domain_source"),
        sa.CheckConstraint("severity_weight BETWEEN 1 AND 10", name="ck_tracker_severity_weight"),
    )
    op.create_index("idx_tracker_intel_active_cat", "tracker_intelligence", ["is_active", "tracker_category"])

    op.create_table(
        "website_visits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("browser_devices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("client_visit_id", sa.String(length=100), nullable=True),
        sa.Column("page_url_sanitized", sa.Text(), nullable=False),
        sa.Column("page_title_truncated", sa.String(length=200), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("third_party_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("known_tracker_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("user_id", "client_visit_id", name="uq_visits_user_client_id"),
    )
    op.create_index("idx_visits_user_started", "website_visits", ["user_id", "started_at"])
    op.create_index("idx_visits_domain_started", "website_visits", ["domain_id", "started_at"])

    op.create_table(
        "third_party_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("destination_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("is_third_party", sa.Boolean(), nullable=False),
        sa.Column("http_method", sa.String(length=12), nullable=False, server_default="GET"),
        sa.Column("resource_type", sa.String(length=30), nullable=False),
        sa.Column("sanitized_path", sa.Text(), nullable=False),
        sa.Column("query_param_names", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("identifier_indicators", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("referer_sent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("request_size_bytes", sa.Integer(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("visit_id", "idempotency_key", name="uq_tp_req_visit_idem"),
    )
    op.create_index("idx_tp_req_visit", "third_party_requests", ["visit_id"])
    op.create_index("idx_tp_req_dest_time", "third_party_requests", ["destination_domain_id", "observed_at"])
    op.create_index("idx_tp_req_is_tp", "third_party_requests", ["visit_id", "is_third_party"])

    op.create_table(
        "cookies_metadata",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("storage_type", sa.String(length=20), nullable=False, server_default="cookie"),
        sa.Column("key_name", sa.String(length=255), nullable=False),
        sa.Column("was_name_redacted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_third_party", sa.Boolean(), nullable=False),
        sa.Column("is_session", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_secure", sa.Boolean(), nullable=True),
        sa.Column("is_http_only", sa.Boolean(), nullable=True),
        sa.Column("same_site", sa.String(length=24), nullable=True),
        sa.Column("lifetime_days", sa.Float(), nullable=True),
        sa.Column("approx_size_bytes", sa.Integer(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "storage_type IN ('cookie','local_storage','session_storage','indexed_db')",
            name="ck_cookies_storage_type",
        ),
        sa.UniqueConstraint("visit_id", "domain_id", "storage_type", "key_name", name="uq_cookie_meta_key"),
    )
    op.create_index("idx_cookies_visit", "cookies_metadata", ["visit_id"])
    op.create_index("idx_cookies_domain_tp", "cookies_metadata", ["domain_id", "is_third_party"])

    op.create_table(
        "detection_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("browser_devices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("third_party_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("destination_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tracker_intel_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tracker_intelligence.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("detection_source", sa.String(length=80), nullable=False),
        sa.Column("evidence_level", sa.String(length=40), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence_payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "evidence_level IN ('unverified','tracking_detected','data_storage_confirmed',"
            "'potential_pii_transmission','confirmed_pii_transmission','unauthorised_disclosure')",
            name="ck_detection_evidence_level",
        ),
        sa.UniqueConstraint("visit_id", "idempotency_key", name="uq_detection_visit_idem"),
    )
    op.create_index("idx_detection_visit", "detection_events", ["visit_id"])
    op.create_index("idx_detection_evidence_time", "detection_events", ["evidence_level", "detected_at"])

    op.create_table(
        "privacy_risk_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("website_visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_score", sa.SmallInteger(), nullable=False),
        sa.Column("ml_anomaly_score", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("total_score", sa.SmallInteger(), nullable=False),
        sa.Column("risk_category", sa.String(length=16), nullable=False),
        sa.Column("ml_status", sa.String(length=30), nullable=False, server_default="insufficient_baseline"),
        sa.Column("model_version", sa.String(length=50), nullable=True),
        sa.Column("reasons", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("assessed_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("rule_score BETWEEN 0 AND 70", name="ck_risk_rule_score"),
        sa.CheckConstraint("ml_anomaly_score BETWEEN 0 AND 30", name="ck_risk_ml_score"),
        sa.CheckConstraint("total_score BETWEEN 0 AND 100", name="ck_risk_total_score"),
        sa.CheckConstraint("risk_category IN ('low','medium','high')", name="ck_risk_category"),
    )
    op.create_index("idx_risk_visit", "privacy_risk_assessments", ["visit_id"])
    op.create_index("idx_risk_category_time", "privacy_risk_assessments", ["risk_category", "assessed_at"])

    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("detection_event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("detection_events.id", ondelete="SET NULL"), nullable=True),
        sa.Column("risk_assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_risk_assessments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dedup_key", sa.String(length=200), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("risk_category", sa.String(length=16), nullable=False),
        sa.Column("evidence_level", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="unread"),
        sa.Column("delivered_ws", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("delivered_extension", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("risk_category IN ('low','medium','high')", name="ck_alerts_risk_cat"),
        sa.CheckConstraint("status IN ('unread','read','dismissed','escalated')", name="ck_alerts_status"),
    )
    op.create_index("idx_alerts_user_status_time", "alerts", ["user_id", "status", "created_at"])
    op.create_index("idx_alerts_user_dedup", "alerts", ["user_id", "dedup_key", "created_at"])

    op.create_table(
        "privacy_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="SET NULL"), nullable=True),
        sa.Column("detection_event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("detection_events.id", ondelete="SET NULL"), nullable=True),
        sa.Column("request_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("organization_name", sa.String(length=200), nullable=False),
        sa.Column("recipient_contact", sa.String(length=255), nullable=True),
        sa.Column("generated_content", sa.Text(), nullable=False),
        sa.Column("pdf_storage_path", sa.Text(), nullable=True),
        sa.Column("user_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("follow_up_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "request_type IN ('data_access','data_deletion','complaint_report','consent_inquiry')",
            name="ck_privacy_req_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft','approved','submitted','responded','resolved','closed')",
            name="ck_privacy_req_status",
        ),
    )
    op.create_index("idx_privacy_req_user_status", "privacy_requests", ["user_id", "status", "follow_up_due_at"])

    op.create_table(
        "consent_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="unknown"),
        sa.Column("settings_url", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("status IN ('granted','denied','withdrawn','unknown')", name="ck_consent_status"),
        sa.UniqueConstraint("user_id", "domain_id", "purpose", name="uq_consent_user_domain_purpose"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=True),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_audit_user_time", "audit_logs", ["user_id", "created_at"])
    op.create_index("idx_audit_action_time", "audit_logs", ["action", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("consent_records")
    op.drop_table("privacy_requests")
    op.drop_table("alerts")
    op.drop_table("privacy_risk_assessments")
    op.drop_table("detection_events")
    op.drop_table("cookies_metadata")
    op.drop_table("third_party_requests")
    op.drop_table("website_visits")
    op.drop_table("tracker_intelligence")
    op.drop_table("refresh_tokens")
    op.drop_table("browser_devices")
    op.drop_table("domains")
    op.drop_table("users")
