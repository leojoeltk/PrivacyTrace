"""Separate Deletion Verification Engine (Levels 0–5).

Strict honesty guarantee:
- A completed request NEVER automatically proves every copy is gone.
- Level 3 ("Organisation Confirmed Deletion") ALWAYS explicitly states:
  "Organisation reported deletion. Independent verification is unavailable."
- Level 5 ("Independently Verified") is ONLY allowed when genuine independent
  verification evidence is explicitly provided.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models.governance import PrivacyRequest
from app.models.privacy_rights import OrganisationResponse

VERIFICATION_LABELS: dict[int, str] = {
    0: "Not Submitted",
    1: "Request Submitted",
    2: "Organisation Acknowledged",
    3: "Organisation Confirmed Deletion",
    4: "Additional Evidence Reviewed",
    5: "Independently Verified",
}

UNVERIFIED_ORG_REPORTED_MESSAGE = (
    "Organisation reported deletion. Independent verification is unavailable."
)


@dataclass
class VerificationEvaluation:
    verification_level: int
    level_label: str
    status_message: str
    scope_claimed: str | None
    data_categories_addressed: list[str]
    exceptions_mentioned: list[str]
    backups_or_legal_retention_note: str | None
    independent_verification_available: bool
    limitations: str


def evaluate_verification(
    req: PrivacyRequest,
    responses: list[OrganisationResponse],
    *,
    evidence_count: int = 0,
    additional_evidence_reviewed: bool = False,
    independent_verification_available: bool = False,
    independent_verification_note: str | None = None,
    backups_or_legal_retention_note: str | None = None,
) -> VerificationEvaluation:
    """Compute an honest, evidence-bound verification level from actual records."""
    latest_resp = max(responses, key=lambda r: r.response_date, default=None)

    scope_claimed = latest_resp.scope_claimed if latest_resp else None
    cats = list(latest_resp.data_categories_addressed or []) if latest_resp else []
    exceptions = list(latest_resp.exceptions_mentioned or []) if latest_resp else []
    retention_note = backups_or_legal_retention_note or (
        latest_resp.retention_reasons if latest_resp else None
    )

    if not req.submitted_at and req.status in ("draft", "awaiting_user_approval", "ready_for_submission"):
        return VerificationEvaluation(
            verification_level=0,
            level_label=VERIFICATION_LABELS[0],
            status_message="No request has been submitted yet. No deletion claim can be made.",
            scope_claimed=None,
            data_categories_addressed=[],
            exceptions_mentioned=[],
            backups_or_legal_retention_note=None,
            independent_verification_available=False,
            limitations="Request has not left draft/approval stage.",
        )

    has_deleted_claim = any(r.response_type == "deleted_claimed" for r in responses)
    has_partial = any(r.response_type == "partial_deletion" for r in responses)
    has_rejected = any(r.response_type == "rejected" for r in responses)
    has_ack = bool(req.acknowledged_at) or any(
        r.response_type in ("acknowledgement", "identity_verification", "in_progress", "exception_notice")
        for r in responses
    )

    # Determine base level strictly from real responses
    if has_deleted_claim:
        level = 3
        if additional_evidence_reviewed and evidence_count > 0:
            level = 4
        if independent_verification_available and independent_verification_note:
            level = 5
    elif has_partial or has_rejected or has_ack:
        level = 2
    else:
        level = 1

    # Enforce honest messages & limitations
    if level == 1:
        msg = "Request recorded as submitted; awaiting acknowledgement or response from the organisation."
        limitations = "No confirmation from the organisation has been recorded yet."
    elif level == 2:
        if has_rejected:
            msg = "Organisation responded with a rejection or refusal. Personal data was not confirmed deleted."
        elif has_partial:
            msg = "Organisation reported partial deletion only; retained records remain."
        else:
            msg = "Organisation acknowledged the request or requested verification. Deletion is not confirmed."
        limitations = (
            "Acknowledgement, partial completion, or rejection does not establish full deletion. "
            "Independent verification is unavailable."
        )
    elif level == 3:
        msg = UNVERIFIED_ORG_REPORTED_MESSAGE
        limitations = (
            "PRIVACYTRACE cannot inspect private company databases, backups, or downstream processors. "
            "This reflects only the organisation's reported statement."
        )
    elif level == 4:
        msg = (
            "Organisation reported deletion and supporting evidence was reviewed. "
            "Independent verification of private backend storage remains unavailable."
        )
        limitations = (
            "Reviewed documents/receipts strengthen the audit trail but cannot prove complete "
            "removal from backups, archives, or third-party processors."
        )
    else:  # level == 5
        msg = f"Independently verified based on documented external check: {independent_verification_note}"
        limitations = (
            "Applies strictly to the scope checked during independent verification; future "
            "backups or separate systems may still require monitoring."
        )

    if exceptions:
        limitations += f" Exceptions reported: {', '.join(exceptions)}."
    if retention_note:
        limitations += f" Retention note: {retention_note}"

    return VerificationEvaluation(
        verification_level=level,
        level_label=VERIFICATION_LABELS[level],
        status_message=msg,
        scope_claimed=scope_claimed,
        data_categories_addressed=cats,
        exceptions_mentioned=exceptions,
        backups_or_legal_retention_note=retention_note,
        independent_verification_available=(level == 5),
        limitations=limitations,
    )
