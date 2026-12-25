from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analysis import Alert, DetectionEvent, PrivacyRiskAssessment
from app.models.user import User

RISK_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def create_alert_if_eligible(
    db: Session,
    user: User,
    site_domain: str,
    destination_domain: str | None,
    detection: DetectionEvent,
    risk_category: str,
    risk_assessment: PrivacyRiskAssessment | None = None,
) -> Alert | None:
    """Creates a deduplicated alert strictly respecting user preferences and threshold."""
    prefs = user.alert_preferences or {}
    if not prefs.get("notifications_enabled", True):
        return None

    threshold = str(prefs.get("alert_threshold", "medium"))
    if RISK_RANK.get(risk_category, 1) < RISK_RANK.get(threshold, 2):
        return None

    muted = set(prefs.get("muted_categories", []))
    if detection.category in muted:
        return None

    cooldown_sec = max(30, min(3600, int(prefs.get("cooldown_seconds", 300))))
    dedup_key = f"{site_domain}|{destination_domain or site_domain}|{detection.rule_code}"[:200]
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=cooldown_sec)

    existing = db.execute(
        select(Alert.id).where(
            Alert.user_id == user.id,
            Alert.dedup_key == dedup_key,
            Alert.created_at >= cutoff,
        )
    ).scalar_one_or_none()
    if existing:
        return None

    title = f"[{risk_category.upper()}] {detection.rule_code.replace('_', ' ')} on {site_domain}"[:200]
    alert = Alert(
        user_id=user.id,
        detection_event_id=detection.id,
        risk_assessment_id=risk_assessment.id if risk_assessment else None,
        dedup_key=dedup_key,
        title=title,
        message=detection.summary,
        risk_category=risk_category,
        evidence_level=detection.evidence_level,
        status="unread",
    )
    db.add(alert)
    db.flush()
    return alert


def update_alert_status(
    db: Session,
    user_id: UUID,
    alert_id: UUID,
    new_status: str,
) -> Alert | None:
    alert = db.execute(
        select(Alert).where(Alert.id == alert_id, Alert.user_id == user_id)
    ).scalar_one_or_none()
    if not alert:
        return None
    alert.status = new_status
    if new_status in ("read", "dismissed", "escalated") and not alert.acknowledged_at:
        alert.acknowledged_at = datetime.now(timezone.utc)
    db.flush()
    return alert
