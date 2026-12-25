"""Phase 7 Real Personal Data Deletion, Consent Revocation & Privacy Rights Engine.

Revision ID: 0004_privacy_rights_engine
Revises: 0003_recipient_intelligence
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_privacy_rights_engine"
down_revision: Union[str, None] = "0003_recipient_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- 1. Extend recipient_organisations ---
    op.drop_constraint(
        "ck_recipient_org_ownership_status", "recipient_organisations", type_="check"
    )
    op.create_check_constraint(
        "ck_recipient_org_ownership_status",
        "recipient_organisations",
        "ownership_status IN ('verified','inferred','unknown','manual')",
    )
    op.add_column("recipient_organisations", sa.Column("legal_entity_name", sa.String(length=200), nullable=True))
    op.add_column(
        "recipient_organisations",
        sa.Column("legal_entity_verified", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("recipient_organisations", sa.Column("official_website_url", sa.Text(), nullable=True))
    op.add_column("recipient_organisations", sa.Column("privacy_policy_source", sa.Text(), nullable=True))
    op.add_column("recipient_organisations", sa.Column("privacy_request_url", sa.Text(), nullable=True))
    op.add_column("recipient_organisations", sa.Column("privacy_contact_email", sa.String(length=255), nullable=True))
    op.add_column("recipient_organisations", sa.Column("dpo_contact_info", sa.Text(), nullable=True))
    op.add_column("recipient_organisations", sa.Column("consent_management_url", sa.Text(), nullable=True))
    op.add_column("recipient_organisations", sa.Column("supported_api_type", sa.String(length=40), nullable=True))
    op.add_column("recipient_organisations", sa.Column("supported_api_endpoint", sa.Text(), nullable=True))
    op.add_column(
        "recipient_organisations",
        sa.Column("is_user_registered", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "recipient_organisations",
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "recipient_organisations",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_recipient_org_creator", "recipient_organisations", ["created_by_user_id"])

    # --- 2. Extend consent_records ---
    op.drop_constraint("ck_consent_status", "consent_records", type_="check")
    op.create_check_constraint(
        "ck_consent_status",
        "consent_records",
        "status IN ('granted','denied','withdrawn','unknown','expired','requires_verification')",
    )
    op.drop_constraint("uq_consent_user_domain_purpose", "consent_records", type_="unique")
    op.alter_column("consent_records", "domain_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.alter_column("consent_records", "purpose", existing_type=sa.String(length=60), type_=sa.String(length=100))
    op.alter_column("consent_records", "status", existing_type=sa.String(length=24), type_=sa.String(length=30))
    op.add_column(
        "consent_records",
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("recipient_organisations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "consent_records",
        sa.Column("source", sa.String(length=80), nullable=False, server_default="user_recorded"),
    )
    op.add_column(
        "consent_records",
        sa.Column("is_optional", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column("consent_records", sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("consent_records", sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("consent_records", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("idx_consent_user_org", "consent_records", ["user_id", "organisation_id"])

    # --- 3. Extend privacy_requests ---
    op.drop_constraint("ck_privacy_req_type", "privacy_requests", type_="check")
    op.create_check_constraint(
        "ck_privacy_req_type",
        "privacy_requests",
        "request_type IN ('data_access','data_deletion','erasure','consent_withdrawal',"
        "'data_correction','opt_out','data_sharing_inquiry','complaint_report','consent_inquiry')",
    )
    op.drop_constraint("ck_privacy_req_status", "privacy_requests", type_="check")
    op.alter_column("privacy_requests", "status", existing_type=sa.String(length=30), type_=sa.String(length=40))
    op.create_check_constraint(
        "ck_privacy_req_status",
        "privacy_requests",
        "status IN ('draft','awaiting_user_approval','ready_for_submission','submitted',"
        "'acknowledged','identity_verification_required','in_progress',"
        "'completed_org_reported','partially_completed','rejected','expired',"
        "'follow_up_required','approved','responded','resolved','closed')",
    )
    op.add_column("privacy_requests", sa.Column("reference_code", sa.String(length=40), nullable=True, unique=True))
    op.add_column(
        "privacy_requests",
        sa.Column(
            "organisation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("recipient_organisations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("privacy_requests", sa.Column("official_target_url", sa.Text(), nullable=True))
    op.add_column(
        "privacy_requests",
        sa.Column("jurisdiction", sa.String(length=40), nullable=False, server_default="IN"),
    )
    op.add_column("privacy_requests", sa.Column("purpose", sa.Text(), nullable=True))
    op.add_column(
        "privacy_requests",
        sa.Column("data_categories", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column("privacy_requests", sa.Column("contact_email_encrypted", sa.Text(), nullable=True))
    op.add_column("privacy_requests", sa.Column("account_identifier_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "privacy_requests",
        sa.Column("submission_method", sa.String(length=30), nullable=False, server_default="manual_portal"),
    )
    op.add_column("privacy_requests", sa.Column("organisation_reference_number", sa.String(length=120), nullable=True))
    op.add_column("privacy_requests", sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("privacy_requests", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("privacy_requests", sa.Column("last_update_summary", sa.Text(), nullable=True))
    op.add_column(
        "privacy_requests",
        sa.Column("evidence_redaction_applied", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column("privacy_requests", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column(
        "privacy_requests",
        sa.Column("guardian_assisted", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "privacy_requests",
        sa.Column("is_test_mock", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_check_constraint(
        "ck_privacy_req_submission_method",
        "privacy_requests",
        "submission_method IN ('official_api','manual_portal','email_draft','recorded_manual')",
    )
    op.create_index("idx_privacy_req_org", "privacy_requests", ["organisation_id"])
    op.create_index("idx_privacy_req_idem", "privacy_requests", ["user_id", "idempotency_key"])

    # --- 4. New Phase 7 Tables ---
    op.create_table(
        "user_privacy_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("jurisdiction", sa.String(length=40), nullable=False, server_default="IN"),
        sa.Column("default_reminder_interval_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("evidence_retention_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("contact_email_encrypted", sa.Text(), nullable=True),
        sa.Column("is_minor_guardian_mode", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("guardian_name_encrypted", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("default_reminder_interval_days BETWEEN 1 AND 180", name="ck_privacy_profile_reminder_days"),
        sa.CheckConstraint("evidence_retention_days BETWEEN 7 AND 1825", name="ck_privacy_profile_retention_days"),
    )

    op.create_table(
        "organisation_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recipient_organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("evidence_category", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "evidence_category IN ('browser_metadata','cookie_metadata','storage_metadata',"
            "'user_provided','org_confirmed','unverified')",
            name="ck_org_evidence_category",
        ),
    )
    op.create_index("idx_org_evidence_org", "organisation_evidence", ["organisation_id"])
    op.create_index("idx_org_evidence_user", "organisation_evidence", ["user_id"])

    op.create_table(
        "user_domain_org_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recipient_organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("user_id", "domain_id", name="uq_user_domain_org_override"),
    )
    op.create_index("idx_user_domain_org_override_org", "user_domain_org_overrides", ["organisation_id"])

    op.create_table(
        "privacy_request_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("privacy_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("old_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=True),
        sa.Column("actor_type", sa.String(length=20), nullable=False, server_default="user"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("actor_type IN ('user','system','official_api','mock_test')", name="ck_req_event_actor_type"),
    )
    op.create_index("idx_req_event_request_time", "privacy_request_events", ["privacy_request_id", "created_at"])

    op.create_table(
        "privacy_request_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("privacy_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("evidence_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("original_filename", sa.String(length=128), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("encrypted_blob", sa.LargeBinary(), nullable=False),
        sa.Column("redaction_notes", sa.Text(), nullable=True),
        sa.Column("redaction_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "evidence_type IN ('request_copy','submission_confirmation','email_receipt',"
            "'organisation_response','policy_snapshot','supporting_document','verification_note')",
            name="ck_req_evidence_type",
        ),
    )
    op.create_index("idx_req_evidence_user", "privacy_request_evidence", ["user_id", "created_at"])
    op.create_index("idx_req_evidence_req", "privacy_request_evidence", ["privacy_request_id"])

    op.create_table(
        "organisation_responses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("privacy_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("response_type", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False, server_default="user_recorded"),
        sa.Column("response_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary_redacted", sa.Text(), nullable=False),
        sa.Column("scope_claimed", sa.Text(), nullable=True),
        sa.Column("data_categories_addressed", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("exceptions_mentioned", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("retention_reasons", sa.Text(), nullable=True),
        sa.Column("raw_reference_number", sa.String(length=120), nullable=True),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_request_evidence.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_test_mock", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint(
            "response_type IN ('acknowledgement','identity_verification','in_progress',"
            "'deleted_claimed','partial_deletion','rejected','exception_notice','info_only')",
            name="ck_org_resp_type",
        ),
        sa.CheckConstraint("source IN ('user_recorded','official_api','mock_test')", name="ck_org_resp_source"),
    )
    op.create_index("idx_org_resp_request", "organisation_responses", ["privacy_request_id", "response_date"])

    op.create_table(
        "deletion_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("privacy_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_level", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("level_label", sa.String(length=60), nullable=False),
        sa.Column("status_message", sa.Text(), nullable=False),
        sa.Column("scope_claimed", sa.Text(), nullable=True),
        sa.Column("data_categories_addressed", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("exceptions_mentioned", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("backups_or_legal_retention_note", sa.Text(), nullable=True),
        sa.Column("independent_verification_available", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("supporting_evidence_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("evaluated_by", sa.String(length=40), nullable=False, server_default="system"),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("verification_level BETWEEN 0 AND 5", name="ck_del_verif_level"),
    )
    op.create_index("idx_del_verif_req_time", "deletion_verifications", ["privacy_request_id", "evaluated_at"])

    op.create_table(
        "follow_up_reminders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("privacy_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("reminder_type", sa.String(length=30), nullable=False, server_default="follow_up"),
        sa.Column("legal_deadline_source", sa.Text(), nullable=True),
        sa.Column("legal_deadline_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("generated_followup_text", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("status IN ('pending','sent','completed','dismissed','expired')", name="ck_followup_status"),
        sa.CheckConstraint("reminder_type IN ('follow_up','overdue_check','expiry_alert')", name="ck_followup_type"),
    )
    op.create_index("idx_followup_user_due", "follow_up_reminders", ["user_id", "status", "due_at"])


def downgrade() -> None:
    op.drop_table("follow_up_reminders")
    op.drop_table("deletion_verifications")
    op.drop_table("organisation_responses")
    op.drop_table("privacy_request_evidence")
    op.drop_table("privacy_request_events")
    op.drop_table("user_domain_org_overrides")
    op.drop_table("organisation_evidence")
    op.drop_table("user_privacy_profiles")

    op.drop_index("idx_privacy_req_idem", table_name="privacy_requests")
    op.drop_index("idx_privacy_req_org", table_name="privacy_requests")
    op.drop_constraint("ck_privacy_req_submission_method", "privacy_requests", type_="check")
    for col in (
        "is_test_mock",
        "guardian_assisted",
        "idempotency_key",
        "evidence_redaction_applied",
        "last_update_summary",
        "completed_at",
        "acknowledged_at",
        "organisation_reference_number",
        "submission_method",
        "account_identifier_encrypted",
        "contact_email_encrypted",
        "data_categories",
        "purpose",
        "jurisdiction",
        "official_target_url",
        "organisation_id",
        "reference_code",
    ):
        op.drop_column("privacy_requests", col)
    op.drop_constraint("ck_privacy_req_status", "privacy_requests", type_="check")
    op.alter_column("privacy_requests", "status", existing_type=sa.String(length=40), type_=sa.String(length=30))
    op.create_check_constraint(
        "ck_privacy_req_status",
        "privacy_requests",
        "status IN ('draft','approved','submitted','responded','resolved','closed')",
    )
    op.drop_constraint("ck_privacy_req_type", "privacy_requests", type_="check")
    op.create_check_constraint(
        "ck_privacy_req_type",
        "privacy_requests",
        "request_type IN ('data_access','data_deletion','complaint_report','consent_inquiry')",
    )

    op.drop_index("idx_consent_user_org", table_name="consent_records")
    for col in ("expires_at", "withdrawn_at", "consented_at", "is_optional", "source", "organisation_id"):
        op.drop_column("consent_records", col)
    op.alter_column("consent_records", "status", existing_type=sa.String(length=30), type_=sa.String(length=24))
    op.alter_column("consent_records", "purpose", existing_type=sa.String(length=100), type_=sa.String(length=60))
    op.drop_constraint("ck_consent_status", "consent_records", type_="check")
    op.create_check_constraint(
        "ck_consent_status",
        "consent_records",
        "status IN ('granted','denied','withdrawn','unknown')",
    )
    op.create_unique_constraint(
        "uq_consent_user_domain_purpose", "consent_records", ["user_id", "domain_id", "purpose"]
    )

    op.drop_index("idx_recipient_org_creator", table_name="recipient_organisations")
    for col in (
        "updated_at",
        "created_by_user_id",
        "is_user_registered",
        "supported_api_endpoint",
        "supported_api_type",
        "consent_management_url",
        "dpo_contact_info",
        "privacy_contact_email",
        "privacy_request_url",
        "privacy_policy_source",
        "official_website_url",
        "legal_entity_verified",
        "legal_entity_name",
    ):
        op.drop_column("recipient_organisations", col)
    op.drop_constraint("ck_recipient_org_ownership_status", "recipient_organisations", type_="check")
    op.create_check_constraint(
        "ck_recipient_org_ownership_status",
        "recipient_organisations",
        "ownership_status IN ('verified','inferred','unknown')",
    )
