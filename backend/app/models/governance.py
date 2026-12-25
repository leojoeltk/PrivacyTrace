from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PrivacyRequest(Base):
    __tablename__ = "privacy_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ("
            "'data_access','data_deletion','erasure','consent_withdrawal',"
            "'data_correction','opt_out','data_sharing_inquiry','complaint_report','consent_inquiry'"
            ")",
            name="ck_privacy_req_type",
        ),
        CheckConstraint(
            "status IN ("
            "'draft','awaiting_user_approval','ready_for_submission','submitted',"
            "'acknowledged','identity_verification_required','in_progress',"
            "'completed_org_reported','partially_completed','rejected','expired',"
            "'follow_up_required','approved','responded','resolved','closed'"
            ")",
            name="ck_privacy_req_status",
        ),
        CheckConstraint(
            "submission_method IN ('official_api','manual_portal','email_draft','recorded_manual')",
            name="ck_privacy_req_submission_method",
        ),
        Index("idx_privacy_req_user_status", "user_id", "status", "follow_up_due_at"),
        Index("idx_privacy_req_org", "organisation_id"),
        Index("idx_privacy_req_idem", "user_id", "idempotency_key"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    reference_code: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    organisation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True
    )
    target_domain_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="SET NULL"), nullable=True
    )
    detection_event_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("detection_events.id", ondelete="SET NULL"), nullable=True
    )
    request_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, server_default="draft")
    organization_name: Mapped[str] = mapped_column(String(200), nullable=False)
    recipient_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    official_target_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    jurisdiction: Mapped[str] = mapped_column(String(40), nullable=False, server_default="IN")
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_categories: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    contact_email_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_identifier_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_content: Mapped[str] = mapped_column(Text, nullable=False)
    pdf_storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    submission_method: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="manual_portal"
    )
    organisation_reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    user_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_update_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_redaction_applied: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    guardian_assisted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_test_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('granted','denied','withdrawn','unknown','expired','requires_verification')",
            name="ck_consent_status",
        ),
        Index("idx_consent_user_org", "user_id", "organisation_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=True
    )
    organisation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("recipient_organisations.id", ondelete="SET NULL"), nullable=True
    )
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="unknown")
    source: Mapped[str] = mapped_column(String(80), nullable=False, server_default="user_recorded")
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    settings_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("idx_audit_user_time", "user_id", "created_at"),
        Index("idx_audit_action_time", "action", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
