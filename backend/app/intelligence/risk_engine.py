from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import RiskScoringWeights

DEFAULT_RISK_WEIGHTS: dict[str, float] = {
    "tracker_domain": 1.0,
    "pii_evidence": 1.0,
    "cookie_hygiene": 1.0,
    "behaviour_anomaly": 1.0,
    "third_party_fanout": 0.5,  # Intentionally low so many benign 3P requests never trigger High
    "ml_anomaly": 1.0,
}

WEIGHT_LIMITS = (0.0, 2.5)


def get_user_risk_weights(db: Session, user_id: UUID) -> dict[str, float]:
    row = db.execute(
        select(RiskScoringWeights).where(RiskScoringWeights.user_id == user_id)
    ).scalar_one_or_none()
    if not row:
        return dict(DEFAULT_RISK_WEIGHTS)
    merged = dict(DEFAULT_RISK_WEIGHTS)
    for k, v in (row.weights or {}).items():
        if k in merged and isinstance(v, (int, float)):
            merged[k] = max(WEIGHT_LIMITS[0], min(WEIGHT_LIMITS[1], float(v)))
    return merged


def save_user_risk_weights(db: Session, user_id: UUID, incoming: dict[str, float]) -> dict[str, float]:
    sanitized = dict(DEFAULT_RISK_WEIGHTS)
    for k, v in incoming.items():
        if k in sanitized:
            sanitized[k] = max(WEIGHT_LIMITS[0], min(WEIGHT_LIMITS[1], round(float(v), 2)))

    row = db.execute(
        select(RiskScoringWeights).where(RiskScoringWeights.user_id == user_id)
    ).scalar_one_or_none()
    if row:
        row.weights = sanitized
    else:
        row = RiskScoringWeights(user_id=user_id, weights=sanitized)
        db.add(row)
    db.commit()
    return sanitized


@dataclass(frozen=True)
class RiskScoreResult:
    rule_score: int  # 0..70
    ml_anomaly_score: int  # 0..30
    total_score: int  # 0..100
    risk_category: str  # low | medium | high | critical
    reasons: list[dict[str, Any]]


def calculate_explainable_risk(
    distinct_tracker_domains: int,
    high_severity_tracker_domains: int,
    distinct_third_party_domains: int,
    has_confirmed_pii: bool,
    has_potential_pii: bool,
    third_party_persistent_samesite_none: int,
    insecure_sensitive_cookies: int,
    behaviour_anomaly_points: int,
    behaviour_anomalies: list[dict[str, Any]],
    ml_anomaly_score: int = 0,
    ml_explanation: str | None = None,
    weights: dict[str, float] | None = None,
) -> RiskScoreResult:
    """
    Explainable configurable weighted risk engine.
    - Deduplicates by distinct domains/conditions (never loops duplicate requests).
    - Never assigns High/Critical solely from third-party request count.
    - Produces Low / Medium / High / Critical categories cleanly.
    """
    w = weights or DEFAULT_RISK_WEIGHTS
    reasons: list[dict[str, Any]] = []
    rule_total = 0.0

    # 1. Known trackers (distinct domains only)
    if distinct_tracker_domains > 0:
        base_trk = min(24.0, distinct_tracker_domains * 7.0 + high_severity_tracker_domains * 4.0)
        pts = round(base_trk * w["tracker_domain"])
        if pts > 0:
            rule_total += pts
            reasons.append({
                "code": "KNOWN_TRACKERS",
                "description": (
                    f"{distinct_tracker_domains} distinct known tracker domain(s) verified "
                    f"({high_severity_tracker_domains} high-severity)."
                ),
                "points": pts,
                "source": "rule_engine",
            })

    # 2. Personal information evidence (strongest signal)
    if has_confirmed_pii:
        pts = round(38.0 * w["pii_evidence"])
        rule_total += pts
        reasons.append({
            "code": "CONFIRMED_PII_EVIDENCE",
            "description": "Direct observable personal identifier pattern detected in outbound third-party URL metadata (redacted).",
            "points": pts,
            "source": "rule_engine",
        })
    elif has_potential_pii:
        pts = round(20.0 * w["pii_evidence"])
        rule_total += pts
        reasons.append({
            "code": "POTENTIAL_PII_EVIDENCE",
            "description": "Sensitive parameter name or persistent-style token observed in third-party request metadata (unverified payload).",
            "points": pts,
            "source": "rule_engine",
        })

    # 3. Cookie configuration hygiene (nuanced — only cross-site persistent or insecure sensitive)
    cookie_raw = min(
        10.0,
        third_party_persistent_samesite_none * 3.0 + insecure_sensitive_cookies * 4.0,
    )
    if cookie_raw > 0:
        pts = round(cookie_raw * w["cookie_hygiene"])
        if pts > 0:
            rule_total += pts
            reasons.append({
                "code": "COOKIE_CONFIGURATION",
                "description": (
                    f"{third_party_persistent_samesite_none} cross-site persistent cookie(s) and "
                    f"{insecure_sensitive_cookies} insecure sensitive-named cookie(s)."
                ),
                "points": pts,
                "source": "rule_engine",
            })

    # 4. Historical behavioural anomalies
    if behaviour_anomaly_points > 0:
        pts = round(behaviour_anomaly_points * w["behaviour_anomaly"])
        if pts > 0:
            rule_total += pts
            for anom in behaviour_anomalies:
                reasons.append({
                    "code": anom["code"],
                    "description": anom["description"],
                    "points": round(anom.get("points", 0) * w["behaviour_anomaly"]),
                    "source": "behaviour_analyzer",
                })

    # 5. Third-party fan-out (capped strictly low so benign CDN/utility sites never hit High)
    if distinct_third_party_domains >= 10:
        pts = round(6.0 * w["third_party_fanout"])
        if pts > 0:
            rule_total += pts
            reasons.append({
                "code": "THIRD_PARTY_FANOUT",
                "description": f"{distinct_third_party_domains} distinct third-party domains contacted (informational context only).",
                "points": pts,
                "source": "rule_engine",
            })

    capped_rule = max(0, min(70, int(round(rule_total))))
    capped_ml = max(0, min(30, int(round(ml_anomaly_score * w["ml_anomaly"]))))

    if capped_ml > 0 and ml_explanation:
        reasons.append({
            "code": "ML_ANOMALY_SIGNAL",
            "description": ml_explanation,
            "points": capped_ml,
            "source": "ml_engine_prediction",
        })

    total = max(0, min(100, capped_rule + capped_ml))

    if total >= 75:
        category = "critical"
    elif total >= 50:
        category = "high"
    elif total >= 25:
        category = "medium"
    else:
        category = "low"

    # Guarantee direct PII transmission never hides in Low
    if has_confirmed_pii and category in ("low", "medium"):
        category = "high"

    return RiskScoreResult(
        rule_score=capped_rule,
        ml_anomaly_score=capped_ml,
        total_score=total,
        risk_category=category,
        reasons=reasons,
    )
