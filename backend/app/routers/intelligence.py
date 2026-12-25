from dataclasses import asdict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.intelligence.cookie_intelligence import analyze_cookies_metadata
from app.intelligence.domain_intelligence import analyze_domain
from app.intelligence.evidence_engine import build_evidence_dossier
from app.intelligence.ml_engine import train_and_evaluate_domain_classifier
from app.intelligence.risk_engine import get_user_risk_weights, save_user_risk_weights
from app.intelligence.tracker_intelligence import (
    DEFAULT_DISCONNECT_URL,
    get_tracker_intelligence_status,
    refresh_trackers_from_remote,
)
from app.models.domain import Domain
from app.models.intelligence import BehaviourBaseline, DataFlow, MlModelRegistry
from app.models.telemetry import CookieMetadata, WebsiteVisit
from app.models.user import User
from app.routers.deps import get_current_user
from app.services.audit_service import record_audit_event
from app.utils.domain_utils import normalize_hostname

router = APIRouter(prefix="/intelligence", tags=["Intelligence Engine"])


class TrackerRefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(default=DEFAULT_DISCONNECT_URL, max_length=500)


class RiskWeightsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weights: dict[str, float]


@router.get("/trackers/status")
def tracker_status(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_tracker_intelligence_status(db)


@router.post("/trackers/refresh")
def tracker_refresh(
    payload: TrackerRefreshRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log = refresh_trackers_from_remote(db, url=payload.url)
    record_audit_event(
        db,
        "intelligence.trackers.refresh",
        user_id=current_user.id,
        client_ip=request.client.host if request.client else None,
        metadata={"status": log.status, "added": log.domains_added, "updated": log.domains_updated},
    )
    db.commit()
    return {
        "source_name": log.source_name,
        "list_version": log.list_version,
        "domains_added": log.domains_added,
        "domains_updated": log.domains_updated,
        "status": log.status,
        "error_message": log.error_message,
    }


@router.get("/trackers/detected")
def list_detected_trackers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregates real user-observed trackers and unverified third-party domains."""
    from app.models.domain import TrackerIntelligence
    from app.models.intelligence import DataFlow

    rows = db.execute(
        select(
            Domain.fqdn,
            DataFlow.classification,
            TrackerIntelligence.tracker_name,
            TrackerIntelligence.owner_company,
            TrackerIntelligence.tracker_category,
            TrackerIntelligence.source_list,
            func.min(DataFlow.first_seen_at).label("first_seen"),
            func.max(DataFlow.last_seen_at).label("last_seen"),
            func.sum(DataFlow.request_count).label("observations"),
            func.bool_or(DataFlow.tracker_intel_id.is_not(None)).label("is_verified_tracker"),
        )
        .join(Domain, DataFlow.destination_domain_id == Domain.id)
        .outerjoin(TrackerIntelligence, DataFlow.tracker_intel_id == TrackerIntelligence.id)
        .where(DataFlow.user_id == current_user.id, DataFlow.is_third_party.is_(True))
        .group_by(
            Domain.fqdn,
            DataFlow.classification,
            TrackerIntelligence.tracker_name,
            TrackerIntelligence.owner_company,
            TrackerIntelligence.tracker_category,
            TrackerIntelligence.source_list,
        )
        .order_by(desc("observations"))
        .limit(200)
    ).all()

    return {
        "items": [
            {
                "domain": str(r.fqdn),
                "tracker_name": r.tracker_name,
                "organization": r.owner_company,
                "category": r.tracker_category or r.classification or "unknown",
                "detection_source": r.source_list or "unverified_3p_observation",
                "first_detected_at": r.first_seen.isoformat() if r.first_seen else None,
                "last_detected_at": r.last_seen.isoformat() if r.last_seen else None,
                "observations": int(r.observations or 0),
                "is_verified_tracker": bool(r.is_verified_tracker),
            }
            for r in rows
        ]
    }


@router.get("/analytics/overview")
def get_analytics_overview(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns real PostgreSQL time-series and category aggregates for Recharts analytics."""
    from datetime import datetime, timedelta, timezone
    from app.models.analysis import DetectionEvent, PrivacyRiskAssessment

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # Website-wise latest risk scores
    latest_risk_sub = (
        select(
            PrivacyRiskAssessment.visit_id,
            func.max(PrivacyRiskAssessment.assessed_at).label("max_at"),
        )
        .group_by(PrivacyRiskAssessment.visit_id)
        .subquery()
    )
    site_risk_rows = db.execute(
        select(
            Domain.fqdn,
            func.max(PrivacyRiskAssessment.total_score).label("max_risk"),
            func.avg(PrivacyRiskAssessment.total_score).label("avg_risk"),
            func.count(func.distinct(WebsiteVisit.id)).label("visits"),
        )
        .join(WebsiteVisit, WebsiteVisit.domain_id == Domain.id)
        .join(latest_risk_sub, latest_risk_sub.c.visit_id == WebsiteVisit.id)
        .join(
            PrivacyRiskAssessment,
            (PrivacyRiskAssessment.visit_id == WebsiteVisit.id)
            & (PrivacyRiskAssessment.assessed_at == latest_risk_sub.c.max_at),
        )
        .where(WebsiteVisit.user_id == current_user.id, WebsiteVisit.started_at >= cutoff)
        .group_by(Domain.fqdn)
        .order_by(desc("max_risk"))
        .limit(12)
    ).all()

    # Daily trend of visits, 3P requests, trackers & avg risk
    day_expr = func.date_trunc("day", WebsiteVisit.started_at).label("day")
    trend_rows = db.execute(
        select(
            day_expr,
            func.count(WebsiteVisit.id).label("visits"),
            func.coalesce(func.sum(WebsiteVisit.third_party_count), 0).label("tp_requests"),
            func.coalesce(func.sum(WebsiteVisit.known_tracker_count), 0).label("trackers"),
        )
        .where(WebsiteVisit.user_id == current_user.id, WebsiteVisit.started_at >= cutoff)
        .group_by(day_expr)
        .order_by(day_expr)
    ).all()

    # Tracker category distribution (real detections)
    cat_rows = db.execute(
        select(DetectionEvent.category, func.count(DetectionEvent.id))
        .where(
            DetectionEvent.user_id == current_user.id,
            DetectionEvent.detected_at >= cutoff,
        )
        .group_by(DetectionEvent.category)
        .order_by(desc(func.count(DetectionEvent.id)))
    ).all()

    # Cookie stats breakdown (metadata only)
    cookie_rows = db.execute(
        select(
            func.count(CookieMetadata.id).label("total"),
            func.count(CookieMetadata.id).filter(CookieMetadata.is_third_party.is_(True)).label("third_party"),
            func.count(CookieMetadata.id).filter(CookieMetadata.is_session.is_(False)).label("persistent"),
            func.count(CookieMetadata.id).filter(CookieMetadata.same_site == "no_restriction").label("samesite_none"),
            func.count(CookieMetadata.id).filter(
                CookieMetadata.storage_type == "cookie", CookieMetadata.is_secure.is_(False)
            ).label("insecure"),
        )
        .join(WebsiteVisit, CookieMetadata.visit_id == WebsiteVisit.id)
        .where(WebsiteVisit.user_id == current_user.id, WebsiteVisit.started_at >= cutoff)
    ).one()

    return {
        "days": days,
        "website_risks": [
            {
                "domain": str(r.fqdn),
                "max_risk": int(r.max_risk or 0),
                "avg_risk": round(float(r.avg_risk or 0), 1),
                "visits": int(r.visits),
            }
            for r in site_risk_rows
        ],
        "daily_trends": [
            {
                "date": r.day.strftime("%Y-%m-%d"),
                "visits": int(r.visits),
                "third_party_requests": int(r.tp_requests),
                "trackers": int(r.trackers),
            }
            for r in trend_rows
        ],
        "tracker_categories": [
            {"category": str(cat), "count": int(cnt)} for cat, cnt in cat_rows
        ],
        "cookie_stats": {
            "total": int(cookie_rows.total or 0),
            "third_party": int(cookie_rows.third_party or 0),
            "persistent": int(cookie_rows.persistent or 0),
            "samesite_none": int(cookie_rows.samesite_none or 0),
            "insecure": int(cookie_rows.insecure or 0),
        },
    }


@router.get("/domains/{fqdn}")
def lookup_domain_intelligence(
    fqdn: str,
    first_party: str | None = Query(default=None, max_length=255),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(fqdn) > 255 or any(ch in fqdn for ch in ("/", "\\", " ", ";")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid domain name.")
    profile = analyze_domain(db, fqdn, first_party_hostname=first_party)
    return asdict(profile)


@router.get("/data-flows")
def list_data_flows(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    evidence_level: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    SiteDomain = Domain.__table__.alias("site_d")
    DestDomain = Domain.__table__.alias("dest_d")

    base = (
        select(
            DataFlow,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
        )
        .join(SiteDomain, DataFlow.site_domain_id == SiteDomain.c.id)
        .join(DestDomain, DataFlow.destination_domain_id == DestDomain.c.id)
        .where(DataFlow.user_id == current_user.id)
    )
    if evidence_level:
        base = base.where(DataFlow.evidence_level == evidence_level)

    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    rows = db.execute(
        base.order_by(desc(DataFlow.last_seen_at)).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": str(flow.id),
                "visit_id": str(flow.visit_id),
                "site_domain": str(site_fqdn),
                "destination_domain": str(dest_fqdn),
                "resource_type": flow.resource_type,
                "is_third_party": flow.is_third_party,
                "request_count": flow.request_count,
                "observed_param_names": flow.observed_param_names,
                "evidence_level": flow.evidence_level,
                "confidence_score": flow.confidence_score,
                "classification": flow.classification,
                "first_seen_at": flow.first_seen_at.isoformat(),
                "last_seen_at": flow.last_seen_at.isoformat(),
            }
            for flow, site_fqdn, dest_fqdn in rows
        ],
    }


@router.get("/cookies/analysis/{visit_id}")
def get_cookie_intelligence(
    visit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    visit = db.execute(
        select(WebsiteVisit).where(WebsiteVisit.id == visit_id, WebsiteVisit.user_id == current_user.id)
    ).scalar_one_or_none()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")

    rows = db.execute(
        select(CookieMetadata, Domain.fqdn)
        .join(Domain, CookieMetadata.domain_id == Domain.id)
        .where(CookieMetadata.visit_id == visit.id)
    ).all()
    records = [r[0] for r in rows]
    domain_map = {str(r[0].domain_id): str(r[1]) for r in rows}
    report = analyze_cookies_metadata(records, domain_names=domain_map)
    return asdict(report)


@router.get("/behaviour/{domain}")
def get_behaviour_baseline(
    domain: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    norm = normalize_hostname(domain)
    row = db.execute(
        select(BehaviourBaseline, Domain.fqdn)
        .join(Domain, BehaviourBaseline.domain_id == Domain.id)
        .where(BehaviourBaseline.user_id == current_user.id, Domain.fqdn == norm)
    ).first()
    if not row:
        return {"domain": norm, "status": "no_history", "sample_visit_count": 0}
    baseline, fqdn = row
    return {
        "domain": str(fqdn),
        "sample_visit_count": baseline.sample_visit_count,
        "avg_third_party_domains": round(baseline.avg_third_party_domains, 2),
        "avg_known_trackers": round(baseline.avg_known_trackers, 2),
        "avg_persistent_cookies": round(baseline.avg_persistent_cookies, 2),
        "seen_third_party_domains": baseline.seen_third_party_domains,
        "updated_at": baseline.updated_at.isoformat() if baseline.updated_at else None,
    }


@router.get("/risk-weights")
def read_risk_weights(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"weights": get_user_risk_weights(db, current_user.id)}


@router.put("/risk-weights")
def update_risk_weights(
    payload: RiskWeightsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved = save_user_risk_weights(db, current_user.id, payload.weights)
    return {"weights": saved}


@router.get("/evidence/{detection_id}")
def get_evidence_dossier(
    detection_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dossier = build_evidence_dossier(db, current_user.id, detection_id)
    if not dossier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Detection evidence not found.")
    return dossier


@router.post("/ml/evaluate")
def evaluate_ml_classifier(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record_audit_event(db, "intelligence.ml.evaluate", user_id=current_user.id)
    db.commit()
    return train_and_evaluate_domain_classifier(db)


@router.get("/ml/models")
def list_ml_models(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(MlModelRegistry).order_by(desc(MlModelRegistry.trained_at))).scalars().all()
    return [
        {
            "model_name": m.model_name,
            "version": m.version,
            "algorithm": m.algorithm,
            "dataset_provenance": m.dataset_provenance,
            "sample_count": m.sample_count,
            "metrics": m.metrics,
            "limitations": m.limitations,
            "is_active": m.is_active,
            "trained_at": m.trained_at.isoformat() if m.trained_at else None,
        }
        for m in rows
    ]
