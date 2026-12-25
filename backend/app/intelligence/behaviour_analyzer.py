from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.domain import Domain
from app.models.intelligence import BehaviourBaseline
from app.models.telemetry import CookieMetadata, ThirdPartyRequest, WebsiteVisit

MIN_BASELINE_VISITS = 3


@dataclass(frozen=True)
class BehaviourAnomalyResult:
    status: str  # insufficient_history | normal | anomaly_detected
    sample_visit_count: int
    anomalies: list[dict] = field(default_factory=list)
    new_third_party_domains: list[str] = field(default_factory=list)
    anomaly_points: int = 0


def evaluate_and_update_behaviour(
    db: Session,
    user_id: UUID,
    site_domain_id: UUID,
    visit: WebsiteVisit,
) -> BehaviourAnomalyResult:
    """
    Compares the current visit against real historical database observations for
    the same user + domain, minimizing false positives via minimum sample gating.
    """
    current_tp_domains = sorted(
        {
            str(d)
            for d in db.execute(
                select(Domain.fqdn)
                .join(ThirdPartyRequest, ThirdPartyRequest.destination_domain_id == Domain.id)
                .where(
                    ThirdPartyRequest.visit_id == visit.id,
                    ThirdPartyRequest.is_third_party.is_(True),
                )
            ).scalars().all()
        }
    )
    current_persistent_cookies = int(
        db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == visit.id,
                CookieMetadata.is_session.is_(False),
            )
        ).scalar_one()
    )

    baseline = db.execute(
        select(BehaviourBaseline).where(
            BehaviourBaseline.user_id == user_id,
            BehaviourBaseline.domain_id == site_domain_id,
        )
    ).scalar_one_or_none()

    anomalies: list[dict] = []
    new_domains: list[str] = []
    points = 0

    if baseline and baseline.sample_visit_count >= MIN_BASELINE_VISITS:
        seen = set(baseline.seen_third_party_domains or [])
        new_domains = [d for d in current_tp_domains if d not in seen]

        if len(new_domains) >= 2:
            pts = min(10, len(new_domains) * 3)
            points += pts
            anomalies.append(
                {
                    "code": "NEW_THIRD_PARTY_SERVICES",
                    "description": f"{len(new_domains)} previously unseen third-party domain(s) appeared compared to {baseline.sample_visit_count} prior visit(s).",
                    "domains": new_domains[:10],
                    "points": pts,
                }
            )

        if baseline.avg_known_trackers >= 0 and visit.known_tracker_count >= max(
            baseline.avg_known_trackers * 1.8 + 1, baseline.avg_known_trackers + 2
        ):
            points += 8
            anomalies.append(
                {
                    "code": "TRACKER_SPIKE",
                    "description": f"Known tracker count ({visit.known_tracker_count}) spiked above historical average ({baseline.avg_known_trackers:.1f}).",
                    "points": 8,
                }
            )

        if current_persistent_cookies >= max(
            baseline.avg_persistent_cookies * 2.0 + 2, baseline.avg_persistent_cookies + 4
        ):
            points += 5
            anomalies.append(
                {
                    "code": "COOKIE_BEHAVIOUR_SHIFT",
                    "description": f"Persistent cookie count ({current_persistent_cookies}) increased noticeably above baseline ({baseline.avg_persistent_cookies:.1f}).",
                    "points": 5,
                }
            )

        status = "anomaly_detected" if anomalies else "normal"
    else:
        status = "insufficient_history"

    # Update rolling historical baseline cleanly
    if not baseline:
        baseline = BehaviourBaseline(
            user_id=user_id,
            domain_id=site_domain_id,
            sample_visit_count=1,
            avg_third_party_domains=float(len(current_tp_domains)),
            avg_known_trackers=float(visit.known_tracker_count),
            avg_persistent_cookies=float(current_persistent_cookies),
            seen_third_party_domains=current_tp_domains[:200],
        )
        db.add(baseline)
    else:
        n = baseline.sample_visit_count
        new_n = n + 1
        baseline.avg_third_party_domains = ((baseline.avg_third_party_domains * n) + len(current_tp_domains)) / new_n
        baseline.avg_known_trackers = ((baseline.avg_known_trackers * n) + visit.known_tracker_count) / new_n
        baseline.avg_persistent_cookies = ((baseline.avg_persistent_cookies * n) + current_persistent_cookies) / new_n
        baseline.sample_visit_count = new_n
        merged_seen = sorted(set(baseline.seen_third_party_domains or []) | set(current_tp_domains))
        baseline.seen_third_party_domains = merged_seen[:200]

    db.flush()
    return BehaviourAnomalyResult(
        status=status,
        sample_visit_count=baseline.sample_visit_count,
        anomalies=anomalies,
        new_third_party_domains=new_domains,
        anomaly_points=min(18, points),
    )
