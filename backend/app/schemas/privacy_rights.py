"""Pydantic v2 schemas for Phase 7 Privacy Rights, Data Removal, Consent, Evidence Vault, Verification & Follow-ups."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

OwnershipStatus = Literal["verified", "inferred", "unknown", "manual"]
EvidenceCategory = Literal[
    "browser_metadata",
    "cookie_metadata",
    "storage_metadata",
    "user_provided",
    "org_confirmed",
    "unverified",
]
ConsentStatus = Literal[
    "unknown",
    "granted",
    "denied",
    "withdrawn",
    "expired",
    "requires_verification",
]
RequestType = Literal[
    "data_deletion",
    "erasure",
    "consent_withdrawal",
    "data_access",
    "data_correction",
    "opt_out",
    "data_sharing_inquiry",
    "complaint_report",
    "consent_inquiry",
]
RequestStatus = Literal[
    "draft",
    "awaiting_user_approval",
    "ready_for_submission",
    "submitted",
    "acknowledged",
    "identity_verification_required",
    "in_progress",
    "completed_org_reported",
    "partially_completed",
    "rejected",
    "expired",
    "follow_up_required",
]
SubmissionMethod = Literal["official_api", "manual_portal", "email_draft", "recorded_manual"]
ResponseType = Literal[
    "acknowledgement",
    "identity_verification",
    "in_progress",
    "deleted_claimed",
    "partial_deletion",
    "rejected",
    "exception_notice",
    "info_only",
]
EvidenceType = Literal[
    "request_copy",
    "submission_confirmation",
    "email_receipt",
    "organisation_response",
    "policy_snapshot",
    "supporting_document",
    "verification_note",
]
FollowUpStatus = Literal["pending", "sent", "completed", "dismissed", "expired"]
FollowUpType = Literal["follow_up", "overdue_check", "expiry_alert"]


# --- Organisations ---
class OrganisationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    parent_organisation: str | None = Field(default=None, max_length=150)
    legal_entity_name: str | None = Field(default=None, max_length=200)
    legal_entity_verified: bool = False
    category: str = Field(default="unknown", max_length=60)
    service_description: str | None = Field(default=None, max_length=2000)
    ownership_status: OwnershipStatus = "manual"
    ownership_evidence: str | None = Field(default=None, max_length=2000)
    intelligence_source: str = Field(default="user_manual_registration", max_length=100)
    official_website_url: str | None = Field(default=None, max_length=2048)
    privacy_policy_url: str | None = Field(default=None, max_length=2048)
    privacy_policy_source: str | None = Field(default=None, max_length=500)
    privacy_request_url: str | None = Field(default=None, max_length=2048)
    privacy_contact_email: str | None = Field(default=None, max_length=255)
    dpo_contact_info: str | None = Field(default=None, max_length=1000)
    consent_management_url: str | None = Field(default=None, max_length=2048)
    supported_api_type: Literal["official_api", "mock_test"] | None = None
    supported_api_endpoint: str | None = Field(default=None, max_length=2048)
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)


class OrganisationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    parent_organisation: str | None = Field(default=None, max_length=150)
    legal_entity_name: str | None = Field(default=None, max_length=200)
    legal_entity_verified: bool | None = None
    category: str | None = Field(default=None, max_length=60)
    service_description: str | None = Field(default=None, max_length=2000)
    ownership_status: OwnershipStatus | None = None
    ownership_evidence: str | None = Field(default=None, max_length=2000)
    official_website_url: str | None = Field(default=None, max_length=2048)
    privacy_policy_url: str | None = Field(default=None, max_length=2048)
    privacy_policy_source: str | None = Field(default=None, max_length=500)
    privacy_request_url: str | None = Field(default=None, max_length=2048)
    privacy_contact_email: str | None = Field(default=None, max_length=255)
    dpo_contact_info: str | None = Field(default=None, max_length=1000)
    consent_management_url: str | None = Field(default=None, max_length=2048)
    supported_api_type: Literal["official_api", "mock_test"] | None = None
    supported_api_endpoint: str | None = Field(default=None, max_length=2048)
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)


class OrganisationEvidenceCreate(BaseModel):
    evidence_category: EvidenceCategory
    title: str = Field(..., min_length=2, max_length=160)
    summary: str = Field(..., min_length=5, max_length=4000)
    source_url: str | None = Field(default=None, max_length=2048)
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)


class DomainOrgOverrideCreate(BaseModel):
    organisation_id: UUID
    reason: str | None = Field(default=None, max_length=1000)


# --- Consents ---
class ConsentCreate(BaseModel):
    organisation_id: UUID | None = None
    domain_id: UUID | None = None
    purpose: str = Field(..., min_length=2, max_length=100)
    status: ConsentStatus = "unknown"
    source: str = Field(default="user_recorded", max_length=80)
    is_optional: bool = True
    settings_url: str | None = Field(default=None, max_length=2048)
    notes: str | None = Field(default=None, max_length=2000)
    consented_at: datetime | None = None
    expires_at: datetime | None = None


class ConsentUpdate(BaseModel):
    status: ConsentStatus | None = None
    purpose: str | None = Field(default=None, min_length=2, max_length=100)
    source: str | None = Field(default=None, max_length=80)
    is_optional: bool | None = None
    settings_url: str | None = Field(default=None, max_length=2048)
    notes: str | None = Field(default=None, max_length=2000)
    expires_at: datetime | None = None


class ConsentWithdraw(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)
    confirmed_by_user: bool = Field(..., description="Explicit user confirmation required.")


# --- Privacy Profile ---
class PrivacyProfileUpdate(BaseModel):
    jurisdiction: str | None = Field(default=None, max_length=40)
    default_reminder_interval_days: int | None = Field(default=None, ge=1, le=180)
    evidence_retention_days: int | None = Field(default=None, ge=7, le=1825)
    contact_email: str | None = Field(default=None, max_length=255)
    is_minor_guardian_mode: bool | None = None
    guardian_name: str | None = Field(default=None, max_length=150)


# --- Privacy Requests ---
class PrivacyRequestCreate(BaseModel):
    organisation_id: UUID | None = None
    target_domain_id: UUID | None = None
    detection_event_id: UUID | None = None
    organization_name: str | None = Field(default=None, max_length=200)
    request_type: RequestType = "data_deletion"
    jurisdiction: str = Field(default="IN", max_length=40)
    purpose: str | None = Field(default=None, max_length=1000)
    data_categories: list[str] = Field(default_factory=list, max_length=25)
    contact_email: str | None = Field(default=None, max_length=255)
    account_identifier: str | None = Field(default=None, max_length=255)
    additional_explanation: str | None = Field(default=None, max_length=3000)
    generated_content: str | None = Field(default=None, max_length=12000)
    recipient_contact: str | None = Field(default=None, max_length=255)
    official_target_url: str | None = Field(default=None, max_length=2048)
    submission_method: SubmissionMethod = "manual_portal"
    guardian_assisted: bool = False
    reminder_interval_days: int | None = Field(default=None, ge=1, le=180)


class PrivacyRequestUpdate(BaseModel):
    status: RequestStatus | None = None
    generated_content: str | None = Field(default=None, max_length=12000)
    recipient_contact: str | None = Field(default=None, max_length=255)
    official_target_url: str | None = Field(default=None, max_length=2048)
    organisation_reference_number: str | None = Field(default=None, max_length=120)
    response_notes: str | None = Field(default=None, max_length=4000)
    follow_up_due_at: datetime | None = None
    submission_method: SubmissionMethod | None = None


class PrivacyRequestApprove(BaseModel):
    confirmed_by_user: bool
    guardian_confirmed: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class PrivacyRequestSubmit(BaseModel):
    submission_method: SubmissionMethod = "recorded_manual"
    confirmed_by_user: bool
    organisation_reference_number: str | None = Field(default=None, max_length=120)
    submitted_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=128)


class PrivacyRequestEventCreate(BaseModel):
    event_type: str = Field(..., min_length=2, max_length=50)
    new_status: RequestStatus | None = None
    summary: str = Field(..., min_length=3, max_length=2000)


class OrganisationResponseCreate(BaseModel):
    response_type: ResponseType
    response_date: datetime | None = None
    summary: str = Field(..., min_length=3, max_length=4000)
    scope_claimed: str | None = Field(default=None, max_length=1000)
    data_categories_addressed: list[str] = Field(default_factory=list, max_length=25)
    exceptions_mentioned: list[str] = Field(default_factory=list, max_length=25)
    retention_reasons: str | None = Field(default=None, max_length=2000)
    raw_reference_number: str | None = Field(default=None, max_length=120)
    evidence_id: UUID | None = None
    source: Literal["user_recorded", "official_api", "mock_test"] = "user_recorded"
    is_test_mock: bool = False


class VerificationEvaluateRequest(BaseModel):
    additional_evidence_reviewed: bool = False
    independent_verification_available: bool = False
    independent_verification_note: str | None = Field(default=None, max_length=2000)
    backups_or_legal_retention_note: str | None = Field(default=None, max_length=2000)
    supporting_evidence_ids: list[str] = Field(default_factory=list, max_length=20)


# --- Follow-ups ---
class FollowUpCreate(BaseModel):
    privacy_request_id: UUID
    due_at: datetime
    interval_days: int = Field(default=14, ge=1, le=180)
    reminder_type: FollowUpType = "follow_up"
    legal_deadline_source: str | None = Field(default=None, max_length=1000)
    legal_deadline_verified_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class FollowUpUpdate(BaseModel):
    status: FollowUpStatus | None = None
    due_at: datetime | None = None
    interval_days: int | None = Field(default=None, ge=1, le=180)
    legal_deadline_source: str | None = Field(default=None, max_length=1000)
    legal_deadline_verified_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
