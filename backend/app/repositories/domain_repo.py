from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Domain, TrackerIntelligence
from app.utils.domain_utils import (
    candidate_parent_domains,
    extract_etld_plus_one,
    normalize_hostname,
)


class DomainRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_or_create_domain(
        self,
        raw_hostname: str,
        category: str = "unknown",
        organization: str | None = None,
    ) -> Domain:
        fqdn = normalize_hostname(raw_hostname)
        stmt = select(Domain).where(Domain.fqdn == fqdn)
        domain = self.db.execute(stmt).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if domain:
            domain.last_seen_at = now
            if domain.category == "unknown" and category != "unknown":
                domain.category = category
            if not domain.organization and organization:
                domain.organization = organization
            return domain

        domain = Domain(
            fqdn=fqdn,
            etld_plus_one=extract_etld_plus_one(fqdn),
            category=category,
            organization=organization,
            first_seen_at=now,
            last_seen_at=now,
        )
        self.db.add(domain)
        self.db.flush()
        return domain

    def match_tracker(self, raw_hostname: str) -> TrackerIntelligence | None:
        candidates = candidate_parent_domains(raw_hostname)
        if not candidates:
            return None
        stmt = (
            select(TrackerIntelligence)
            .join(Domain, TrackerIntelligence.domain_id == Domain.id)
            .where(
                Domain.fqdn.in_(candidates),
                TrackerIntelligence.is_active.is_(True),
            )
            .order_by(TrackerIntelligence.severity_weight.desc())
        )
        rows = self.db.execute(stmt).scalars().all()
        if not rows:
            return None
        # Prefer exact match or highest severity parent domain
        return rows[0]
