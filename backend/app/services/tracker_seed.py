import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import TrackerIntelligence
from app.repositories.domain_repo import DomainRepository


def seed_tracker_intelligence(db: Session, seed_path: str) -> int:
    """Idempotently loads real curated tracker entries from extension/data/trackers.json."""
    path = Path(seed_path)
    if not path.exists():
        # Fallback for local non-Docker runs from backend/
        alt = Path(__file__).resolve().parents[3] / "extension" / "data" / "trackers.json"
        if not alt.exists():
            return 0
        path = alt

    raw = json.loads(path.read_text(encoding="utf-8"))
    trackers = raw.get("trackers", [])
    source_list = str(raw.get("source_list", "privacytrace_curated_seed"))
    list_version = str(raw.get("list_version", "2026-12-01"))

    repo = DomainRepository(db)
    inserted = 0

    for item in trackers:
        fqdn = str(item.get("domain", "")).strip().lower()
        if not fqdn or "." not in fqdn:
            continue
        domain = repo.get_or_create_domain(
            fqdn,
            category=str(item.get("category", "unknown")),
            organization=item.get("owner"),
        )
        existing = db.execute(
            select(TrackerIntelligence).where(
                TrackerIntelligence.domain_id == domain.id,
                TrackerIntelligence.source_list == source_list,
            )
        ).scalar_one_or_none()
        if existing:
            existing.tracker_name = str(item.get("name", fqdn))[:150]
            existing.tracker_category = str(item.get("category", "other"))[:60]
            existing.severity_weight = max(1, min(10, int(item.get("severity", 6))))
            existing.list_version = list_version[:60]
            existing.owner_company = item.get("owner")
        else:
            db.add(
                TrackerIntelligence(
                    domain_id=domain.id,
                    tracker_name=str(item.get("name", fqdn))[:150],
                    source_list=source_list[:80],
                    list_version=list_version[:60],
                    tracker_category=str(item.get("category", "other"))[:60],
                    severity_weight=max(1, min(10, int(item.get("severity", 6)))),
                    owner_company=item.get("owner"),
                    is_active=True,
                )
            )
            inserted += 1

    db.commit()
    return inserted
