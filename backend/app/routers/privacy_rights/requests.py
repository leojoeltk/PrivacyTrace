"""Phase 7 Privacy Requests, Responses, Encrypted Evidence Vault, Deletion Verification & Follow-ups."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.vault_crypto import (
    decrypt_bytes,
    decrypt_text,
    encrypt_bytes,
    encrypt_text,
    redact_sensitive_text,
    sha256_hex,
    validate_evidence_upload,
    validate_safe_url,
)
from app.models.domain import Domain
from app.models.governance import PrivacyRequest
from app.models.privacy_rights import (
    DeletionVerification,
    FollowUpReminder,
    OrganisationResponse,
    PrivacyRequestEvent,
    PrivacyRequestEvidence,
    UserPrivacyProfile,
)
from app.models.recipients import RecipientOrganisation, WebsiteRecipientRelationship
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.privacy_rights import (
    FollowUpCreate,
    FollowUpUpdate,
    OrganisationResponseCreate,
    PrivacyProfileUpdate,
    PrivacyRequestApprove,
    PrivacyRequestCreate,
    PrivacyRequestEventCreate,
    PrivacyRequestSubmit,
    PrivacyRequestUpdate,
    VerificationEvaluateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.privacy_rights.jurisdictions import (
    REQUEST_TYPE_LABELS,
    generate_followup_template,
    generate_request_template,
    list_jurisdictions,
)
from app.services.privacy_rights.submission_service import (
    build_mailto_draft,
    submit_via_official_api,
)
from app.services.privacy_rights.verification_engine import evaluate_verification

router = APIRouter(tags=["Phase 7 — Privacy Requests, Vault & Verification"])


def _get_or_create_profile(db: Session, user_id: UUID) -> UserPrivacyProfile:
    prof = db.execute(
        select(UserPrivacyProfile).where(UserPrivacyProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not prof:
        prof = UserPrivacyProfile(user_id=user_id, jurisdiction="IN")
        db.add(prof)
        db.flush()
    return prof


def _log_event(
    db: Session,
    req: PrivacyRequest,
    user_id: UUID,
    event_type: str,
    summary: str,
    *,
    old_status: str | None = None,
    new_status: str | None = None,
    actor_type: str = "user",
    details: dict | None = None,
) -> None:
    db.add(
        PrivacyRequestEvent(
            privacy_request_id=req.id,
            user_id=user_id,
            event_type=event_type,
            old_status=old_status,
            new_status=new_status,
            actor_type=actor_type,
            summary=summary,
            details_json=details or {},
        )
    )


def _get_user_request(db: Session, req_id: UUID, user_id: UUID) -> PrivacyRequest:
    req = db.execute(
        select(PrivacyRequest).where(
            PrivacyRequest.id == req_id,
            PrivacyRequest.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Privacy request not found.")
    return req


def _serialize_request(
    req: PrivacyRequest,
    *,
    org: RecipientOrganisation | None = None,
    latest_verif: DeletionVerification | None = None,
    include_decrypted_fields: bool = False,
) -> dict:
    contact_email = None
    account_id = None
    if include_decrypted_fields:
        try:
            contact_email = decrypt_text(req.contact_email_encrypted, aad=str(req.user_id))
        except Exception:
            contact_email = None
        try:
            account_id = decrypt_text(req.account_identifier_encrypted, aad=str(req.user_id))
        except Exception:
            account_id = None

    subject = f"{REQUEST_TYPE_LABELS.get(req.request_type, 'Privacy Request')} — {req.organization_name}"
    mailto_url = build_mailto_draft(
        req.recipient_contact or (org.privacy_contact_email if org else None),
        subject,
        req.generated_content,
    )

    return {
        "id": str(req.id),
        "reference_code": req.reference_code,
        "organisation_id": str(req.organisation_id) if req.organisation_id else None,
        "organization_name": req.organization_name,
        "target_domain_id": str(req.target_domain_id) if req.target_domain_id else None,
        "request_type": req.request_type,
        "request_type_label": REQUEST_TYPE_LABELS.get(req.request_type, req.request_type),
        "status": req.status,
        "jurisdiction": req.jurisdiction,
        "purpose": req.purpose,
        "data_categories": req.data_categories or [],
        "recipient_contact": req.recipient_contact,
        "official_target_url": req.official_target_url or (org.privacy_request_url if org else None),
        "mailto_draft_url": mailto_url,
        "has_supported_api": bool(org and org.supported_api_type and org.supported_api_endpoint),
        "supported_api_type": org.supported_api_type if org else None,
        "contact_email": contact_email,
        "has_contact_email": bool(req.contact_email_encrypted),
        "account_identifier": account_id,
        "has_account_identifier": bool(req.account_identifier_encrypted),
        "generated_content": req.generated_content,
        "submission_method": req.submission_method,
        "organisation_reference_number": req.organisation_reference_number,
        "user_approved_at": req.user_approved_at.isoformat() if req.user_approved_at else None,
        "submitted_at": req.submitted_at.isoformat() if req.submitted_at else None,
        "acknowledged_at": req.acknowledged_at.isoformat() if req.acknowledged_at else None,
        "completed_at": req.completed_at.isoformat() if req.completed_at else None,
        "follow_up_due_at": req.follow_up_due_at.isoformat() if req.follow_up_due_at else None,
        "last_update_summary": req.last_update_summary,
        "response_notes": req.response_notes,
        "guardian_assisted": req.guardian_assisted,
        "is_test_mock": req.is_test_mock,
        "latest_verification": (
            {
                "verification_level": latest_verif.verification_level,
                "level_label": latest_verif.level_label,
                "status_message": latest_verif.status_message,
                "independent_verification_available": latest_verif.independent_verification_available,
                "evaluated_at": latest_verif.evaluated_at.isoformat(),
            }
            if latest_verif
            else None
        ),
        "created_at": req.created_at.isoformat(),
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


def _record_verification_snapshot(
    db: Session,
    req: PrivacyRequest,
    user_id: UUID,
    *,
    additional_evidence_reviewed: bool = False,
    independent_verification_available: bool = False,
    independent_verification_note: str | None = None,
    backups_or_legal_retention_note: str | None = None,
    supporting_evidence_ids: list[str] | None = None,
    evaluated_by: str = "system",
) -> DeletionVerification:
    responses = db.execute(
        select(OrganisationResponse).where(
            OrganisationResponse.privacy_request_id == req.id,
            OrganisationResponse.user_id == user_id,
        )
    ).scalars().all()
    ev_count = db.execute(
        select(func.count(PrivacyRequestEvidence.id)).where(
            PrivacyRequestEvidence.privacy_request_id == req.id,
            PrivacyRequestEvidence.user_id == user_id,
        )
    ).scalar_one()
    ev = evaluate_verification(
        req,
        list(responses),
        evidence_count=ev_count,
        additional_evidence_reviewed=additional_evidence_reviewed,
        independent_verification_available=independent_verification_available,
        independent_verification_note=independent_verification_note,
        backups_or_legal_retention_note=backups_or_legal_retention_note,
    )
    verif = DeletionVerification(
        privacy_request_id=req.id,
        user_id=user_id,
        verification_level=ev.verification_level,
        level_label=ev.level_label,
        status_message=ev.status_message,
        scope_claimed=ev.scope_claimed,
        data_categories_addressed=ev.data_categories_addressed,
        exceptions_mentioned=ev.exceptions_mentioned,
        backups_or_legal_retention_note=ev.backups_or_legal_retention_note,
        independent_verification_available=ev.independent_verification_available,
        supporting_evidence_ids=supporting_evidence_ids or [],
        limitations=ev.limitations,
        evaluated_by=evaluated_by,
    )
    db.add(verif)
    db.flush()
    return verif


# ============================================================
# OVERVIEW & PRIVACY PROFILE
# ============================================================
@router.get("/privacy-rights/overview")
def privacy_rights_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real PostgreSQL KPIs for the Privacy Rights & Data Removal Centre."""
    total_orgs = db.execute(
        select(func.count(RecipientOrganisation.id)).where(
            or_(
                RecipientOrganisation.created_by_user_id.is_(None),
                RecipientOrganisation.created_by_user_id == current_user.id,
            )
        )
    ).scalar_one()
    observed_dest_ids = select(func.distinct(WebsiteRecipientRelationship.recipient_domain_id)).where(
        WebsiteRecipientRelationship.user_id == current_user.id
    )
    orgs_requiring_investigation = db.execute(
        select(func.count(Domain.id)).where(
            Domain.id.in_(observed_dest_ids),
            or_(Domain.organisation_id.is_(None), Domain.ownership_status == "unknown"),
        )
    ).scalar_one()

    status_rows = db.execute(
        select(PrivacyRequest.status, func.count(PrivacyRequest.id))
        .where(PrivacyRequest.user_id == current_user.id)
        .group_by(PrivacyRequest.status)
    ).all()
    by_status = {s: c for s, c in status_rows}

    drafted = sum(by_status.get(s, 0) for s in ("draft", "awaiting_user_approval", "ready_for_submission"))
    submitted = sum(
        by_status.get(s, 0)
        for s in (
            "submitted",
            "acknowledged",
            "identity_verification_required",
            "in_progress",
            "completed_org_reported",
            "partially_completed",
            "rejected",
            "expired",
            "follow_up_required",
        )
    )
    awaiting_response = sum(
        by_status.get(s, 0)
        for s in ("submitted", "acknowledged", "identity_verification_required", "in_progress", "follow_up_required")
    )
    org_reported_deletions = by_status.get("completed_org_reported", 0)
    failed_or_rejected = by_status.get("rejected", 0) + by_status.get("expired", 0)

    # Latest verification per request
    latest_sub = (
        select(
            DeletionVerification.privacy_request_id,
            func.max(DeletionVerification.evaluated_at).label("max_at"),
        )
        .where(DeletionVerification.user_id == current_user.id)
        .group_by(DeletionVerification.privacy_request_id)
        .subquery()
    )
    independently_verified = db.execute(
        select(func.count(DeletionVerification.id))
        .join(
            latest_sub,
            (DeletionVerification.privacy_request_id == latest_sub.c.privacy_request_id)
            & (DeletionVerification.evaluated_at == latest_sub.c.max_at),
        )
        .where(
            DeletionVerification.user_id == current_user.id,
            DeletionVerification.verification_level == 5,
            DeletionVerification.independent_verification_available.is_(True),
        )
    ).scalar_one()

    pending_followups = db.execute(
        select(func.count(FollowUpReminder.id)).where(
            FollowUpReminder.user_id == current_user.id,
            FollowUpReminder.status == "pending",
        )
    ).scalar_one()
    vault_count = db.execute(
        select(func.count(PrivacyRequestEvidence.id)).where(
            PrivacyRequestEvidence.user_id == current_user.id
        )
    ).scalar_one()
    prof = _get_or_create_profile(db, current_user.id)
    db.commit()

    return {
        "total_identified_organisations": total_orgs,
        "organisations_requiring_investigation": orgs_requiring_investigation,
        "requests_drafted": drafted,
        "requests_submitted": submitted,
        "requests_awaiting_response": awaiting_response,
        "organisation_reported_deletions": org_reported_deletions,
        "independently_verified_outcomes": independently_verified,
        "failed_or_rejected_requests": failed_or_rejected,
        "pending_follow_ups": pending_followups,
        "evidence_vault_items": vault_count,
        "status_breakdown": by_status,
        "is_minor_guardian_mode": prof.is_minor_guardian_mode,
        "jurisdiction": prof.jurisdiction,
    }


@router.get("/privacy-profile")
def get_privacy_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_or_create_profile(db, current_user.id)
    db.commit()
    try:
        contact_email = decrypt_text(prof.contact_email_encrypted, aad=str(current_user.id))
    except Exception:
        contact_email = None
    try:
        guardian_name = decrypt_text(prof.guardian_name_encrypted, aad=str(current_user.id))
    except Exception:
        guardian_name = None

    return {
        "jurisdiction": prof.jurisdiction,
        "default_reminder_interval_days": prof.default_reminder_interval_days,
        "evidence_retention_days": prof.evidence_retention_days,
        "contact_email": contact_email,
        "has_contact_email": bool(prof.contact_email_encrypted),
        "is_minor_guardian_mode": prof.is_minor_guardian_mode,
        "guardian_name": guardian_name,
        "available_jurisdictions": list_jurisdictions(),
    }


@router.patch("/privacy-profile")
def update_privacy_profile(
    payload: PrivacyProfileUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_or_create_profile(db, current_user.id)
    data = payload.model_dump(exclude_unset=True)
    if "jurisdiction" in data and data["jurisdiction"]:
        prof.jurisdiction = data["jurisdiction"]
    if "default_reminder_interval_days" in data and data["default_reminder_interval_days"] is not None:
        prof.default_reminder_interval_days = data["default_reminder_interval_days"]
    if "evidence_retention_days" in data and data["evidence_retention_days"] is not None:
        prof.evidence_retention_days = data["evidence_retention_days"]
    if "is_minor_guardian_mode" in data and data["is_minor_guardian_mode"] is not None:
        prof.is_minor_guardian_mode = data["is_minor_guardian_mode"]
    if "contact_email" in data:
        prof.contact_email_encrypted = encrypt_text(data["contact_email"], aad=str(current_user.id))
    if "guardian_name" in data:
        prof.guardian_name_encrypted = encrypt_text(data["guardian_name"], aad=str(current_user.id))

    record_audit_event(
        db,
        action="privacy_profile.updated",
        user_id=current_user.id,
        resource_type="user_privacy_profile",
        resource_id=str(prof.id),
        client_ip=request.client.host if request.client else None,
        metadata={"updated_fields": sorted(data.keys())},
    )
    db.commit()
    return get_privacy_profile(current_user=current_user, db=db)


# ============================================================
# TEMPLATES (static route BEFORE /{req_id})
# ============================================================
@router.get("/privacy-requests/templates")
def preview_request_template(
    request_type: str = Query(default="data_deletion"),
    organisation_name: str = Query(default="[Organisation Name]", max_length=200),
    jurisdiction: str = Query(default="IN", max_length=40),
    observed_domain: str | None = Query(default=None, max_length=255),
    guardian_assisted: bool = Query(default=False),
    _current_user: User = Depends(get_current_user),
):
    tpl = generate_request_template(
        request_type=request_type,
        organisation_name=organisation_name,
        jurisdiction=jurisdiction,
        observed_domain=observed_domain,
        guardian_assisted=guardian_assisted,
    )
    return {
        **tpl,
        "available_jurisdictions": list_jurisdictions(),
        "request_types": [{"code": k, "label": v} for k, v in REQUEST_TYPE_LABELS.items()],
    }


# ============================================================
# PRIVACY REQUESTS CRUD & LIFECYCLE
# ============================================================
@router.get("/privacy-requests")
def list_privacy_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    request_type: str | None = Query(default=None),
    organisation_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PrivacyRequest).where(PrivacyRequest.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(PrivacyRequest.status == status_filter)
    if request_type:
        stmt = stmt.where(PrivacyRequest.request_type == request_type)
    if organisation_id:
        stmt = stmt.where(PrivacyRequest.organisation_id == organisation_id)
    rows = db.execute(stmt.order_by(desc(PrivacyRequest.updated_at))).scalars().all()

    org_ids = {r.organisation_id for r in rows if r.organisation_id}
    orgs = (
        {o.id: o for o in db.execute(select(RecipientOrganisation).where(RecipientOrganisation.id.in_(org_ids))).scalars().all()}
        if org_ids
        else {}
    )
    items = []
    for r in rows:
        latest_v = db.execute(
            select(DeletionVerification)
            .where(
                DeletionVerification.privacy_request_id == r.id,
                DeletionVerification.user_id == current_user.id,
            )
            .order_by(desc(DeletionVerification.evaluated_at))
            .limit(1)
        ).scalar_one_or_none()
        items.append(
            _serialize_request(
                r,
                org=orgs.get(r.organisation_id) if r.organisation_id is not None else None,
                latest_verif=latest_v,
                include_decrypted_fields=False,
            )
        )
    return {"items": items, "total": len(items)}


@router.post("/privacy-requests", status_code=status.HTTP_201_CREATED)
def create_privacy_request(
    payload: PrivacyRequestCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = None
    if payload.organisation_id:
        org = db.execute(
            select(RecipientOrganisation).where(
                RecipientOrganisation.id == payload.organisation_id,
                or_(
                    RecipientOrganisation.created_by_user_id.is_(None),
                    RecipientOrganisation.created_by_user_id == current_user.id,
                ),
            )
        ).scalar_one_or_none()
        if not org:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    org_name = (payload.organization_name or (org.name if org else "")).strip()
    if not org_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide either organisation_id or organization_name.",
        )

    observed_domain = None
    if payload.target_domain_id:
        dom = db.execute(select(Domain).where(Domain.id == payload.target_domain_id)).scalar_one_or_none()
        if dom:
            observed_domain = dom.fqdn

    try:
        target_url = validate_safe_url(payload.official_target_url or (org.privacy_request_url if org else None))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    prof = _get_or_create_profile(db, current_user.id)
    guardian_mode = payload.guardian_assisted or prof.is_minor_guardian_mode

    if payload.generated_content and payload.generated_content.strip():
        body, _ = redact_sensitive_text(payload.generated_content.strip())
    else:
        tpl = generate_request_template(
            request_type=payload.request_type,
            organisation_name=org_name,
            jurisdiction=payload.jurisdiction or prof.jurisdiction,
            observed_domain=observed_domain,
            contact_email=payload.contact_email,
            account_identifier=payload.account_identifier,
            data_categories=payload.data_categories,
            purpose=payload.purpose,
            additional_explanation=payload.additional_explanation,
            guardian_assisted=guardian_mode,
        )
        body = tpl["body"]

    ref_code = f"PTR-{datetime.now(timezone.utc).year}-{secrets.token_hex(3).upper()}"
    idem = hashlib.sha256(
        f"{current_user.id}:{org.id if org else org_name}:{payload.request_type}:{secrets.token_hex(8)}".encode()
    ).hexdigest()

    req = PrivacyRequest(
        reference_code=ref_code,
        user_id=current_user.id,
        organisation_id=org.id if org else None,
        target_domain_id=payload.target_domain_id,
        detection_event_id=payload.detection_event_id,
        request_type=payload.request_type,
        status="draft",
        organization_name=org_name,
        recipient_contact=payload.recipient_contact or (org.privacy_contact_email if org else None),
        official_target_url=target_url,
        jurisdiction=payload.jurisdiction or prof.jurisdiction,
        purpose=payload.purpose,
        data_categories=payload.data_categories,
        contact_email_encrypted=encrypt_text(payload.contact_email, aad=str(current_user.id)),
        account_identifier_encrypted=encrypt_text(payload.account_identifier, aad=str(current_user.id)),
        generated_content=body,
        submission_method=payload.submission_method,
        evidence_redaction_applied=True,
        idempotency_key=idem,
        guardian_assisted=guardian_mode,
    )
    db.add(req)
    db.flush()

    _log_event(
        db,
        req,
        current_user.id,
        "created",
        f"Draft {REQUEST_TYPE_LABELS.get(req.request_type, req.request_type)} created for {org_name}.",
        new_status="draft",
        details={"guardian_assisted": guardian_mode, "jurisdiction": req.jurisdiction},
    )
    verif = _record_verification_snapshot(db, req, current_user.id, evaluated_by="system")
    record_audit_event(
        db,
        action="privacy_request.created",
        user_id=current_user.id,
        resource_type="privacy_request",
        resource_id=str(req.id),
        client_ip=request.client.host if request.client else None,
        metadata={"request_type": req.request_type, "guardian_assisted": guardian_mode},
    )
    db.commit()
    db.refresh(req)
    return _serialize_request(req, org=org, latest_verif=verif, include_decrypted_fields=True)


@router.get("/privacy-requests/{req_id}")
def get_privacy_request_detail(
    req_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    org = (
        db.execute(select(RecipientOrganisation).where(RecipientOrganisation.id == req.organisation_id)).scalar_one_or_none()
        if req.organisation_id
        else None
    )
    events = db.execute(
        select(PrivacyRequestEvent)
        .where(
            PrivacyRequestEvent.privacy_request_id == req.id,
            PrivacyRequestEvent.user_id == current_user.id,
        )
        .order_by(PrivacyRequestEvent.created_at.asc())
    ).scalars().all()
    responses = db.execute(
        select(OrganisationResponse)
        .where(
            OrganisationResponse.privacy_request_id == req.id,
            OrganisationResponse.user_id == current_user.id,
        )
        .order_by(desc(OrganisationResponse.response_date))
    ).scalars().all()
    evidence = db.execute(
        select(PrivacyRequestEvidence)
        .where(
            PrivacyRequestEvidence.privacy_request_id == req.id,
            PrivacyRequestEvidence.user_id == current_user.id,
        )
        .order_by(desc(PrivacyRequestEvidence.created_at))
    ).scalars().all()
    verifs = db.execute(
        select(DeletionVerification)
        .where(
            DeletionVerification.privacy_request_id == req.id,
            DeletionVerification.user_id == current_user.id,
        )
        .order_by(desc(DeletionVerification.evaluated_at))
    ).scalars().all()
    followups = db.execute(
        select(FollowUpReminder)
        .where(
            FollowUpReminder.privacy_request_id == req.id,
            FollowUpReminder.user_id == current_user.id,
        )
        .order_by(FollowUpReminder.due_at.asc())
    ).scalars().all()

    return {
        **_serialize_request(
            req,
            org=org,
            latest_verif=verifs[0] if verifs else None,
            include_decrypted_fields=True,
        ),
        "events": [
            {
                "id": str(e.id),
                "event_type": e.event_type,
                "old_status": e.old_status,
                "new_status": e.new_status,
                "actor_type": e.actor_type,
                "summary": e.summary,
                "details": e.details_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "responses": [
            {
                "id": str(r.id),
                "response_type": r.response_type,
                "source": r.source,
                "response_date": r.response_date.isoformat(),
                "summary_redacted": r.summary_redacted,
                "scope_claimed": r.scope_claimed,
                "data_categories_addressed": r.data_categories_addressed,
                "exceptions_mentioned": r.exceptions_mentioned,
                "retention_reasons": r.retention_reasons,
                "raw_reference_number": r.raw_reference_number,
                "is_test_mock": r.is_test_mock,
                "created_at": r.created_at.isoformat(),
            }
            for r in responses
        ],
        "evidence": [
            {
                "id": str(ev.id),
                "evidence_type": ev.evidence_type,
                "title": ev.title,
                "original_filename": ev.original_filename,
                "content_type": ev.content_type,
                "size_bytes": ev.size_bytes,
                "sha256_hash": ev.sha256_hash,
                "redaction_count": ev.redaction_count,
                "redaction_notes": ev.redaction_notes,
                "retention_until": ev.retention_until.isoformat() if ev.retention_until else None,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in evidence
        ],
        "verifications": [
            {
                "id": str(v.id),
                "verification_level": v.verification_level,
                "level_label": v.level_label,
                "status_message": v.status_message,
                "scope_claimed": v.scope_claimed,
                "data_categories_addressed": v.data_categories_addressed,
                "exceptions_mentioned": v.exceptions_mentioned,
                "backups_or_legal_retention_note": v.backups_or_legal_retention_note,
                "independent_verification_available": v.independent_verification_available,
                "limitations": v.limitations,
                "evaluated_by": v.evaluated_by,
                "evaluated_at": v.evaluated_at.isoformat(),
            }
            for v in verifs
        ],
        "follow_ups": [
            {
                "id": str(f.id),
                "due_at": f.due_at.isoformat(),
                "interval_days": f.interval_days,
                "status": f.status,
                "reminder_type": f.reminder_type,
                "legal_deadline_source": f.legal_deadline_source,
                "notes": f.notes,
            }
            for f in followups
        ],
    }


@router.patch("/privacy-requests/{req_id}")
def update_privacy_request(
    req_id: UUID,
    payload: PrivacyRequestUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    data = payload.model_dump(exclude_unset=True)
    old_status = req.status

    if "official_target_url" in data:
        try:
            data["official_target_url"] = validate_safe_url(data["official_target_url"])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    if "generated_content" in data and data["generated_content"]:
        data["generated_content"], _ = redact_sensitive_text(data["generated_content"])
    if "response_notes" in data and data["response_notes"]:
        data["response_notes"], _ = redact_sensitive_text(data["response_notes"])

    # Never allow skipping user approval directly to "submitted" via PATCH
    if data.get("status") == "submitted" and not req.user_approved_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user approval (/approve) and submission (/submit) are required before marking a request submitted.",
        )

    for k, v in data.items():
        setattr(req, k, v)
    if "status" in data and data["status"] != old_status:
        _log_event(
            db,
            req,
            current_user.id,
            "status_updated",
            f"Status manually changed from '{old_status}' to '{req.status}'.",
            old_status=old_status,
            new_status=req.status,
        )
        req.last_update_summary = f"Status updated to {req.status}."

    record_audit_event(
        db,
        action="privacy_request.updated",
        user_id=current_user.id,
        resource_type="privacy_request",
        resource_id=str(req.id),
        client_ip=request.client.host if request.client else None,
        metadata={"updated_fields": sorted(data.keys())},
    )
    db.commit()
    db.refresh(req)
    return _serialize_request(req, include_decrypted_fields=True)


@router.post("/privacy-requests/{req_id}/approve")
def approve_privacy_request(
    req_id: UUID,
    payload: PrivacyRequestApprove,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.confirmed_by_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must explicitly confirm approval before this request can be submitted.",
        )
    req = _get_user_request(db, req_id, current_user.id)
    if req.guardian_assisted and not payload.guardian_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Guardian-assisted mode requires explicit parent/guardian confirmation before approving this request.",
        )
    old_status = req.status
    req.user_approved_at = datetime.now(timezone.utc)
    if req.status in ("draft", "awaiting_user_approval"):
        req.status = "ready_for_submission"
    req.last_update_summary = "Approved by user — ready for official submission."
    _log_event(
        db,
        req,
        current_user.id,
        "approved",
        payload.notes or "Explicit user approval recorded. Ready for submission.",
        old_status=old_status,
        new_status=req.status,
        details={"guardian_confirmed": payload.guardian_confirmed},
    )
    record_audit_event(
        db,
        action="privacy_request.approved",
        user_id=current_user.id,
        resource_type="privacy_request",
        resource_id=str(req.id),
        client_ip=request.client.host if request.client else None,
        metadata={"guardian_assisted": req.guardian_assisted},
    )
    db.commit()
    db.refresh(req)
    return _serialize_request(req, include_decrypted_fields=True)


@router.post("/privacy-requests/{req_id}/submit")
def submit_privacy_request(
    req_id: UUID,
    payload: PrivacyRequestSubmit,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    if not payload.confirmed_by_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required before submitting or recording submission.",
        )
    if not req.user_approved_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request must be explicitly approved (/approve) before submission.",
        )
    # Prevent accidental duplicate submission
    if req.submitted_at and req.status not in ("draft", "awaiting_user_approval", "ready_for_submission"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This request has already been submitted. Automated duplicate submissions are blocked.",
        )
    if payload.idempotency_key:
        dup = db.execute(
            select(PrivacyRequest).where(
                PrivacyRequest.user_id == current_user.id,
                PrivacyRequest.idempotency_key == payload.idempotency_key,
                PrivacyRequest.id != req.id,
            )
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate submission detected for this idempotency key.",
            )
        req.idempotency_key = payload.idempotency_key

    org = (
        db.execute(select(RecipientOrganisation).where(RecipientOrganisation.id == req.organisation_id)).scalar_one_or_none()
        if req.organisation_id
        else None
    )
    old_status = req.status
    req.submission_method = payload.submission_method
    now = datetime.now(timezone.utc)
    submission_result: dict | None = None

    if payload.submission_method == "official_api":
        try:
            contact_email = decrypt_text(req.contact_email_encrypted, aad=str(current_user.id))
        except Exception:
            contact_email = None
        try:
            acct_id = decrypt_text(req.account_identifier_encrypted, aad=str(current_user.id))
        except Exception:
            acct_id = None
        subject = f"{REQUEST_TYPE_LABELS.get(req.request_type, 'Privacy Request')} — {req.organization_name}"
        submission_result = submit_via_official_api(
            req,
            org,
            subject=subject,
            contact_email=contact_email,
            account_identifier=acct_id,
        )
        if not submission_result["ok"]:
            _log_event(
                db,
                req,
                current_user.id,
                "api_submission_failed",
                submission_result["message"],
                old_status=old_status,
                new_status=old_status,
                actor_type="mock_test" if submission_result["is_test_mock"] else "official_api",
                details={"error": submission_result["error"], "status_code": submission_result["status_code"]},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY
                if submission_result["error"] not in ("no_official_api", "mock_disabled", "approval_required")
                else status.HTTP_400_BAD_REQUEST,
                detail=submission_result["message"],
            )
        req.is_test_mock = bool(submission_result["is_test_mock"])
        if submission_result["organisation_reference_number"]:
            req.organisation_reference_number = submission_result["organisation_reference_number"]
        req.submitted_at = now
        actor = "mock_test" if req.is_test_mock else "official_api"
        summary = submission_result["message"]
    else:
        submitted_ts = payload.submitted_at or now
        req.submitted_at = submitted_ts
        if payload.organisation_reference_number:
            req.organisation_reference_number = payload.organisation_reference_number.strip()
        actor = "user"
        summary = (
            payload.notes
            or f"User recorded manual submission via {payload.submission_method.replace('_', ' ')}."
        )

    req.status = "submitted"
    prof = _get_or_create_profile(db, current_user.id)
    effective_submitted_at = req.submitted_at if req.submitted_at is not None else now
    req.follow_up_due_at = effective_submitted_at + timedelta(days=prof.default_reminder_interval_days)
    req.last_update_summary = summary

    _log_event(
        db,
        req,
        current_user.id,
        "submitted",
        summary,
        old_status=old_status,
        new_status="submitted",
        actor_type=actor,
        details={"method": req.submission_method, "is_test_mock": req.is_test_mock},
    )
    # Create configurable follow-up reminder (no invented legal deadline!)
    db.add(
        FollowUpReminder(
            user_id=current_user.id,
            privacy_request_id=req.id,
            organisation_id=req.organisation_id,
            due_at=req.follow_up_due_at,
            interval_days=prof.default_reminder_interval_days,
            status="pending",
            reminder_type="follow_up",
            notes="User-configured follow-up check (no unverified statutory deadline assumed).",
        )
    )
    verif = _record_verification_snapshot(db, req, current_user.id, evaluated_by="system")
    record_audit_event(
        db,
        action="privacy_request.submitted",
        user_id=current_user.id,
        resource_type="privacy_request",
        resource_id=str(req.id),
        client_ip=request.client.host if request.client else None,
        metadata={"method": req.submission_method, "is_test_mock": req.is_test_mock},
    )
    db.commit()
    db.refresh(req)
    return {
        **_serialize_request(req, org=org, latest_verif=verif, include_decrypted_fields=True),
        "submission_result": submission_result,
    }


@router.post("/privacy-requests/{req_id}/events", status_code=status.HTTP_201_CREATED)
def add_request_event(
    req_id: UUID,
    payload: PrivacyRequestEventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    clean_summary, _ = redact_sensitive_text(payload.summary)
    old_status = req.status
    if payload.new_status and payload.new_status != old_status:
        if payload.new_status == "submitted" and not req.user_approved_at:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot transition to 'submitted' before explicit approval.",
            )
        req.status = payload.new_status
        req.last_update_summary = clean_summary
    ev = PrivacyRequestEvent(
        privacy_request_id=req.id,
        user_id=current_user.id,
        event_type=payload.event_type,
        old_status=old_status,
        new_status=req.status if payload.new_status else None,
        actor_type="user",
        summary=clean_summary,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {
        "id": str(ev.id),
        "event_type": ev.event_type,
        "old_status": ev.old_status,
        "new_status": ev.new_status,
        "summary": ev.summary,
        "created_at": ev.created_at.isoformat(),
    }


# ============================================================
# ORGANISATION RESPONSES
# ============================================================
@router.get("/privacy-requests/{req_id}/responses")
def list_organisation_responses(
    req_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    rows = db.execute(
        select(OrganisationResponse)
        .where(
            OrganisationResponse.privacy_request_id == req.id,
            OrganisationResponse.user_id == current_user.id,
        )
        .order_by(desc(OrganisationResponse.response_date))
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(r.id),
                "response_type": r.response_type,
                "source": r.source,
                "response_date": r.response_date.isoformat(),
                "summary_redacted": r.summary_redacted,
                "scope_claimed": r.scope_claimed,
                "data_categories_addressed": r.data_categories_addressed,
                "exceptions_mentioned": r.exceptions_mentioned,
                "retention_reasons": r.retention_reasons,
                "raw_reference_number": r.raw_reference_number,
                "is_test_mock": r.is_test_mock,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/privacy-requests/{req_id}/responses", status_code=status.HTTP_201_CREATED)
def record_organisation_response(
    req_id: UUID,
    payload: OrganisationResponseCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    now = datetime.now(timezone.utc)
    resp_date = payload.response_date or now
    clean_summary, _ = redact_sensitive_text(payload.summary)
    clean_retention, _ = redact_sensitive_text(payload.retention_reasons) if payload.retention_reasons else ("", 0)

    org_resp = OrganisationResponse(
        privacy_request_id=req.id,
        user_id=current_user.id,
        response_type=payload.response_type,
        source=payload.source,
        response_date=resp_date,
        summary_redacted=clean_summary,
        scope_claimed=payload.scope_claimed,
        data_categories_addressed=payload.data_categories_addressed,
        exceptions_mentioned=payload.exceptions_mentioned,
        retention_reasons=clean_retention or None,
        raw_reference_number=payload.raw_reference_number,
        evidence_id=payload.evidence_id,
        is_test_mock=payload.is_test_mock or payload.source == "mock_test",
    )
    db.add(org_resp)
    db.flush()

    old_status = req.status
    status_map = {
        "acknowledgement": "acknowledged",
        "identity_verification": "identity_verification_required",
        "in_progress": "in_progress",
        "deleted_claimed": "completed_org_reported",
        "partial_deletion": "partially_completed",
        "rejected": "rejected",
        "exception_notice": "partially_completed",
    }
    if payload.response_type in status_map:
        req.status = status_map[payload.response_type]
    if payload.response_type == "acknowledgement" and not req.acknowledged_at:
        req.acknowledged_at = resp_date
    if payload.response_type == "deleted_claimed":
        req.completed_at = resp_date
    if payload.raw_reference_number:
        req.organisation_reference_number = payload.raw_reference_number
    req.last_update_summary = (
        f"[TEST MOCK] {clean_summary[:180]}" if org_resp.is_test_mock else clean_summary[:200]
    )

    _log_event(
        db,
        req,
        current_user.id,
        "organisation_response",
        f"Recorded organisation response ({payload.response_type}): {clean_summary[:240]}",
        old_status=old_status,
        new_status=req.status,
        actor_type="mock_test" if org_resp.is_test_mock else ("official_api" if payload.source == "official_api" else "user"),
        details={"is_test_mock": org_resp.is_test_mock, "response_type": payload.response_type},
    )
    verif = _record_verification_snapshot(
        db,
        req,
        current_user.id,
        backups_or_legal_retention_note=clean_retention or None,
        evaluated_by="system",
    )
    record_audit_event(
        db,
        action="privacy_request.response_recorded",
        user_id=current_user.id,
        resource_type="privacy_request",
        resource_id=str(req.id),
        client_ip=request.client.host if request.client else None,
        metadata={"response_type": payload.response_type, "verification_level": verif.verification_level},
    )
    db.commit()
    db.refresh(org_resp)
    return {
        "response_id": str(org_resp.id),
        "request_status": req.status,
        "is_test_mock": org_resp.is_test_mock,
        "verification": {
            "verification_level": verif.verification_level,
            "level_label": verif.level_label,
            "status_message": verif.status_message,
            "independent_verification_available": verif.independent_verification_available,
            "limitations": verif.limitations,
        },
    }


# ============================================================
# ENCRYPTED EVIDENCE VAULT
# ============================================================
@router.post("/privacy-requests/{req_id}/evidence", status_code=status.HTTP_201_CREATED)
async def upload_request_evidence(
    req_id: UUID,
    request: Request,
    file: UploadFile = File(...),
    evidence_type: str = Form(default="supporting_document"),
    title: str = Form(default="Supporting Evidence"),
    redaction_notes: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_types = {
        "request_copy",
        "submission_confirmation",
        "email_receipt",
        "organisation_response",
        "policy_snapshot",
        "supporting_document",
        "verification_note",
    }
    if evidence_type not in allowed_types:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid evidence_type.")

    req = _get_user_request(db, req_id, current_user.id)
    raw = await file.read()
    try:
        safe_name, safe_mime = validate_evidence_upload(
            file.filename or "evidence.txt",
            file.content_type,
            len(raw),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    redaction_count = 0
    if safe_mime.startswith("text/") or safe_mime in ("application/json", "message/rfc822"):
        try:
            decoded = raw.decode("utf-8", errors="replace")
            redacted, redaction_count = redact_sensitive_text(decoded)
            raw = redacted.encode("utf-8")
        except Exception:
            pass

    digest = sha256_hex(raw)
    encrypted = encrypt_bytes(raw, aad=str(current_user.id).encode("utf-8"))
    prof = _get_or_create_profile(db, current_user.id)
    retention_until = datetime.now(timezone.utc) + timedelta(days=prof.evidence_retention_days)

    ev = PrivacyRequestEvidence(
        user_id=current_user.id,
        privacy_request_id=req.id,
        organisation_id=req.organisation_id,
        evidence_type=evidence_type,
        title=(title.strip() or safe_name)[:200],
        original_filename=safe_name,
        content_type=safe_mime,
        size_bytes=len(raw),
        sha256_hash=digest,
        encrypted_blob=encrypted,
        redaction_notes=redaction_notes,
        redaction_count=redaction_count,
        retention_until=retention_until,
    )
    db.add(ev)
    db.flush()

    _log_event(
        db,
        req,
        current_user.id,
        "evidence_uploaded",
        f"Encrypted evidence stored in vault: {ev.title} ({ev.evidence_type}).",
        details={"redaction_count": redaction_count, "size_bytes": ev.size_bytes},
    )
    record_audit_event(
        db,
        action="evidence_vault.uploaded",
        user_id=current_user.id,
        resource_type="privacy_request_evidence",
        resource_id=str(ev.id),
        client_ip=request.client.host if request.client else None,
        metadata={"evidence_type": ev.evidence_type, "redaction_count": redaction_count},
    )
    db.commit()
    db.refresh(ev)
    return {
        "id": str(ev.id),
        "privacy_request_id": str(ev.privacy_request_id),
        "evidence_type": ev.evidence_type,
        "title": ev.title,
        "original_filename": ev.original_filename,
        "content_type": ev.content_type,
        "size_bytes": ev.size_bytes,
        "sha256_hash": ev.sha256_hash,
        "redaction_count": ev.redaction_count,
        "encrypted_at_rest": True,
        "retention_until": ev.retention_until.isoformat() if ev.retention_until else None,
        "created_at": ev.created_at.isoformat(),
    }


@router.get("/privacy-requests/{req_id}/evidence")
def list_request_evidence(
    req_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    rows = db.execute(
        select(PrivacyRequestEvidence)
        .where(
            PrivacyRequestEvidence.privacy_request_id == req.id,
            PrivacyRequestEvidence.user_id == current_user.id,
        )
        .order_by(desc(PrivacyRequestEvidence.created_at))
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(ev.id),
                "evidence_type": ev.evidence_type,
                "title": ev.title,
                "original_filename": ev.original_filename,
                "content_type": ev.content_type,
                "size_bytes": ev.size_bytes,
                "sha256_hash": ev.sha256_hash,
                "redaction_count": ev.redaction_count,
                "redaction_notes": ev.redaction_notes,
                "encrypted_at_rest": True,
                "retention_until": ev.retention_until.isoformat() if ev.retention_until else None,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in rows
        ]
    }


@router.get("/evidence-vault")
def list_all_vault_items(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(PrivacyRequestEvidence)
        .where(PrivacyRequestEvidence.user_id == current_user.id)
        .order_by(desc(PrivacyRequestEvidence.created_at))
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(ev.id),
                "privacy_request_id": str(ev.privacy_request_id) if ev.privacy_request_id else None,
                "organisation_id": str(ev.organisation_id) if ev.organisation_id else None,
                "evidence_type": ev.evidence_type,
                "title": ev.title,
                "original_filename": ev.original_filename,
                "content_type": ev.content_type,
                "size_bytes": ev.size_bytes,
                "sha256_hash": ev.sha256_hash,
                "redaction_count": ev.redaction_count,
                "encrypted_at_rest": True,
                "retention_until": ev.retention_until.isoformat() if ev.retention_until else None,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in rows
        ],
        "total": len(rows),
    }


@router.get("/evidence-vault/{evidence_id}/download")
def download_vault_item(
    evidence_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.execute(
        select(PrivacyRequestEvidence).where(
            PrivacyRequestEvidence.id == evidence_id,
            PrivacyRequestEvidence.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    try:
        plaintext = decrypt_bytes(ev.encrypted_blob, aad=str(current_user.id).encode("utf-8"))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evidence integrity check failed during decryption.",
        )

    record_audit_event(
        db,
        action="evidence_vault.downloaded",
        user_id=current_user.id,
        resource_type="privacy_request_evidence",
        resource_id=str(ev.id),
        client_ip=request.client.host if request.client else None,
    )
    db.commit()
    return Response(
        content=plaintext,
        media_type=ev.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{ev.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/evidence-vault/{evidence_id}", status_code=status.HTTP_200_OK)
def delete_vault_item(
    evidence_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permanently delete encrypted evidence from PRIVACYTRACE upon user request."""
    ev = db.execute(
        select(PrivacyRequestEvidence).where(
            PrivacyRequestEvidence.id == evidence_id,
            PrivacyRequestEvidence.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")

    ev_id_str = str(ev.id)
    db.delete(ev)
    record_audit_event(
        db,
        action="evidence_vault.deleted",
        user_id=current_user.id,
        resource_type="privacy_request_evidence",
        resource_id=ev_id_str,
        client_ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"deleted": True, "id": ev_id_str}


# ============================================================
# DELETION VERIFICATION ENGINE
# ============================================================
@router.post("/privacy-requests/{req_id}/verification", status_code=status.HTTP_201_CREATED)
def evaluate_request_verification(
    req_id: UUID,
    payload: VerificationEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    verif = _record_verification_snapshot(
        db,
        req,
        current_user.id,
        additional_evidence_reviewed=payload.additional_evidence_reviewed,
        independent_verification_available=payload.independent_verification_available,
        independent_verification_note=payload.independent_verification_note,
        backups_or_legal_retention_note=payload.backups_or_legal_retention_note,
        supporting_evidence_ids=payload.supporting_evidence_ids,
        evaluated_by="user_review",
    )
    _log_event(
        db,
        req,
        current_user.id,
        "verification_evaluated",
        f"Verification evaluated at Level {verif.verification_level} ({verif.level_label}).",
        details={"level": verif.verification_level},
    )
    db.commit()
    db.refresh(verif)
    return {
        "id": str(verif.id),
        "privacy_request_id": str(verif.privacy_request_id),
        "verification_level": verif.verification_level,
        "level_label": verif.level_label,
        "status_message": verif.status_message,
        "scope_claimed": verif.scope_claimed,
        "data_categories_addressed": verif.data_categories_addressed,
        "exceptions_mentioned": verif.exceptions_mentioned,
        "backups_or_legal_retention_note": verif.backups_or_legal_retention_note,
        "independent_verification_available": verif.independent_verification_available,
        "limitations": verif.limitations,
        "evaluated_at": verif.evaluated_at.isoformat(),
    }


@router.get("/privacy-requests/{req_id}/verification")
def get_request_verifications(
    req_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    rows = db.execute(
        select(DeletionVerification)
        .where(
            DeletionVerification.privacy_request_id == req.id,
            DeletionVerification.user_id == current_user.id,
        )
        .order_by(desc(DeletionVerification.evaluated_at))
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(v.id),
                "verification_level": v.verification_level,
                "level_label": v.level_label,
                "status_message": v.status_message,
                "scope_claimed": v.scope_claimed,
                "data_categories_addressed": v.data_categories_addressed,
                "exceptions_mentioned": v.exceptions_mentioned,
                "backups_or_legal_retention_note": v.backups_or_legal_retention_note,
                "independent_verification_available": v.independent_verification_available,
                "limitations": v.limitations,
                "evaluated_by": v.evaluated_by,
                "evaluated_at": v.evaluated_at.isoformat(),
            }
            for v in rows
        ]
    }


# ============================================================
# FOLLOW-UP CENTRE
# ============================================================
@router.get("/follow-ups")
def list_follow_ups(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FollowUpReminder).where(FollowUpReminder.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(FollowUpReminder.status == status_filter)
    rows = db.execute(stmt.order_by(FollowUpReminder.due_at.asc())).scalars().all()
    req_ids = {r.privacy_request_id for r in rows}
    reqs = (
        {p.id: p for p in db.execute(select(PrivacyRequest).where(PrivacyRequest.id.in_(req_ids))).scalars().all()}
        if req_ids
        else {}
    )
    now = datetime.now(timezone.utc)
    items = []
    for f in rows:
        p = reqs.get(f.privacy_request_id)
        is_overdue = f.status == "pending" and f.due_at < now
        items.append(
            {
                "id": str(f.id),
                "privacy_request_id": str(f.privacy_request_id),
                "reference_code": p.reference_code if p else None,
                "organization_name": p.organization_name if p else None,
                "request_status": p.status if p else None,
                "due_at": f.due_at.isoformat(),
                "is_overdue": is_overdue,
                "interval_days": f.interval_days,
                "status": f.status,
                "reminder_type": f.reminder_type,
                "legal_deadline_source": f.legal_deadline_source,
                "legal_deadline_verified_at": (
                    f.legal_deadline_verified_at.isoformat() if f.legal_deadline_verified_at else None
                ),
                "notes": f.notes,
                "generated_followup_text": f.generated_followup_text,
                "completed_at": f.completed_at.isoformat() if f.completed_at else None,
            }
        )
    return {"items": items, "total": len(items)}


@router.post("/follow-ups", status_code=status.HTTP_201_CREATED)
def create_follow_up(
    payload: FollowUpCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, payload.privacy_request_id, current_user.id)
    fu_text = generate_followup_template(
        organisation_name=req.organization_name,
        request_type=req.request_type,
        reference_code=req.reference_code,
        org_reference_number=req.organisation_reference_number,
        submitted_date=req.submitted_at.strftime("%Y-%m-%d") if req.submitted_at else None,
    )
    f = FollowUpReminder(
        user_id=current_user.id,
        privacy_request_id=req.id,
        organisation_id=req.organisation_id,
        due_at=payload.due_at,
        interval_days=payload.interval_days,
        status="pending",
        reminder_type=payload.reminder_type,
        legal_deadline_source=payload.legal_deadline_source,
        legal_deadline_verified_at=payload.legal_deadline_verified_at,
        notes=payload.notes,
        generated_followup_text=fu_text,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return {
        "id": str(f.id),
        "privacy_request_id": str(f.privacy_request_id),
        "due_at": f.due_at.isoformat(),
        "interval_days": f.interval_days,
        "status": f.status,
        "generated_followup_text": f.generated_followup_text,
    }


@router.patch("/follow-ups/{followup_id}")
def update_follow_up(
    followup_id: UUID,
    payload: FollowUpUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    f = db.execute(
        select(FollowUpReminder).where(
            FollowUpReminder.id == followup_id,
            FollowUpReminder.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up reminder not found.")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(f, k, v)
    if data.get("status") == "completed" and not f.completed_at:
        f.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(f)
    return {
        "id": str(f.id),
        "status": f.status,
        "due_at": f.due_at.isoformat(),
        "completed_at": f.completed_at.isoformat() if f.completed_at else None,
    }


@router.post("/privacy-requests/{req_id}/followup-draft")
def generate_followup_draft_for_request(
    req_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_user_request(db, req_id, current_user.id)
    text = generate_followup_template(
        organisation_name=req.organization_name,
        request_type=req.request_type,
        reference_code=req.reference_code,
        org_reference_number=req.organisation_reference_number,
        submitted_date=req.submitted_at.strftime("%Y-%m-%d") if req.submitted_at else None,
    )
    mailto_url = build_mailto_draft(
        req.recipient_contact,
        f"Follow-up: {REQUEST_TYPE_LABELS.get(req.request_type, 'Privacy Request')} ({req.reference_code or ''})",
        text,
    )
    return {"draft_text": text, "mailto_draft_url": mailto_url}
