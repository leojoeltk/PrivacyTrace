from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.analysis import DetectionEvent, PrivacyRiskAssessment
from app.models.domain import Domain
from app.models.telemetry import WebsiteVisit


def build_evidence_dossier(
    db: Session,
    user_id: UUID,
    detection_id: UUID,
) -> dict[str, Any] | None:
    """Produces a complete, auditable explanation record for a user's detection event."""
    det = db.execute(
        select(DetectionEvent).where(
            DetectionEvent.id == detection_id,
            DetectionEvent.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not det:
        return None

    visit = db.execute(
        select(WebsiteVisit).where(WebsiteVisit.id == det.visit_id)
    ).scalar_one()

    site_domain = str(
        db.execute(select(Domain.fqdn).where(Domain.id == visit.domain_id)).scalar_one()
    )
    dest_domain = (
        str(db.execute(select(Domain.fqdn).where(Domain.id == det.destination_domain_id)).scalar_one())
        if det.destination_domain_id
        else None
    )

    risk = db.execute(
        select(PrivacyRiskAssessment)
        .where(PrivacyRiskAssessment.visit_id == visit.id)
        .order_by(desc(PrivacyRiskAssessment.assessed_at))
        .limit(1)
    ).scalar_one_or_none()

    return {
        "detection_id": str(det.id),
        "visit_id": str(visit.id),
        "website": site_domain,
        "destination_domain": dest_domain,
        "rule_code": det.rule_code,
        "detection_category": det.category,
        "evidence_level": det.evidence_level,
        "evidence_description": det.summary,
        "evidence_source": det.detection_source,
        "confidence_score": det.confidence_score,
        "evidence_payload": det.evidence_payload,
        "ml_prediction": det.ml_prediction,
        "risk_score": risk.total_score if risk else None,
        "risk_category": risk.risk_category if risk else None,
        "risk_explanation": risk.reasons if risk else [],
        "visibility_limitation": (
            "Browser extension telemetry observes request metadata and accessible cookie flags only. "
            "Encrypted HTTPS bodies and server-side data processing are not visible."
        ),
        "timestamp": det.detected_at.isoformat(),
    }
