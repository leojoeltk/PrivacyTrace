"""Phase 7 Organisation Management & Third-Party Recipient Registry routers."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.vault_crypto import redact_sensitive_text, validate_safe_url
from app.models.domain import Domain
from app.models.governance import PrivacyRequest
from app.models.privacy_rights import OrganisationEvidence, UserDomainOrgOverride
from app.models.recipients import RecipientOrganisation, WebsiteRecipientRelationship
from app.models.telemetry import CookieMetadata, ThirdPartyRequest, WebsiteVisit
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.privacy_rights import (
    DomainOrgOverrideCreate,
    OrganisationCreate,
    OrganisationEvidenceCreate,
    OrganisationUpdate,
)
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["Phase 7 — Organisations & Recipients"])


def _visible_org_filter(user_id: UUID):
    """Users see global curated organisations plus only their own manually registered ones."""
    return or_(
        RecipientOrganisation.created_by_user_id.is_(None),
        RecipientOrganisation.created_by_user_id == user_id,
    )


def _serialize_org(org: RecipientOrganisation, domain_count: int = 0, observed_requests: int = 0) -> dict:
    return {
        "id": str(org.id),
        "name": org.name,
        "parent_organisation": org.parent_organisation,
        "legal_entity_name": org.legal_entity_name,
        "legal_entity_verified": bool(org.legal_entity_verified),
        "category": org.category,
        "service_description": org.service_description,
        "ownership_status": org.ownership_status,
        "ownership_evidence": org.ownership_evidence,
        "intelligence_source": org.intelligence_source,
        "official_website_url": org.official_website_url,
        "privacy_policy_url": org.privacy_policy_url,
        "privacy_policy_source": org.privacy_policy_source,
        "privacy_request_url": org.privacy_request_url,
        "privacy_contact_email": org.privacy_contact_email,
        "dpo_contact_info": org.dpo_contact_info,
        "consent_management_url": org.consent_management_url,
        "supported_api_type": org.supported_api_type,
        "supported_api_endpoint": org.supported_api_endpoint,
        "is_user_registered": bool(org.is_user_registered),
        "confidence_score": org.confidence_score,
        "known_domain_count": domain_count,
        "user_observed_requests": observed_requests,
        "last_verified_at": org.last_verified_at.isoformat() if org.last_verified_at else None,
        "updated_at": org.updated_at.isoformat() if org.updated_at else None,
    }


def _classify_recipient_tier(evidence_level: str) -> str:
    """Honest 3-tier classification required by Phase 7 Section 3."""
    if evidence_level == "confirmed_pii_transmission":
        return "direct_evidence_pii"
    if evidence_level == "potential_pii_transmission":
        return "potential_pii_transmission"
    return "tracking_observed"


@router.get("/organisations")
def list_organisations(
    search: str | None = Query(default=None, max_length=120),
    ownership_status: str | None = Query(default=None),
    only_observed: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(RecipientOrganisation).where(_visible_org_filter(current_user.id))
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                RecipientOrganisation.name.ilike(pat),
                RecipientOrganisation.parent_organisation.ilike(pat),
                RecipientOrganisation.legal_entity_name.ilike(pat),
            )
        )
    if ownership_status:
        stmt = stmt.where(RecipientOrganisation.ownership_status == ownership_status)

    orgs = db.execute(stmt.order_by(RecipientOrganisation.name.asc())).scalars().all()

    # Load user's domain overrides
    overrides = db.execute(
        select(UserDomainOrgOverride).where(UserDomainOrgOverride.user_id == current_user.id)
    ).scalars().all()
    override_by_org: dict[UUID, set[UUID]] = {}
    overridden_domains: set[UUID] = set()
    for ov in overrides:
        overridden_domains.add(ov.domain_id)
        override_by_org.setdefault(ov.organisation_id, set()).add(ov.domain_id)

    items = []
    for org in orgs:
        global_ids = set(
            db.execute(select(Domain.id).where(Domain.organisation_id == org.id)).scalars().all()
        )
        effective_ids = (global_ids - overridden_domains) | override_by_org.get(org.id, set())
        observed_requests = (
            int(
                db.execute(
                    select(func.coalesce(func.sum(WebsiteRecipientRelationship.total_requests), 0)).where(
                        WebsiteRecipientRelationship.user_id == current_user.id,
                        WebsiteRecipientRelationship.recipient_domain_id.in_(effective_ids),
                    )
                ).scalar_one()
            )
            if effective_ids
            else 0
        )
        if only_observed and observed_requests == 0:
            continue
        items.append(_serialize_org(org, len(effective_ids), observed_requests))

    items.sort(key=lambda x: (-x["user_observed_requests"], x["name"].lower()))
    return {"items": items, "total": len(items)}


@router.get("/organisations/{org_id}")
def get_organisation_investigation(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.execute(
        select(RecipientOrganisation).where(
            RecipientOrganisation.id == org_id,
            _visible_org_filter(current_user.id),
        )
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    # Effective domains (respecting user overrides)
    user_overrides = db.execute(
        select(UserDomainOrgOverride).where(UserDomainOrgOverride.user_id == current_user.id)
    ).scalars().all()
    overridden_out = {ov.domain_id for ov in user_overrides if ov.organisation_id != org.id}
    overridden_in = {ov.domain_id for ov in user_overrides if ov.organisation_id == org.id}

    global_doms = db.execute(select(Domain).where(Domain.organisation_id == org.id)).scalars().all()
    dom_map = {d.id: d for d in global_doms if d.id not in overridden_out}
    if overridden_in:
        extra_doms = db.execute(select(Domain).where(Domain.id.in_(overridden_in))).scalars().all()
        for d in extra_doms:
            dom_map[d.id] = d
    domains = sorted(dom_map.values(), key=lambda x: str(x.fqdn))
    domain_ids = [d.id for d in domains]

    SiteDomain = Domain.__table__.alias("org_inv_site")
    rel_rows = (
        db.execute(
            select(WebsiteRecipientRelationship, SiteDomain.c.fqdn.label("site_fqdn"))
            .join(SiteDomain, WebsiteRecipientRelationship.site_domain_id == SiteDomain.c.id)
            .where(
                WebsiteRecipientRelationship.user_id == current_user.id,
                WebsiteRecipientRelationship.recipient_domain_id.in_(domain_ids),
            )
            .order_by(desc(WebsiteRecipientRelationship.last_seen_at))
        ).all()
        if domain_ids
        else []
    )

    domain_lookup = {d.id: str(d.fqdn) for d in domains}
    total_reqs = sum(int(r.WebsiteRecipientRelationship.total_requests) for r in rel_rows)

    # Cookie metadata summary (NEVER raw cookie values!)
    cookie_summary = {"total_metadata_rows": 0, "third_party_count": 0, "persistent_count": 0}
    if domain_ids:
        c_rows = db.execute(
            select(
                func.count(CookieMetadata.id),
                func.count(CookieMetadata.id).filter(CookieMetadata.is_third_party.is_(True)),
                func.count(CookieMetadata.id).filter(CookieMetadata.is_session.is_(False)),
            )
            .join(WebsiteVisit, CookieMetadata.visit_id == WebsiteVisit.id)
            .where(
                WebsiteVisit.user_id == current_user.id,
                CookieMetadata.domain_id.in_(domain_ids),
            )
        ).one()
        cookie_summary = {
            "total_metadata_rows": int(c_rows[0] or 0),
            "third_party_count": int(c_rows[1] or 0),
            "persistent_count": int(c_rows[2] or 0),
        }

    # Organisation evidence entries (global + current user's own)
    ev_rows = db.execute(
        select(OrganisationEvidence)
        .where(
            OrganisationEvidence.organisation_id == org.id,
            or_(
                OrganisationEvidence.user_id.is_(None),
                OrganisationEvidence.user_id == current_user.id,
            ),
        )
        .order_by(desc(OrganisationEvidence.created_at))
    ).scalars().all()

    # Previous requests submitted/drafted by this user for this organisation
    prev_reqs = db.execute(
        select(PrivacyRequest)
        .where(
            PrivacyRequest.user_id == current_user.id,
            PrivacyRequest.organisation_id == org.id,
        )
        .order_by(desc(PrivacyRequest.created_at))
        .limit(20)
    ).scalars().all()

    evidence_by_category: dict[str, list[dict]] = {
        "browser_metadata": [],
        "cookie_metadata": [],
        "storage_metadata": [],
        "user_provided": [],
        "org_confirmed": [],
        "unverified": [],
    }
    if rel_rows:
        evidence_by_category["browser_metadata"].append(
            {
                "title": "Observed Browser Request Metadata",
                "summary": (
                    f"{total_reqs} request(s) observed across {len({r.site_fqdn for r in rel_rows})} "
                    f"parent website(s) to {len({r.WebsiteRecipientRelationship.recipient_domain_id for r in rel_rows})} domain(s)."
                ),
                "source": "chrome_mv3_webrequest_metadata",
            }
        )
    if cookie_summary["total_metadata_rows"] > 0:
        evidence_by_category["cookie_metadata"].append(
            {
                "title": "Accessible Cookie Metadata (values never read)",
                "summary": (
                    f"{cookie_summary['total_metadata_rows']} cookie metadata record(s) "
                    f"({cookie_summary['third_party_count']} third-party, {cookie_summary['persistent_count']} persistent)."
                ),
                "source": "chrome_cookies_api_metadata",
            }
        )
    for ev in ev_rows:
        evidence_by_category.setdefault(ev.evidence_category, []).append(
            {
                "id": str(ev.id),
                "title": ev.title,
                "summary": ev.summary,
                "source_url": ev.source_url,
                "confidence_score": ev.confidence_score,
                "verified_at": ev.verified_at.isoformat() if ev.verified_at else None,
                "created_at": ev.created_at.isoformat(),
                "is_user_entry": ev.user_id == current_user.id,
            }
        )

    evidence_by_category["unverified"].append(
        {
            "title": "Payload & Server-Side Processing Visibility Limit",
            "summary": (
                "Encrypted HTTPS request payloads, internal storage, downstream sharing, "
                "and actual retention cannot be observed from a browser extension."
            ),
            "source": "mv3_visibility_boundary",
        }
    )

    potential_categories = []
    if total_reqs > 0:
        potential_categories.append("Network metadata (IP, timestamp, referrer/domain)")
    if cookie_summary["total_metadata_rows"] > 0:
        potential_categories.append("Browser cookies / pseudonymous identifiers (metadata observed)")
    if any(r.WebsiteRecipientRelationship.evidence_level in ("potential_pii_transmission", "confirmed_pii_transmission") for r in rel_rows):
        potential_categories.append("Possible URL identifier parameters (verify directly with organisation)")

    return {
        **_serialize_org(org, len(domains), total_reqs),
        "domains": [
            {
                "id": str(d.id),
                "fqdn": str(d.fqdn),
                "category": d.category,
                "ownership_status": "manual" if d.id in overridden_in else d.ownership_status,
                "first_seen_at": d.first_seen_at.isoformat() if d.first_seen_at else None,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            }
            for d in domains
        ],
        "observations": [
            {
                "id": str(r.WebsiteRecipientRelationship.id),
                "domain_id": str(r.WebsiteRecipientRelationship.recipient_domain_id),
                "observed_domain": domain_lookup.get(r.WebsiteRecipientRelationship.recipient_domain_id, ""),
                "parent_website": str(r.site_fqdn),
                "total_requests": r.WebsiteRecipientRelationship.total_requests,
                "first_seen_at": r.WebsiteRecipientRelationship.first_seen_at.isoformat(),
                "last_seen_at": r.WebsiteRecipientRelationship.last_seen_at.isoformat(),
                "evidence_level": r.WebsiteRecipientRelationship.evidence_level,
                "classification": _classify_recipient_tier(r.WebsiteRecipientRelationship.evidence_level),
            }
            for r in rel_rows
        ],
        "cookie_metadata_summary": cookie_summary,
        "potential_data_categories": potential_categories,
        "evidence_by_category": evidence_by_category,
        "previous_requests": [
            {
                "id": str(pr.id),
                "reference_code": pr.reference_code,
                "request_type": pr.request_type,
                "status": pr.status,
                "submitted_at": pr.submitted_at.isoformat() if pr.submitted_at else None,
                "created_at": pr.created_at.isoformat(),
            }
            for pr in prev_reqs
        ],
    }


@router.post("/organisations", status_code=status.HTTP_201_CREATED)
def create_organisation(
    payload: OrganisationCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.execute(
        select(RecipientOrganisation).where(RecipientOrganisation.name == payload.name.strip())
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organisation with this name already exists.",
        )

    try:
        official_site = validate_safe_url(payload.official_website_url)
        policy_url = validate_safe_url(payload.privacy_policy_url)
        req_url = validate_safe_url(payload.privacy_request_url)
        cmp_url = validate_safe_url(payload.consent_management_url)
        api_endpoint = validate_safe_url(payload.supported_api_endpoint)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    org = RecipientOrganisation(
        name=payload.name.strip(),
        parent_organisation=payload.parent_organisation,
        legal_entity_name=payload.legal_entity_name,
        legal_entity_verified=payload.legal_entity_verified,
        category=payload.category,
        service_description=payload.service_description,
        ownership_status=payload.ownership_status,
        ownership_evidence=payload.ownership_evidence,
        intelligence_source=payload.intelligence_source,
        official_website_url=official_site,
        privacy_policy_url=policy_url,
        privacy_policy_source=payload.privacy_policy_source,
        privacy_request_url=req_url,
        privacy_contact_email=payload.privacy_contact_email.strip() if payload.privacy_contact_email else None,
        dpo_contact_info=payload.dpo_contact_info,
        consent_management_url=cmp_url,
        supported_api_type=payload.supported_api_type,
        supported_api_endpoint=api_endpoint,
        is_user_registered=True,
        created_by_user_id=current_user.id,
        confidence_score=payload.confidence_score,
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(org)
    db.flush()
    record_audit_event(
        db,
        action="organisation.created",
        user_id=current_user.id,
        resource_type="recipient_organisation",
        resource_id=str(org.id),
        client_ip=request.client.host if request.client else None,
        metadata={"ownership_status": org.ownership_status},
    )
    db.commit()
    db.refresh(org)
    return _serialize_org(org, 0, 0)


@router.patch("/organisations/{org_id}")
def update_organisation(
    org_id: UUID,
    payload: OrganisationUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.execute(
        select(RecipientOrganisation).where(
            RecipientOrganisation.id == org_id,
            _visible_org_filter(current_user.id),
        )
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    # Users may only edit organisations they registered, unless they are an admin.
    if org.created_by_user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the registering user or an administrator can modify global organisation metadata. Register a manual entry or use domain override instead.",
        )

    data = payload.model_dump(exclude_unset=True)
    for url_field in (
        "official_website_url",
        "privacy_policy_url",
        "privacy_request_url",
        "consent_management_url",
        "supported_api_endpoint",
    ):
        if url_field in data:
            try:
                data[url_field] = validate_safe_url(data[url_field])
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    for field, val in data.items():
        setattr(org, field, val)
    org.last_verified_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        action="organisation.updated",
        user_id=current_user.id,
        resource_type="recipient_organisation",
        resource_id=str(org.id),
        client_ip=request.client.host if request.client else None,
        metadata={"updated_fields": sorted(data.keys())},
    )
    db.commit()
    db.refresh(org)
    return _serialize_org(org)


@router.post("/organisations/{org_id}/evidence", status_code=status.HTTP_201_CREATED)
def add_organisation_evidence(
    org_id: UUID,
    payload: OrganisationEvidenceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.execute(
        select(RecipientOrganisation).where(
            RecipientOrganisation.id == org_id,
            _visible_org_filter(current_user.id),
        )
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    try:
        src = validate_safe_url(payload.source_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    clean_summary, _ = redact_sensitive_text(payload.summary)
    ev = OrganisationEvidence(
        organisation_id=org.id,
        user_id=current_user.id,
        evidence_category=payload.evidence_category,
        title=payload.title.strip(),
        summary=clean_summary,
        source_url=src,
        confidence_score=payload.confidence_score,
        verified_at=datetime.now(timezone.utc) if payload.evidence_category == "org_confirmed" else None,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {
        "id": str(ev.id),
        "organisation_id": str(ev.organisation_id),
        "evidence_category": ev.evidence_category,
        "title": ev.title,
        "summary": ev.summary,
        "source_url": ev.source_url,
        "confidence_score": ev.confidence_score,
        "created_at": ev.created_at.isoformat(),
    }


@router.post("/domains/{domain_id}/organisation-override")
def override_domain_organisation(
    domain_id: UUID,
    payload: DomainOrgOverrideCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User-scoped manual correction mapping a domain to a chosen organisation."""
    dom = db.execute(select(Domain).where(Domain.id == domain_id)).scalar_one_or_none()
    if not dom:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found.")
    org = db.execute(
        select(RecipientOrganisation).where(
            RecipientOrganisation.id == payload.organisation_id,
            _visible_org_filter(current_user.id),
        )
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    existing = db.execute(
        select(UserDomainOrgOverride).where(
            UserDomainOrgOverride.user_id == current_user.id,
            UserDomainOrgOverride.domain_id == domain_id,
        )
    ).scalar_one_or_none()
    if existing:
        existing.organisation_id = org.id
        existing.reason = payload.reason
    else:
        existing = UserDomainOrgOverride(
            user_id=current_user.id,
            domain_id=domain_id,
            organisation_id=org.id,
            reason=payload.reason,
        )
        db.add(existing)

    record_audit_event(
        db,
        action="domain.organisation_override",
        user_id=current_user.id,
        resource_type="domain",
        resource_id=str(domain_id),
        client_ip=request.client.host if request.client else None,
        metadata={"organisation_id": str(org.id)},
    )
    db.commit()
    return {"domain_id": str(domain_id), "organisation_id": str(org.id), "organisation_name": org.name}


@router.get("/recipients")
def list_recipients_registry(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
    classification: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Phase 7 Third-Party Recipient Registry reusing WebsiteRecipientRelationship observations."""
    SiteDomain = Domain.__table__.alias("reg_site")
    DestDomain = Domain.__table__.alias("reg_dest")

    stmt = (
        select(
            WebsiteRecipientRelationship,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
            DestDomain.c.id.label("dest_id"),
            DestDomain.c.organisation_id.label("global_org_id"),
            DestDomain.c.ownership_status.label("ownership_status"),
            DestDomain.c.intelligence_source.label("intel_source"),
        )
        .join(SiteDomain, WebsiteRecipientRelationship.site_domain_id == SiteDomain.c.id)
        .join(DestDomain, WebsiteRecipientRelationship.recipient_domain_id == DestDomain.c.id)
        .where(WebsiteRecipientRelationship.user_id == current_user.id)
    )
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(or_(DestDomain.c.fqdn.ilike(pat), SiteDomain.c.fqdn.ilike(pat)))
    if classification == "direct_evidence_pii":
        stmt = stmt.where(WebsiteRecipientRelationship.evidence_level == "confirmed_pii_transmission")
    elif classification == "potential_pii_transmission":
        stmt = stmt.where(WebsiteRecipientRelationship.evidence_level == "potential_pii_transmission")
    elif classification == "tracking_observed":
        stmt = stmt.where(
            WebsiteRecipientRelationship.evidence_level.notin_(
                ("confirmed_pii_transmission", "potential_pii_transmission")
            )
        )

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = db.execute(
        stmt.order_by(desc(WebsiteRecipientRelationship.last_seen_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    override_map = {
        ov.domain_id: ov.organisation_id
        for ov in db.execute(
            select(UserDomainOrgOverride).where(UserDomainOrgOverride.user_id == current_user.id)
        ).scalars().all()
    }
    needed_org_ids = set()
    for r in rows:
        oid = override_map.get(r.dest_id, r.global_org_id)
        if oid:
            needed_org_ids.add(oid)
    orgs_by_id = (
        {
            o.id: o
            for o in db.execute(
                select(RecipientOrganisation).where(
                    RecipientOrganisation.id.in_(needed_org_ids),
                    _visible_org_filter(current_user.id),
                )
            ).scalars().all()
        }
        if needed_org_ids
        else {}
    )

    items = []
    for r in rows:
        rel = r.WebsiteRecipientRelationship
        eff_org_id = override_map.get(r.dest_id, r.global_org_id)
        org = orgs_by_id.get(eff_org_id) if eff_org_id else None
        is_manual = r.dest_id in override_map
        items.append(
            {
                "id": str(rel.id),
                "domain_id": str(r.dest_id),
                "domain_name": str(r.dest_fqdn),
                "parent_website": str(r.site_fqdn),
                "first_detected_at": rel.first_seen_at.isoformat(),
                "last_detected_at": rel.last_seen_at.isoformat(),
                "observed_requests": rel.total_requests,
                "party_classification": "third_party",
                "evidence_level": rel.evidence_level,
                "classification": _classify_recipient_tier(rel.evidence_level),
                "is_known_tracker": rel.is_known_tracker,
                "organisation_id": str(org.id) if org else None,
                "organisation_name": org.name if org else None,
                "official_website_url": org.official_website_url if org else None,
                "privacy_policy_url": org.privacy_policy_url if org else None,
                "privacy_request_url": org.privacy_request_url if org else None,
                "privacy_contact_email": org.privacy_contact_email if org else None,
                "identification_status": "manual" if is_manual else r.ownership_status,
                "identification_confidence": 1.0 if is_manual else (org.confidence_score if org else 0.0),
                "identification_source": (
                    "user_manual_override" if is_manual else (r.intel_source or "unverified")
                ),
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/recipients/{recipient_id}/investigation")
def recipient_investigation_by_id(
    recipient_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Investigation view for a single WebsiteRecipientRelationship row."""
    rel = db.execute(
        select(WebsiteRecipientRelationship).where(
            WebsiteRecipientRelationship.id == recipient_id,
            WebsiteRecipientRelationship.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not rel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipient record not found.")

    site_dom = db.execute(select(Domain).where(Domain.id == rel.site_domain_id)).scalar_one()
    dest_dom = db.execute(select(Domain).where(Domain.id == rel.recipient_domain_id)).scalar_one()
    override = db.execute(
        select(UserDomainOrgOverride).where(
            UserDomainOrgOverride.user_id == current_user.id,
            UserDomainOrgOverride.domain_id == dest_dom.id,
        )
    ).scalar_one_or_none()
    org_id = override.organisation_id if override else dest_dom.organisation_id
    org = (
        db.execute(
            select(RecipientOrganisation).where(
                RecipientOrganisation.id == org_id,
                _visible_org_filter(current_user.id),
            )
        ).scalar_one_or_none()
        if org_id
        else None
    )

    recent_reqs = db.execute(
        select(ThirdPartyRequest)
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.destination_domain_id == dest_dom.id,
            WebsiteVisit.domain_id == site_dom.id,
        )
        .order_by(desc(ThirdPartyRequest.observed_at))
        .limit(40)
    ).scalars().all()

    return {
        "id": str(rel.id),
        "domain_id": str(dest_dom.id),
        "domain_name": str(dest_dom.fqdn),
        "parent_website": str(site_dom.fqdn),
        "observed_requests": rel.total_requests,
        "first_detected_at": rel.first_seen_at.isoformat(),
        "last_detected_at": rel.last_seen_at.isoformat(),
        "evidence_level": rel.evidence_level,
        "classification": _classify_recipient_tier(rel.evidence_level),
        "identification_status": "manual" if override else dest_dom.ownership_status,
        "organisation": _serialize_org(org) if org else None,
        "recent_observations": [
            {
                "id": str(r.id),
                "http_method": r.http_method,
                "resource_type": r.resource_type,
                "sanitized_path": r.sanitized_path,
                "query_param_names": r.query_param_names,
                "evidence_level": r.evidence_level,
                "confidence_score": r.confidence_score,
                "observed_at": r.observed_at.isoformat(),
            }
            for r in recent_reqs
        ],
        "observed_vs_unknown_note": (
            "Observed request metadata establishes network contact only. "
            "Encrypted HTTPS bodies and server-side processing cannot be verified from browser telemetry."
        ),
    }
