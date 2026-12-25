"""Phase 5.1 Third-Party Data Recipient Intelligence Centre tables and columns.

Revision ID: 0003_recipient_intelligence
Revises: 0002_intelligence_engine
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_recipient_intelligence"
down_revision: Union[str, None] = "0002_intelligence_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "recipient_organisations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("parent_organisation", sa.String(length=150), nullable=True),
        sa.Column("category", sa.String(length=60), nullable=False, server_default="unknown"),
        sa.Column("service_description", sa.Text(), nullable=True),
        sa.Column("ownership_status", sa.String(length=20), nullable=False, server_default="verified"),
        sa.Column("ownership_evidence", sa.Text(), nullable=True),
        sa.Column("intelligence_source", sa.String(length=100), nullable=False),
        sa.Column("privacy_policy_url", sa.Text(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.9"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "ownership_status IN ('verified','inferred','unknown')",
            name="ck_recipient_org_ownership_status",
        ),
    )

    op.add_column(
        "domains",
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("recipient_organisations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "domains",
        sa.Column("ownership_status", sa.String(length=20), nullable=False, server_default="unknown"),
    )
    op.add_column("domains", sa.Column("service_description", sa.Text(), nullable=True))
    op.add_column("domains", sa.Column("intelligence_source", sa.String(length=100), nullable=True))
    op.add_column("domains", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("idx_domains_organisation_id", "domains", ["organisation_id"])

    op.add_column("third_party_requests", sa.Column("initiator_domain", sa.String(length=255), nullable=True))
    op.add_column(
        "third_party_requests",
        sa.Column("redacted_header_names", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "third_party_requests",
        sa.Column("evidence_level", sa.String(length=40), nullable=False, server_default="unverified"),
    )
    op.add_column(
        "third_party_requests",
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.3"),
    )
    op.create_index("idx_tp_req_evidence_level", "third_party_requests", ["evidence_level"])

    op.create_table(
        "website_recipient_relationships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("total_requests", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_known_tracker", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("prev_category", sa.String(length=50), nullable=True),
        sa.Column("latest_category", sa.String(length=50), nullable=False, server_default="unknown"),
        sa.Column("classification_changed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("evidence_level", sa.String(length=40), nullable=False, server_default="unverified"),
        sa.UniqueConstraint("user_id", "site_domain_id", "recipient_domain_id", name="uq_site_recipient_rel"),
    )
    op.create_index("idx_site_recipient_user_last", "website_recipient_relationships", ["user_id", "last_seen_at"])
    op.create_index("idx_site_recipient_dest", "website_recipient_relationships", ["recipient_domain_id"])


def downgrade() -> None:
    op.drop_table("website_recipient_relationships")
    op.drop_index("idx_tp_req_evidence_level", table_name="third_party_requests")
    op.drop_column("third_party_requests", "confidence_score")
    op.drop_column("third_party_requests", "evidence_level")
    op.drop_column("third_party_requests", "redacted_header_names")
    op.drop_column("third_party_requests", "initiator_domain")
    op.drop_index("idx_domains_organisation_id", table_name="domains")
    op.drop_column("domains", "verified_at")
    op.drop_column("domains", "intelligence_source")
    op.drop_column("domains", "service_description")
    op.drop_column("domains", "ownership_status")
    op.drop_column("domains", "organisation_id")
    op.drop_table("recipient_organisations")
