from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.intelligence.domain_intelligence import analyze_domain
from app.models.analysis import DetectionEvent, PrivacyRiskAssessment
from app.models.domain import Domain, TrackerIntelligence
from app.models.recipients import RecipientOrganisation, WebsiteRecipientRelationship
from app.models.telemetry import ThirdPartyRequest, WebsiteVisit
from app.models.user import User
from app.routers.deps import get_current_user
from app.utils.domain_utils import normalize_hostname

router = APIRouter(prefix="/recipients", tags=["Third-Party Recipient Intelligence"])


@router.get("/overview")
def recipients_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real aggregated KPIs for the Third-Party Recipients dashboard section."""
    dest_domain_ids = (
        select(func.distinct(ThirdPartyRequest.destination_domain_id))
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.is_third_party.is_(True),
        )
        .subquery()
    )

    total_unique_3p = int(
        db.execute(select(func.count()).select_from(dest_domain_ids)).scalar_one()
    )
    known_tracker_domains = int(
        db.execute(
            select(func.count(func.distinct(WebsiteRecipientRelationship.recipient_domain_id))).where(
                WebsiteRecipientRelationship.user_id == current_user.id,
                WebsiteRecipientRelationship.is_known_tracker.is_(True),
            )
        ).scalar_one()
    )
    identified_orgs = int(
        db.execute(
            select(func.count(func.distinct(Domain.organisation_id))).where(
                Domain.id.in_(select(dest_domain_ids)),
                Domain.organisation_id.is_not(None),
            )
        ).scalar_one()
    )
    unverified_domains = int(
        db.execute(
            select(func.count(Domain.id)).where(
                Domain.id.in_(select(dest_domain_ids)),
                Domain.ownership_status == "unknown",
            )
        ).scalar_one()
    )
    websites_contacting_3p = int(
        db.execute(
            select(func.count(func.distinct(WebsiteRecipientRelationship.site_domain_id))).where(
                WebsiteRecipientRelationship.user_id == current_user.id
            )
        ).scalar_one()
    )
    potential_pii = int(
        db.execute(
            select(func.count(ThirdPartyRequest.id))
            .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
            .where(
                WebsiteVisit.user_id == current_user.id,
                ThirdPartyRequest.is_third_party.is_(True),
                ThirdPartyRequest.evidence_level == "potential_pii_transmission",
            )
        ).scalar_one()
    )

    ev_rows = db.execute(
        select(ThirdPartyRequest.evidence_level, func.count(ThirdPartyRequest.id))
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.is_third_party.is_(True),
        )
        .group_by(ThirdPartyRequest.evidence_level)
    ).all()
    evidence_breakdown = {
        "tracking_detected": 0,
        "potential_pii_transmission": 0,
        "confirmed_pii_transmission": 0,
        "unverified": 0,
    }
    for lvl, cnt in ev_rows:
        evidence_breakdown[str(lvl)] = int(cnt)

    return {
        "total_unique_third_party_domains": total_unique_3p,
        "known_tracker_domains": known_tracker_domains,
        "identified_organisations": identified_orgs,
        "unverified_domains": unverified_domains,
        "websites_contacting_third_parties": websites_contacting_3p,
        "potential_pii_indicators": potential_pii,
        "evidence_breakdown": evidence_breakdown,
    }


@router.get("/requests")
def explore_third_party_requests(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
    site: str | None = Query(default=None, max_length=120),
    evidence_level: str | None = Query(default=None),
    resource_type: str | None = Query(default=None, max_length=30),
    grouped: bool = Query(default=False),
    sort_by: str = Query(default="observed_at", pattern="^(observed_at|destination|frequency)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Searchable, filterable, sortable Third-Party Request Explorer (flat or grouped by domain)."""
    SiteDomain = Domain.__table__.alias("req_site")
    DestDomain = Domain.__table__.alias("req_dest")

    if grouped:
        grp = (
            select(
                DestDomain.c.fqdn.label("destination_domain"),
                DestDomain.c.organization.label("organisation"),
                DestDomain.c.ownership_status.label("ownership_status"),
                DestDomain.c.category.label("category"),
                DestDomain.c.intelligence_source.label("intelligence_source"),
                func.count(ThirdPartyRequest.id).label("request_count"),
                func.count(func.distinct(SiteDomain.c.fqdn)).label("website_count"),
                func.min(ThirdPartyRequest.observed_at).label("first_seen"),
                func.max(ThirdPartyRequest.observed_at).label("last_seen"),
                func.max(ThirdPartyRequest.confidence_score).label("max_confidence"),
            )
            .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
            .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
            .join(DestDomain, ThirdPartyRequest.destination_domain_id == DestDomain.c.id)
            .where(
                WebsiteVisit.user_id == current_user.id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        )
        if search:
            pat = f"%{search.strip()}%"
            grp = grp.where(
                or_(DestDomain.c.fqdn.ilike(pat), DestDomain.c.organization.ilike(pat))
            )
        if site:
            grp = grp.where(SiteDomain.c.fqdn.ilike(f"%{site.strip()}%"))
        if evidence_level:
            grp = grp.where(ThirdPartyRequest.evidence_level == evidence_level)
        if resource_type:
            grp = grp.where(ThirdPartyRequest.resource_type == resource_type)

        grp = grp.group_by(
            DestDomain.c.fqdn,
            DestDomain.c.organization,
            DestDomain.c.ownership_status,
            DestDomain.c.category,
            DestDomain.c.intelligence_source,
        )
        total = int(db.execute(select(func.count()).select_from(grp.subquery())).scalar_one())
        order_col = (
            DestDomain.c.fqdn.asc()
            if sort_by == "destination"
            else desc("last_seen")
            if sort_by == "observed_at"
            else desc("request_count")
        )
        rows = db.execute(
            grp.order_by(order_col).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return {
            "grouped": True,
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [
                {
                    "destination_domain": str(r.destination_domain),
                    "organisation": r.organisation,
                    "ownership_status": r.ownership_status,
                    "category": r.category,
                    "intelligence_source": r.intelligence_source or "unverified",
                    "request_count": int(r.request_count),
                    "website_count": int(r.website_count),
                    "first_seen_at": r.first_seen.isoformat(),
                    "last_seen_at": r.last_seen.isoformat(),
                    "confidence_score": round(float(r.max_confidence or 0.3), 2),
                }
                for r in rows
            ],
        }

    base = (
        select(
            ThirdPartyRequest,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
            DestDomain.c.organization.label("org_name"),
            DestDomain.c.ownership_status.label("ownership_status"),
            DestDomain.c.category.label("category"),
            DestDomain.c.intelligence_source.label("intel_source"),
        )
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
        .join(DestDomain, ThirdPartyRequest.destination_domain_id == DestDomain.c.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.is_third_party.is_(True),
        )
    )
    if search:
        pat = f"%{search.strip()}%"
        base = base.where(
            or_(
                DestDomain.c.fqdn.ilike(pat),
                DestDomain.c.organization.ilike(pat),
                ThirdPartyRequest.sanitized_path.ilike(pat),
            )
        )
    if site:
        base = base.where(SiteDomain.c.fqdn.ilike(f"%{site.strip()}%"))
    if evidence_level:
        base = base.where(ThirdPartyRequest.evidence_level == evidence_level)
    if resource_type:
        base = base.where(ThirdPartyRequest.resource_type == resource_type)

    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    order_col = (
        DestDomain.c.fqdn.asc()
        if sort_by == "destination"
        else desc(ThirdPartyRequest.observed_at)
    )
    rows = db.execute(
        base.order_by(order_col).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "grouped": False,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": str(r.ThirdPartyRequest.id),
                "visit_id": str(r.ThirdPartyRequest.visit_id),
                "parent_website": str(r.site_fqdn),
                "destination_domain": str(r.dest_fqdn),
                "sanitized_url": f"https://{r.dest_fqdn}{r.ThirdPartyRequest.sanitized_path}",
                "initiator_domain": r.ThirdPartyRequest.initiator_domain,
                "http_method": r.ThirdPartyRequest.http_method,
                "resource_type": r.ThirdPartyRequest.resource_type,
                "status_code": r.ThirdPartyRequest.status_code,
                "query_param_names": r.ThirdPartyRequest.query_param_names,
                "indicator_count": len(r.ThirdPartyRequest.identifier_indicators or []),
                "evidence_level": r.ThirdPartyRequest.evidence_level,
                "confidence_score": r.ThirdPartyRequest.confidence_score,
                "tracker_category": r.category,
                "organisation": r.org_name,
                "ownership_status": r.ownership_status,
                "detection_source": r.intel_source or "browser_observation",
                "observed_at": r.ThirdPartyRequest.observed_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/domains/{domain}")
def investigate_recipient_domain(
    domain: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Complete Third-Party Recipient Investigation dossier distinguishing facts vs inferences."""
    fqdn = normalize_hostname(domain)
    dom = db.execute(select(Domain).where(Domain.fqdn == fqdn)).scalar_one_or_none()
    profile = analyze_domain(db, fqdn)

    if not dom:
        return {
            "domain": fqdn,
            "observed_by_user": False,
            "profile": profile.__dict__,
            "organisation": None,
            "total_requests": 0,
            "contacting_websites": [],
            "timeline": [],
            "evidence_events": [],
            "confirmed_facts": [],
            "inferred_information": [],
            "visibility_limitation": (
                "Encrypted HTTPS request payloads and server-side processing cannot be inspected under Chrome MV3."
            ),
        }

    org = (
        db.execute(
            select(RecipientOrganisation).where(RecipientOrganisation.id == dom.organisation_id)
        ).scalar_one_or_none()
        if dom.organisation_id
        else None
    )

    SiteDomain = Domain.__table__.alias("inv_site")
    req_rows = db.execute(
        select(ThirdPartyRequest, SiteDomain.c.fqdn.label("site_fqdn"))
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.destination_domain_id == dom.id,
        )
        .order_by(desc(ThirdPartyRequest.observed_at))
        .limit(100)
    ).all()

    rel_rows = db.execute(
        select(WebsiteRecipientRelationship, SiteDomain.c.fqdn.label("site_fqdn"))
        .join(SiteDomain, WebsiteRecipientRelationship.site_domain_id == SiteDomain.c.id)
        .where(
            WebsiteRecipientRelationship.user_id == current_user.id,
            WebsiteRecipientRelationship.recipient_domain_id == dom.id,
        )
        .order_by(desc(WebsiteRecipientRelationship.total_requests))
    ).all()

    det_rows = db.execute(
        select(DetectionEvent, SiteDomain.c.fqdn.label("site_fqdn"))
        .join(WebsiteVisit, DetectionEvent.visit_id == WebsiteVisit.id)
        .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
        .where(
            DetectionEvent.user_id == current_user.id,
            DetectionEvent.destination_domain_id == dom.id,
        )
        .order_by(desc(DetectionEvent.detected_at))
        .limit(50)
    ).all()

    total_reqs = sum(r[0].total_requests for r in rel_rows) or len(req_rows)
    first_seen = min((r[0].first_seen_at for r in rel_rows), default=None)
    last_seen = max((r[0].last_seen_at for r in rel_rows), default=None)

    confirmed_facts = [
        f"Domain '{fqdn}' was contacted {total_reqs} time(s) across {len(rel_rows)} monitored website(s)."
    ]
    if profile.is_known_tracker:
        confirmed_facts.append(
            f"Matched active tracker intelligence entry '{profile.tracker_name}' from {profile.intelligence_source}."
        )
    if org and org.ownership_status == "verified":
        confirmed_facts.append(
            f"Domain ownership attributed to {org.name} (verified via {org.intelligence_source})."
        )

    inferred_info = []
    if dom.ownership_status == "inferred" and org:
        inferred_info.append(
            f"Ownership by {org.name} is inferred from shared registrable domain ({dom.etld_plus_one}), not directly verified."
        )
    if not org:
        inferred_info.append(
            "Organisation ownership is unknown — no authoritative evidence links this domain to a verified company."
        )
    if not any(d.evidence_level == "confirmed_pii_transmission" for d, _ in det_rows):
        inferred_info.append(
            "No direct personal identifier literal was observed in accessible URL metadata; payload contents remain unverified."
        )

    # Calculate honest risk contribution from real DetectionEvent evidence
    risk_contribution = 0
    if profile.is_known_tracker:
        risk_contribution += min(24, (profile.tracker_severity or 5) * 2)
    if any(d.evidence_level == "confirmed_pii_transmission" for d, _ in det_rows):
        risk_contribution += 38
    elif any(d.evidence_level == "potential_pii_transmission" for d, _ in det_rows):
        risk_contribution += 20

    return {
        "domain": fqdn,
        "parent_domain": str(dom.etld_plus_one),
        "observed_by_user": len(req_rows) > 0 or len(rel_rows) > 0,
        "ownership_status": dom.ownership_status,
        "category": profile.category if profile.is_known_tracker else str(dom.category),
        "is_known_tracker": profile.is_known_tracker,
        "tracker_name": profile.tracker_name,
        "intelligence_source": profile.intelligence_source,
        "confidence_score": profile.detection_confidence,
        "organisation": (
            {
                "id": str(org.id),
                "name": org.name,
                "parent_organisation": org.parent_organisation,
                "ownership_status": org.ownership_status,
                "ownership_evidence": org.ownership_evidence,
                "service_description": org.service_description,
                "privacy_policy_url": org.privacy_policy_url,
                "last_verified_at": org.last_verified_at.isoformat() if org.last_verified_at else None,
            }
            if org
            else None
        ),
        "total_requests": int(total_reqs),
        "first_seen_at": first_seen.isoformat() if first_seen else None,
        "last_seen_at": last_seen.isoformat() if last_seen else None,
        "risk_contribution": min(100, risk_contribution),
        "contacting_websites": [
            {
                "site_domain": str(site_fqdn),
                "total_requests": rel.total_requests,
                "first_seen_at": rel.first_seen_at.isoformat(),
                "last_seen_at": rel.last_seen_at.isoformat(),
                "evidence_level": rel.evidence_level,
            }
            for rel, site_fqdn in rel_rows
        ],
        "timeline": [
            {
                "id": str(req.id),
                "site_domain": str(site_fqdn),
                "http_method": req.http_method,
                "resource_type": req.resource_type,
                "sanitized_path": req.sanitized_path,
                "query_param_names": req.query_param_names,
                "initiator_domain": req.initiator_domain,
                "evidence_level": req.evidence_level,
                "confidence_score": req.confidence_score,
                "observed_at": req.observed_at.isoformat(),
            }
            for req, site_fqdn in req_rows
        ],
        "evidence_events": [
            {
                "id": str(d.id),
                "site_domain": str(site_fqdn),
                "rule_code": d.rule_code,
                "evidence_level": d.evidence_level,
                "confidence_score": d.confidence_score,
                "detection_source": d.detection_source,
                "summary": d.summary,
                "detected_at": d.detected_at.isoformat(),
            }
            for d, site_fqdn in det_rows
        ],
        "confirmed_facts": confirmed_facts,
        "inferred_information": inferred_info,
        "visibility_limitation": (
            "Chrome MV3 exposes request URL metadata and accessible cookie flags only. "
            "Encrypted HTTPS bodies, session tokens, and server-side processing are never collected or inferred."
        ),
    }


@router.get("/organisations")
def list_organisations(
    search: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists identified recipient organisations and their observed domain footprint for this user."""
    base = select(RecipientOrganisation)
    if search:
        pat = f"%{search.strip()}%"
        base = base.where(
            or_(
                RecipientOrganisation.name.ilike(pat),
                RecipientOrganisation.parent_organisation.ilike(pat),
            )
        )
    orgs = db.execute(base.order_by(RecipientOrganisation.name.asc())).scalars().all()

    items = []
    for org in orgs:
        domain_ids = db.execute(
            select(Domain.id).where(Domain.organisation_id == org.id)
        ).scalars().all()
        observed_requests = (
            int(
                db.execute(
                    select(func.coalesce(func.sum(WebsiteRecipientRelationship.total_requests), 0)).where(
                        WebsiteRecipientRelationship.user_id == current_user.id,
                        WebsiteRecipientRelationship.recipient_domain_id.in_(domain_ids),
                    )
                ).scalar_one()
            )
            if domain_ids
            else 0
        )
        items.append(
            {
                "id": str(org.id),
                "name": org.name,
                "parent_organisation": org.parent_organisation,
                "category": org.category,
                "service_description": org.service_description,
                "ownership_status": org.ownership_status,
                "ownership_evidence": org.ownership_evidence,
                "intelligence_source": org.intelligence_source,
                "privacy_policy_url": org.privacy_policy_url,
                "confidence_score": org.confidence_score,
                "known_domain_count": len(domain_ids),
                "user_observed_requests": observed_requests,
                "last_verified_at": org.last_verified_at.isoformat() if org.last_verified_at else None,
            }
        )

    items.sort(key=lambda x: (-x["user_observed_requests"], x["name"].lower()))
    return {"items": items, "total": len(items)}


@router.get("/organisations/{org_id}")
def get_organisation_detail(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.execute(
        select(RecipientOrganisation).where(RecipientOrganisation.id == org_id)
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    domains = db.execute(
        select(Domain).where(Domain.organisation_id == org.id).order_by(Domain.fqdn.asc())
    ).scalars().all()
    domain_ids = [d.id for d in domains]
    rel_rows = (
        db.execute(
            select(
                WebsiteRecipientRelationship.recipient_domain_id,
                func.sum(WebsiteRecipientRelationship.total_requests).label("reqs"),
                func.count(func.distinct(WebsiteRecipientRelationship.site_domain_id)).label("sites"),
            )
            .where(
                WebsiteRecipientRelationship.user_id == current_user.id,
                WebsiteRecipientRelationship.recipient_domain_id.in_(domain_ids),
            )
            .group_by(WebsiteRecipientRelationship.recipient_domain_id)
        ).all()
        if domain_ids
        else []
    )
    stats_map = {str(r[0]): (int(r[1]), int(r[2])) for r in rel_rows}

    return {
        "id": str(org.id),
        "name": org.name,
        "parent_organisation": org.parent_organisation,
        "category": org.category,
        "service_description": org.service_description,
        "ownership_status": org.ownership_status,
        "ownership_evidence": org.ownership_evidence,
        "intelligence_source": org.intelligence_source,
        "privacy_policy_url": org.privacy_policy_url,
        "confidence_score": org.confidence_score,
        "last_verified_at": org.last_verified_at.isoformat() if org.last_verified_at else None,
        "domains": [
            {
                "fqdn": str(d.fqdn),
                "category": d.category,
                "ownership_status": d.ownership_status,
                "observed_requests": stats_map.get(str(d.id), (0, 0))[0],
                "contacting_sites": stats_map.get(str(d.id), (0, 0))[1],
            }
            for d in domains
        ],
    }


@router.get("/graph")
def recipient_relationship_graph(
    limit: int = Query(default=40, ge=5, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real 3-tier relationship graph: First-party Website -> Third-Party Domain -> Organisation."""
    SiteDomain = Domain.__table__.alias("g_site")
    DestDomain = Domain.__table__.alias("g_dest")

    rows = db.execute(
        select(
            WebsiteRecipientRelationship,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
            DestDomain.c.organization.label("org_name"),
            DestDomain.c.ownership_status.label("ownership_status"),
            DestDomain.c.organisation_id.label("org_id"),
        )
        .join(SiteDomain, WebsiteRecipientRelationship.site_domain_id == SiteDomain.c.id)
        .join(DestDomain, WebsiteRecipientRelationship.recipient_domain_id == DestDomain.c.id)
        .where(WebsiteRecipientRelationship.user_id == current_user.id)
        .order_by(desc(WebsiteRecipientRelationship.total_requests))
        .limit(limit)
    ).all()

    return {
        "edges": [
            {
                "site_domain": str(r.site_fqdn),
                "destination_domain": str(r.dest_fqdn),
                "organisation": r.org_name,
                "organisation_id": str(r.org_id) if r.org_id else None,
                "ownership_status": r.ownership_status,
                "total_requests": r.WebsiteRecipientRelationship.total_requests,
                "is_known_tracker": r.WebsiteRecipientRelationship.is_known_tracker,
                "category": r.WebsiteRecipientRelationship.latest_category,
                "evidence_level": r.WebsiteRecipientRelationship.evidence_level,
            }
            for r in rows
        ],
        "disclaimer": (
            "Graph displays real observed network connections only. "
            "Organisation nodes appear only where ownership evidence exists."
        ),
    }


@router.get("/history")
def recipient_history(
    site: str | None = Query(default=None, max_length=120),
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Historical site -> recipient relationship timeline (new arrivals, inactive, classification changes)."""
    SiteDomain = Domain.__table__.alias("h_site")
    DestDomain = Domain.__table__.alias("h_dest")
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    stale_cutoff = now - timedelta(days=7)

    base = (
        select(
            WebsiteRecipientRelationship,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
            DestDomain.c.organization.label("org_name"),
        )
        .join(SiteDomain, WebsiteRecipientRelationship.site_domain_id == SiteDomain.c.id)
        .join(DestDomain, WebsiteRecipientRelationship.recipient_domain_id == DestDomain.c.id)
        .where(
            WebsiteRecipientRelationship.user_id == current_user.id,
            WebsiteRecipientRelationship.last_seen_at >= cutoff,
        )
    )
    if site:
        base = base.where(SiteDomain.c.fqdn.ilike(f"%{site.strip()}%"))

    rows = db.execute(base.order_by(desc(WebsiteRecipientRelationship.last_seen_at)).limit(200)).all()
    recent_new_cutoff = now - timedelta(days=3)

    return {
        "days": days,
        "items": [
            {
                "site_domain": str(r.site_fqdn),
                "destination_domain": str(r.dest_fqdn),
                "organisation": r.org_name,
                "total_requests": r.WebsiteRecipientRelationship.total_requests,
                "first_seen_at": r.WebsiteRecipientRelationship.first_seen_at.isoformat(),
                "last_seen_at": r.WebsiteRecipientRelationship.last_seen_at.isoformat(),
                "is_known_tracker": r.WebsiteRecipientRelationship.is_known_tracker,
                "prev_category": r.WebsiteRecipientRelationship.prev_category,
                "latest_category": r.WebsiteRecipientRelationship.latest_category,
                "classification_changed": r.WebsiteRecipientRelationship.classification_changed,
                "evidence_level": r.WebsiteRecipientRelationship.evidence_level,
                "is_newly_appeared": r.WebsiteRecipientRelationship.first_seen_at >= recent_new_cutoff,
                "is_inactive_recently": r.WebsiteRecipientRelationship.last_seen_at < stale_cutoff,
            }
            for r in rows
        ],
    }


@router.get("/evidence")
def transmission_evidence_viewer(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    classification: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Evidence classification viewer strictly separating proof from unverified metadata."""
    SiteDomain = Domain.__table__.alias("ev_site")
    DestDomain = Domain.__table__.alias("ev_dest")

    base = (
        select(
            ThirdPartyRequest,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
            DestDomain.c.intelligence_source.label("intel_source"),
            DestDomain.c.organization.label("org_name"),
        )
        .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
        .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
        .join(DestDomain, ThirdPartyRequest.destination_domain_id == DestDomain.c.id)
        .where(
            WebsiteVisit.user_id == current_user.id,
            ThirdPartyRequest.is_third_party.is_(True),
        )
    )
    if classification:
        base = base.where(ThirdPartyRequest.evidence_level == classification)

    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    rows = db.execute(
        base.order_by(desc(ThirdPartyRequest.observed_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    def _limitation(level: str) -> str:
        if level == "confirmed_pii_transmission":
            return "Indicator matched observable URL metadata (value redacted locally); server-side retention is not visible."
        if level == "potential_pii_transmission":
            return "Parameter names or token patterns suggest personal data may be involved, but encrypted payloads are not visible."
        if level == "tracking_detected":
            return "Known tracking service was contacted; no direct personal identifier was observable in URL metadata."
        return "Insufficient observable metadata under Chrome MV3 to determine what data (if any) was transmitted."

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": str(r.ThirdPartyRequest.id),
                "parent_website": str(r.site_fqdn),
                "destination_domain": str(r.dest_fqdn),
                "organisation": r.org_name,
                "classification": r.ThirdPartyRequest.evidence_level,
                "confidence_score": r.ThirdPartyRequest.confidence_score,
                "detection_source": r.intel_source or "browser_request_metadata",
                "supporting_evidence": {
                    "resource_type": r.ThirdPartyRequest.resource_type,
                    "http_method": r.ThirdPartyRequest.http_method,
                    "query_param_names": r.ThirdPartyRequest.query_param_names,
                    "indicator_count": len(r.ThirdPartyRequest.identifier_indicators or []),
                    "initiator_domain": r.ThirdPartyRequest.initiator_domain,
                },
                "limitations": _limitation(r.ThirdPartyRequest.evidence_level),
                "observed_at": r.ThirdPartyRequest.observed_at.isoformat(),
            }
            for r in rows
        ],
    }
