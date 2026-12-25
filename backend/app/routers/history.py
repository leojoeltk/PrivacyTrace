from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.analysis import DetectionEvent
from app.models.domain import Domain
from app.models.telemetry import WebsiteVisit
from app.models.user import User
from app.repositories.telemetry_repo import TelemetryRepository
from app.routers.deps import get_current_user
from app.schemas.common import PaginatedResponse
from app.schemas.events import (
    DashboardSummaryOut,
    DetectionOut,
    RiskAssessmentOut,
    VisitDetailOut,
    VisitSummaryOut,
)

router = APIRouter(tags=["Website History & Detections"])


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = TelemetryRepository(db)
    return DashboardSummaryOut(**repo.get_dashboard_summary(current_user.id))


@router.get("/websites", response_model=PaginatedResponse[VisitSummaryOut])
def list_websites_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    domain: str | None = Query(default=None, max_length=120),
    risk: str | None = Query(default=None, pattern="^(low|medium|high|critical)$"),
    sort_by: str = Query(default="started_at", pattern="^(started_at|risk_score|trackers)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = TelemetryRepository(db)
    rows, total = repo.list_visits(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        domain_filter=domain,
        risk_filter=risk,
        sort_by=sort_by,
    )
    items = [
        VisitSummaryOut(
            id=visit.id,
            domain=fqdn,
            page_url_sanitized=visit.page_url_sanitized,
            started_at=visit.started_at,
            ended_at=visit.ended_at,
            third_party_count=visit.third_party_count,
            known_tracker_count=visit.known_tracker_count,
            cookies_count=cookies_count,
            risk_score=risk_row.total_score if risk_row else None,
            risk_category=risk_row.risk_category if risk_row else None,
        )
        for visit, fqdn, risk_row, cookies_count in rows
    ]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/visits/{visit_id}", response_model=VisitDetailOut)
def get_visit_detail(
    visit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = TelemetryRepository(db)
    detail = repo.get_visit_detail(current_user.id, visit_id)
    if not detail:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")

    visit = detail["visit"]
    risk = detail["latest_risk"]
    site_domain = detail["site_domain"]

    return VisitDetailOut(
        visit=VisitSummaryOut(
            id=visit.id,
            domain=site_domain,
            page_url_sanitized=visit.page_url_sanitized,
            started_at=visit.started_at,
            ended_at=visit.ended_at,
            third_party_count=visit.third_party_count,
            known_tracker_count=visit.known_tracker_count,
            cookies_count=detail["cookies_count"],
            risk_score=risk.total_score if risk else None,
            risk_category=risk.risk_category if risk else None,
        ),
        third_party_domains=detail["tp_domains"],
        cookies_count=detail["cookies_count"],
        third_party_cookies_count=detail["tp_cookies_count"],
        detections=[
            DetectionOut(
                id=d.id,
                visit_id=d.visit_id,
                site_domain=site_domain,
                destination_domain=dest_fqdn,
                rule_code=d.rule_code,
                category=d.category,
                detection_source=d.detection_source,
                evidence_level=d.evidence_level,
                confidence_score=d.confidence_score,
                summary=d.summary,
                evidence_payload=d.evidence_payload,
                detected_at=d.detected_at,
            )
            for d, dest_fqdn in detail["detections"]
        ],
        risk_assessment=RiskAssessmentOut.model_validate(risk) if risk else None,
    )


@router.get("/visits/{visit_id}/requests")
def get_visit_requests_timeline(
    visit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns sanitized outbound request metadata timeline for investigation view."""
    from app.models.telemetry import ThirdPartyRequest

    visit = db.execute(
        select(WebsiteVisit).where(WebsiteVisit.id == visit_id, WebsiteVisit.user_id == current_user.id)
    ).scalar_one_or_none()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")

    rows = db.execute(
        select(ThirdPartyRequest, Domain.fqdn)
        .join(Domain, ThirdPartyRequest.destination_domain_id == Domain.id)
        .where(ThirdPartyRequest.visit_id == visit.id)
        .order_by(desc(ThirdPartyRequest.observed_at))
        .limit(200)
    ).all()

    return {
        "visit_id": str(visit.id),
        "items": [
            {
                "id": str(req.id),
                "destination_domain": str(fqdn),
                "is_third_party": req.is_third_party,
                "http_method": req.http_method,
                "resource_type": req.resource_type,
                "sanitized_path": req.sanitized_path,
                "query_param_names": req.query_param_names,
                "indicator_count": len(req.identifier_indicators or []),
                "observed_at": req.observed_at.isoformat(),
            }
            for req, fqdn in rows
        ],
    }


@router.get("/detections", response_model=PaginatedResponse[DetectionOut])
def list_detections(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    evidence_level: str | None = Query(default=None),
    category: str | None = Query(default=None, max_length=40),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    SiteDomain = Domain.__table__.alias("site_domain")
    DestDomain = Domain.__table__.alias("dest_domain")

    base = (
        select(
            DetectionEvent,
            SiteDomain.c.fqdn.label("site_fqdn"),
            DestDomain.c.fqdn.label("dest_fqdn"),
        )
        .join(WebsiteVisit, DetectionEvent.visit_id == WebsiteVisit.id)
        .join(SiteDomain, WebsiteVisit.domain_id == SiteDomain.c.id)
        .outerjoin(DestDomain, DetectionEvent.destination_domain_id == DestDomain.c.id)
        .where(DetectionEvent.user_id == current_user.id)
    )
    if evidence_level:
        base = base.where(DetectionEvent.evidence_level == evidence_level)
    if category:
        base = base.where(DetectionEvent.category == category)

    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = db.execute(
        base.order_by(desc(DetectionEvent.detected_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        DetectionOut(
            id=d.id,
            visit_id=d.visit_id,
            site_domain=str(site_fqdn),
            destination_domain=str(dest_fqdn) if dest_fqdn else None,
            rule_code=d.rule_code,
            category=d.category,
            detection_source=d.detection_source,
            evidence_level=d.evidence_level,
            summary=d.summary,
            evidence_payload=d.evidence_payload,
            detected_at=d.detected_at,
        )
        for d, site_fqdn, dest_fqdn in rows
    ]
    return PaginatedResponse(items=items, total=int(total), page=page, page_size=page_size)
