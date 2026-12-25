"""Phase 7 Consent Management & Withdrawal router."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.vault_crypto import validate_safe_url
from app.models.domain import Domain
from app.models.governance import ConsentRecord
from app.models.recipients import RecipientOrganisation
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.privacy_rights import ConsentCreate, ConsentUpdate, ConsentWithdraw
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/consents", tags=["Phase 7 — Consent Management"])

WITHDRAWAL_NOTICE = (
    "Withdrawing consent requests that future optional processing stop, "
    "but it does NOT automatically delete personal data previously collected. "
    "Create a Personal Data Deletion Request to address historical records."
)


def _serialize_consent(c: ConsentRecord, org_name: str | None, org_cmp: str | None, domain_fqdn: str | None) -> dict:
    return {
        "id": str(c.id),
        "organisation_id": str(c.organisation_id) if c.organisation_id else None,
        "organisation_name": org_name,
        "domain_id": str(c.domain_id) if c.domain_id else None,
        "domain_fqdn": domain_fqdn,
        "purpose": c.purpose,
        "status": c.status,
        "source": c.source,
        "is_optional": c.is_optional,
        "settings_url": c.settings_url or org_cmp,
        "notes": c.notes,
        "consented_at": c.consented_at.isoformat() if c.consented_at else None,
        "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else None,
        "expires_at": c.expires_at.isoformat() if c.expires_at else None,
        "recorded_at": c.recorded_at.isoformat(),
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "withdrawal_notice": WITHDRAWAL_NOTICE,
    }


@router.get("")
def list_consents(
    status_filter: str | None = Query(default=None, alias="status"),
    organisation_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ConsentRecord).where(ConsentRecord.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(ConsentRecord.status == status_filter)
    if organisation_id:
        stmt = stmt.where(ConsentRecord.organisation_id == organisation_id)
    records = db.execute(stmt.order_by(desc(ConsentRecord.updated_at))).scalars().all()

    org_ids = {r.organisation_id for r in records if r.organisation_id}
    dom_ids = {r.domain_id for r in records if r.domain_id}
    orgs = (
        {o.id: o for o in db.execute(select(RecipientOrganisation).where(RecipientOrganisation.id.in_(org_ids))).scalars().all()}
        if org_ids
        else {}
    )
    doms = (
        {d.id: d.fqdn for d in db.execute(select(Domain).where(Domain.id.in_(dom_ids))).scalars().all()}
        if dom_ids
        else {}
    )

    items = [
        _serialize_consent(
            r,
            orgs[r.organisation_id].name if (r.organisation_id is not None and r.organisation_id in orgs) else None,
            orgs[r.organisation_id].consent_management_url
            if (r.organisation_id is not None and r.organisation_id in orgs)
            else None,
            doms.get(r.domain_id) if r.domain_id is not None else None,
        )
        for r in records
    ]
    return {"items": items, "total": len(items), "withdrawal_notice": WITHDRAWAL_NOTICE}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_consent(
    payload: ConsentCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.organisation_id and not payload.domain_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide either organisation_id or domain_id.",
        )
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
    dom = None
    if payload.domain_id:
        dom = db.execute(select(Domain).where(Domain.id == payload.domain_id)).scalar_one_or_none()
        if not dom:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found.")

    try:
        settings_url = validate_safe_url(payload.settings_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    now = datetime.now(timezone.utc)
    rec = ConsentRecord(
        user_id=current_user.id,
        organisation_id=org.id if org else (dom.organisation_id if dom else None),
        domain_id=dom.id if dom else None,
        purpose=payload.purpose.strip(),
        status=payload.status,
        source=payload.source,
        is_optional=payload.is_optional,
        settings_url=settings_url,
        notes=payload.notes,
        consented_at=payload.consented_at or (now if payload.status == "granted" else None),
        withdrawn_at=now if payload.status == "withdrawn" else None,
        expires_at=payload.expires_at,
    )
    db.add(rec)
    db.flush()
    record_audit_event(
        db,
        action="consent.recorded",
        user_id=current_user.id,
        resource_type="consent_record",
        resource_id=str(rec.id),
        client_ip=request.client.host if request.client else None,
        metadata={"status": rec.status, "purpose": rec.purpose},
    )
    db.commit()
    db.refresh(rec)
    return _serialize_consent(
        rec,
        org.name if org else None,
        org.consent_management_url if org else None,
        dom.fqdn if dom else None,
    )


@router.patch("/{consent_id}")
def update_consent(
    consent_id: UUID,
    payload: ConsentUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.id == consent_id,
            ConsentRecord.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent record not found.")

    data = payload.model_dump(exclude_unset=True)
    if "settings_url" in data:
        try:
            data["settings_url"] = validate_safe_url(data["settings_url"])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    for k, v in data.items():
        setattr(rec, k, v)
    if data.get("status") == "withdrawn" and not rec.withdrawn_at:
        rec.withdrawn_at = datetime.now(timezone.utc)
    if data.get("status") == "granted" and not rec.consented_at:
        rec.consented_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        action="consent.updated",
        user_id=current_user.id,
        resource_type="consent_record",
        resource_id=str(rec.id),
        client_ip=request.client.host if request.client else None,
        metadata={"status": rec.status},
    )
    db.commit()
    db.refresh(rec)
    return _serialize_consent(rec, None, None, None)


@router.post("/{consent_id}/withdraw")
def withdraw_consent(
    consent_id: UUID,
    payload: ConsentWithdraw,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.confirmed_by_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user confirmation is required to record consent withdrawal.",
        )
    rec = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.id == consent_id,
            ConsentRecord.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent record not found.")

    rec.status = "withdrawn"
    rec.withdrawn_at = datetime.now(timezone.utc)
    if payload.notes:
        rec.notes = f"{rec.notes}\nWithdrawal note: {payload.notes}".strip() if rec.notes else payload.notes

    org = (
        db.execute(select(RecipientOrganisation).where(RecipientOrganisation.id == rec.organisation_id)).scalar_one_or_none()
        if rec.organisation_id
        else None
    )
    record_audit_event(
        db,
        action="consent.withdrawn",
        user_id=current_user.id,
        resource_type="consent_record",
        resource_id=str(rec.id),
        client_ip=request.client.host if request.client else None,
        metadata={"purpose": rec.purpose},
    )
    db.commit()
    db.refresh(rec)
    return {
        **_serialize_consent(
            rec,
            org.name if org else None,
            org.consent_management_url if org else None,
            None,
        ),
        "automatic_deletion_performed": False,
        "recommended_next_step": (
            "Visit the organisation's consent management portal if available and/or submit a "
            "Personal Data Deletion Request for previously collected data."
        ),
    }
