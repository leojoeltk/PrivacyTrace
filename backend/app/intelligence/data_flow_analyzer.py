from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import DataFlow

EVIDENCE_RANK = {
    "unverified": 0,
    "data_storage_confirmed": 1,
    "tracking_detected": 2,
    "potential_pii_transmission": 3,
    "confirmed_pii_transmission": 4,
    "unauthorised_disclosure": 5,
}


def upsert_data_flow(
    db: Session,
    user_id: UUID,
    visit_id: UUID,
    site_domain_id: UUID,
    destination_domain_id: UUID,
    tracker_intel_id: UUID | None,
    resource_type: str,
    is_third_party: bool,
    observed_param_names: list[str],
    evidence_level: str,
    confidence_score: float,
    classification: str,
    observed_at: datetime,
) -> DataFlow:
    """
    Creates or updates a deduplicated website -> destination data flow record.
    Escalates evidence level monotonically without inflating duplicate detections.
    """
    existing = db.execute(
        select(DataFlow).where(
            DataFlow.visit_id == visit_id,
            DataFlow.destination_domain_id == destination_domain_id,
            DataFlow.resource_type == resource_type[:30],
        )
    ).scalar_one_or_none()

    if existing:
        existing.request_count += 1
        existing.last_seen_at = max(existing.last_seen_at, observed_at)
        existing.first_seen_at = min(existing.first_seen_at, observed_at)
        merged_params = sorted(set(existing.observed_param_names) | set(observed_param_names))[:40]
        existing.observed_param_names = merged_params
        if EVIDENCE_RANK.get(evidence_level, 0) > EVIDENCE_RANK.get(existing.evidence_level, 0):
            existing.evidence_level = evidence_level
        existing.confidence_score = max(existing.confidence_score, confidence_score)
        if tracker_intel_id and not existing.tracker_intel_id:
            existing.tracker_intel_id = tracker_intel_id
            existing.classification = classification
        db.flush()
        return existing

    flow = DataFlow(
        user_id=user_id,
        visit_id=visit_id,
        site_domain_id=site_domain_id,
        destination_domain_id=destination_domain_id,
        tracker_intel_id=tracker_intel_id,
        resource_type=resource_type[:30],
        is_third_party=is_third_party,
        request_count=1,
        observed_param_names=sorted(set(observed_param_names))[:40],
        evidence_level=evidence_level,
        confidence_score=confidence_score,
        classification=classification[:50],
        first_seen_at=observed_at,
        last_seen_at=observed_at,
    )
    db.add(flow)
    db.flush()
    return flow
