"""Phase 7 Privacy Rights, Data Removal, Evidence Vault, Verification & Follow-up models.

All personal/evidence records enforce strict user-level ownership (`user_id`).
Global curated organisation evidence may have `user_id = NULL`.
"""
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
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserPrivacyProfile(Base):
    """Per-user jurisdiction, reminder defaults, minor/guardian mode, and encrypted optional contact."""
    __tablename__ = "user_privacy_profiles"
    __table_args__ = (
        CheckConstraint(
            "default_reminder_interval_days BETWEEN 1 AND 180",
            name="ck_privacy_profile_reminder_days",
        ),
        CheckConstraint(
            "evidence_retention_days BETWEEN 7 AND 1825",
            name="ck_privacy_profile_retention_days",
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    jurisdiction: Mapped[str] = mapped_column(String(40), nullable=False, server_default="IN")
    default_reminder_interval_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="14")
    evidence_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="365")
    contact_email_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_minor_guardian_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    guardian_name_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class OrganisationEvidence(Base):
    """Evidence entries supporting organisation identification and data-handling claims."""
    __tablename__ = "organisation_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_category IN ("
            "'browser_metadata','cookie_metadata','storage_metadata',"
            "'user_provided','org_confirmed','unverified'"
            ")",
            name="ck_org_evidence_category",
        ),
        Index("idx_org_evidence_org", "organisation_id"),
        Index("idx_org_evidence_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    evidence_category: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.5")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserDomainOrgOverride(Base):
    """User-scoped manual correction linking an observed domain to a specific organisation."""
    __tablename__ = "user_domain_org_overrides"
    __table_args__ = (
        UniqueConstraint("user_id", "domain_id", name="uq_user_domain_org_override"),
        Index("idx_user_domain_org_override_org", "organisation_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PrivacyRequestEvent(Base):
    """Immutable timeline log for every state transition, approval, submission, and response."""
    __tablename__ = "privacy_request_events"
    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('user','system','official_api','mock_test')",
            name="ck_req_event_actor_type",
        ),
        Index("idx_req_event_request_time", "privacy_request_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    privacy_request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    old_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(20), nullable=False, server_default="user")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PrivacyRequestEvidence(Base):
    """Encrypted-at-rest Evidence Vault item (AES-256-GCM ciphertext in PostgreSQL BYTEA)."""
    __tablename__ = "privacy_request_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ("
            "'request_copy','submission_confirmation','email_receipt',"
            "'organisation_response','policy_snapshot','supporting_document','verification_note'"
            ")",
            name="ck_req_evidence_type",
        ),
        Index("idx_req_evidence_user", "user_id", "created_at"),
        Index("idx_req_evidence_req", "privacy_request_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    privacy_request_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=True
    )
    organisation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(128), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    redaction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    redaction_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class OrganisationResponse(Base):
    """Recorded response received from an organisation (manual entry or authenticated official API)."""
    __tablename__ = "organisation_responses"
    __table_args__ = (
        CheckConstraint(
            "response_type IN ("
            "'acknowledgement','identity_verification','in_progress',"
            "'deleted_claimed','partial_deletion','rejected','exception_notice','info_only'"
            ")",
            name="ck_org_resp_type",
        ),
        CheckConstraint(
            "source IN ('user_recorded','official_api','mock_test')",
            name="ck_org_resp_source",
        ),
        Index("idx_org_resp_request", "privacy_request_id", "response_date"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    privacy_request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    response_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False, server_default="user_recorded")
    response_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    summary_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    scope_claimed: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_categories_addressed: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    exceptions_mentioned: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    retention_reasons: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_request_evidence.id", ondelete="SET NULL"), nullable=True
    )
    is_test_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeletionVerification(Base):
    """Separate evidence-driven deletion verification outcome (Levels 0-5)."""
    __tablename__ = "deletion_verifications"
    __table_args__ = (
        CheckConstraint("verification_level BETWEEN 0 AND 5", name="ck_del_verif_level"),
        Index("idx_del_verif_req_time", "privacy_request_id", "evaluated_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    privacy_request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    verification_level: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    level_label: Mapped[str] = mapped_column(String(60), nullable=False)
    status_message: Mapped[str] = mapped_column(Text, nullable=False)
    scope_claimed: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_categories_addressed: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    exceptions_mentioned: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    backups_or_legal_retention_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    independent_verification_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    supporting_evidence_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    evaluated_by: Mapped[str] = mapped_column(String(40), nullable=False, server_default="system")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FollowUpReminder(Base):
    """Configurable follow-up reminders with optional verified legal deadline attribution."""
    __tablename__ = "follow_up_reminders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','sent','completed','dismissed','expired')",
            name="ck_followup_status",
        ),
        CheckConstraint(
            "reminder_type IN ('follow_up','overdue_check','expiry_alert')",
            name="ck_followup_type",
        ),
        Index("idx_followup_user_due", "user_id", "status", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    privacy_request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False
    )
    organisation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="14")
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="pending")
    reminder_type: Mapped[str] = mapped_column(String(30), nullable=False, server_default="follow_up")
    legal_deadline_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    legal_deadline_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_followup_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
