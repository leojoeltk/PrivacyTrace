from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.analysis import Alert, DetectionEvent, PrivacyRiskAssessment
from app.models.domain import Domain
from app.models.telemetry import CookieMetadata, ThirdPartyRequest, WebsiteVisit


class TelemetryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_visit_by_client_id(self, user_id: UUID, client_visit_id: str) -> WebsiteVisit | None:
        stmt = select(WebsiteVisit).where(
            WebsiteVisit.user_id == user_id,
            WebsiteVisit.client_visit_id == client_visit_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_user_visit(self, user_id: UUID, visit_id: UUID) -> WebsiteVisit | None:
        stmt = select(WebsiteVisit).where(
            WebsiteVisit.id == visit_id,
            WebsiteVisit.user_id == user_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_visits(
        self,
        user_id: UUID,
        page: int = 1,
        page_size: int = 20,
        domain_filter: str | None = None,
        risk_filter: str | None = None,
        sort_by: str = "started_at",
    ) -> tuple[list[tuple[WebsiteVisit, str, PrivacyRiskAssessment | None]], int]:
        latest_risk_sub = (
            select(
                PrivacyRiskAssessment.visit_id,
                func.max(PrivacyRiskAssessment.assessed_at).label("max_at"),
            )
            .group_by(PrivacyRiskAssessment.visit_id)
            .subquery()
        )

        cookie_cnt_sub = (
            select(
                CookieMetadata.visit_id,
                func.count(CookieMetadata.id).label("cookie_count"),
            )
            .group_by(CookieMetadata.visit_id)
            .subquery()
        )

        base = (
            select(
                WebsiteVisit,
                Domain.fqdn,
                PrivacyRiskAssessment,
                func.coalesce(cookie_cnt_sub.c.cookie_count, 0).label("cookies_count"),
            )
            .join(Domain, WebsiteVisit.domain_id == Domain.id)
            .outerjoin(latest_risk_sub, latest_risk_sub.c.visit_id == WebsiteVisit.id)
            .outerjoin(
                PrivacyRiskAssessment,
                (PrivacyRiskAssessment.visit_id == WebsiteVisit.id)
                & (PrivacyRiskAssessment.assessed_at == latest_risk_sub.c.max_at),
            )
            .outerjoin(cookie_cnt_sub, cookie_cnt_sub.c.visit_id == WebsiteVisit.id)
            .where(WebsiteVisit.user_id == user_id)
        )

        if domain_filter:
            base = base.where(Domain.fqdn.ilike(f"%{domain_filter.strip()}%"))
        if risk_filter in ("low", "medium", "high", "critical"):
            base = base.where(PrivacyRiskAssessment.risk_category == risk_filter)

        total = self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one()

        if sort_by == "risk_score":
            order_col = desc(func.coalesce(PrivacyRiskAssessment.total_score, 0))
        elif sort_by == "trackers":
            order_col = desc(WebsiteVisit.known_tracker_count)
        else:
            order_col = desc(WebsiteVisit.started_at)

        rows = (
            self.db.execute(base.order_by(order_col).offset((page - 1) * page_size).limit(page_size))
            .all()
        )
        return [(r[0], str(r[1]), r[2], int(r[3])) for r in rows], total

    def get_visit_detail(
        self, user_id: UUID, visit_id: UUID
    ) -> dict | None:
        visit = self.get_user_visit(user_id, visit_id)
        if not visit:
            return None

        site_domain = self.db.execute(
            select(Domain.fqdn).where(Domain.id == visit.domain_id)
        ).scalar_one()

        tp_domains = [
            str(d)
            for d in self.db.execute(
                select(Domain.fqdn)
                .join(ThirdPartyRequest, ThirdPartyRequest.destination_domain_id == Domain.id)
                .where(
                    ThirdPartyRequest.visit_id == visit.id,
                    ThirdPartyRequest.is_third_party.is_(True),
                )
                .distinct()
            ).scalars().all()
        ]

        cookies_count = self.db.execute(
            select(func.count(CookieMetadata.id)).where(CookieMetadata.visit_id == visit.id)
        ).scalar_one()
        tp_cookies_count = self.db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == visit.id,
                CookieMetadata.is_third_party.is_(True),
            )
        ).scalar_one()

        dest_alias = Domain
        det_rows = self.db.execute(
            select(DetectionEvent, dest_alias.fqdn)
            .outerjoin(dest_alias, DetectionEvent.destination_domain_id == dest_alias.id)
            .where(DetectionEvent.visit_id == visit.id, DetectionEvent.user_id == user_id)
            .order_by(desc(DetectionEvent.detected_at))
            .limit(100)
        ).all()

        latest_risk = self.db.execute(
            select(PrivacyRiskAssessment)
            .where(PrivacyRiskAssessment.visit_id == visit.id)
            .order_by(desc(PrivacyRiskAssessment.assessed_at))
            .limit(1)
        ).scalar_one_or_none()

        return {
            "visit": visit,
            "site_domain": str(site_domain),
            "tp_domains": tp_domains,
            "cookies_count": cookies_count,
            "tp_cookies_count": tp_cookies_count,
            "detections": [(d, str(fqdn) if fqdn else None) for d, fqdn in det_rows],
            "latest_risk": latest_risk,
        }

    def get_dashboard_summary(self, user_id: UUID) -> dict:
        total_visits = self.db.execute(
            select(func.count(WebsiteVisit.id)).where(WebsiteVisit.user_id == user_id)
        ).scalar_one()
        total_websites = self.db.execute(
            select(func.count(func.distinct(WebsiteVisit.domain_id))).where(
                WebsiteVisit.user_id == user_id
            )
        ).scalar_one()
        total_tp_requests = self.db.execute(
            select(func.count(ThirdPartyRequest.id))
            .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
            .where(
                WebsiteVisit.user_id == user_id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        ).scalar_one()
        unique_tp = self.db.execute(
            select(func.count(func.distinct(ThirdPartyRequest.destination_domain_id)))
            .join(WebsiteVisit, ThirdPartyRequest.visit_id == WebsiteVisit.id)
            .where(
                WebsiteVisit.user_id == user_id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        ).scalar_one()
        total_cookies = self.db.execute(
            select(func.count(CookieMetadata.id))
            .join(WebsiteVisit, CookieMetadata.visit_id == WebsiteVisit.id)
            .where(WebsiteVisit.user_id == user_id)
        ).scalar_one()
        known_trackers = self.db.execute(
            select(func.count(DetectionEvent.id)).where(
                DetectionEvent.user_id == user_id,
                DetectionEvent.tracker_intel_id.is_not(None),
            )
        ).scalar_one()
        potential_exp = self.db.execute(
            select(func.count(DetectionEvent.id)).where(
                DetectionEvent.user_id == user_id,
                DetectionEvent.evidence_level == "potential_pii_transmission",
            )
        ).scalar_one()
        confirmed_exp = self.db.execute(
            select(func.count(DetectionEvent.id)).where(
                DetectionEvent.user_id == user_id,
                DetectionEvent.evidence_level.in_(
                    ["confirmed_pii_transmission", "unauthorised_disclosure"]
                ),
            )
        ).scalar_one()
        unread_alerts = self.db.execute(
            select(func.count(Alert.id)).where(
                Alert.user_id == user_id, Alert.status == "unread"
            )
        ).scalar_one()

        latest_risk_sub = (
            select(
                PrivacyRiskAssessment.visit_id,
                func.max(PrivacyRiskAssessment.assessed_at).label("max_at"),
            )
            .group_by(PrivacyRiskAssessment.visit_id)
            .subquery()
        )
        risk_rows = self.db.execute(
            select(PrivacyRiskAssessment.risk_category, func.count(PrivacyRiskAssessment.id))
            .join(latest_risk_sub, latest_risk_sub.c.visit_id == PrivacyRiskAssessment.visit_id)
            .join(WebsiteVisit, PrivacyRiskAssessment.visit_id == WebsiteVisit.id)
            .where(
                WebsiteVisit.user_id == user_id,
                PrivacyRiskAssessment.assessed_at == latest_risk_sub.c.max_at,
            )
            .group_by(PrivacyRiskAssessment.risk_category)
        ).all()
        dist = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for cat, cnt in risk_rows:
            if cat in dist:
                dist[cat] = int(cnt)

        return {
            "total_websites_monitored": int(total_websites),
            "total_visits": int(total_visits),
            "total_third_party_requests": int(total_tp_requests),
            "unique_third_party_domains": int(unique_tp),
            "known_trackers_detected": int(known_trackers),
            "total_cookies_detected": int(total_cookies),
            "potential_exposure_events": int(potential_exp),
            "confirmed_exposure_events": int(confirmed_exp),
            "unread_alerts": int(unread_alerts),
            "risk_distribution": dist,
        }
