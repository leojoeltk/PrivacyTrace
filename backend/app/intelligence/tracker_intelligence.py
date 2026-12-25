from datetime import datetime, timezone
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.domain import TrackerIntelligence
from app.models.intelligence import TrackerListUpdate
from app.repositories.domain_repo import DomainRepository
from app.utils.domain_utils import normalize_hostname

DEFAULT_DISCONNECT_URL = (
    "https://raw.githubusercontent.com/disconnectme/disconnect-tracking-protection/master/services.json"
)

ALLOWED_UPDATE_HOSTS = {
    "raw.githubusercontent.com",
    "disconnect.me",
    "services.disconnect.me",
}

DISCONNECT_CATEGORY_MAP: dict[str, tuple[str, int]] = {
    "Advertising": ("advertising", 8),
    "Analytics": ("analytics", 6),
    "Social": ("social", 7),
    "FingerprintingInvasive": ("fingerprinting", 9),
    "FingerprintingGeneral": ("fingerprinting", 8),
    "Cryptomining": ("cryptomining", 10),
    "Disconnect": ("advertising", 8),
}


def validate_safe_external_https_url(url: str) -> str:
    """SSRF protection: allows only HTTPS URLs targeting allowlisted public hosts."""
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https":
        raise ValueError("Tracker intelligence update URL must use HTTPS.")
    host = (parsed.hostname or "").lower()
    if not host or host not in ALLOWED_UPDATE_HOSTS:
        raise ValueError(f"Host '{host}' is not in the allowed tracker intelligence sources.")
    try:
        resolved = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        for res in resolved:
            ip = ipaddress.ip_address(res[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError("Resolved IP address is not a public routable address.")
    except socket.gaierror as exc:
        raise ValueError(f"Unable to resolve host '{host}': {exc}") from exc
    return url.strip()


def parse_disconnect_payload(raw: dict) -> list[dict]:
    """Parses upstream Disconnect Services JSON into normalized tracker records."""
    categories = raw.get("categories")
    if not isinstance(categories, dict):
        return []

    seen: set[str] = set()
    records: list[dict] = []

    for cat_name, services in categories.items():
        mapped = DISCONNECT_CATEGORY_MAP.get(cat_name)
        if not mapped or not isinstance(services, list):
            continue
        category, severity = mapped
        for svc in services:
            if not isinstance(svc, dict):
                continue
            for entity_name, entity_data in svc.items():
                if not isinstance(entity_data, dict):
                    continue
                for owner_url, domains in entity_data.items():
                    if owner_url == "dnt" or not isinstance(domains, list):
                        continue
                    for d in domains:
                        if not isinstance(d, str):
                            continue
                        norm = normalize_hostname(d)
                        if not norm or "." not in norm or norm in seen:
                            continue
                        seen.add(norm)
                        records.append(
                            {
                                "domain": norm,
                                "name": str(entity_name)[:150],
                                "category": category,
                                "owner": str(entity_name)[:150],
                                "severity": severity,
                                "privacy_policy_url": owner_url if str(owner_url).startswith("https://") else None,
                            }
                        )
    return records


def refresh_trackers_from_remote(
    db: Session,
    url: str = DEFAULT_DISCONNECT_URL,
    source_name: str = "disconnect_services",
) -> TrackerListUpdate:
    """Fetches, validates, and merges an external tracker list with full audit provenance."""
    list_version = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        safe_url = validate_safe_external_https_url(url)
        with httpx.Client(timeout=20.0, follow_redirects=False) as client:
            resp = client.get(safe_url)
            resp.raise_for_status()
            if len(resp.content) > 10 * 1024 * 1024:
                raise ValueError("Remote tracker dataset exceeds 10 MB safety limit.")
            raw = resp.json()

        parsed_records = parse_disconnect_payload(raw)
        if not parsed_records:
            raise ValueError("Remote dataset did not contain valid Disconnect tracker entries.")

        repo = DomainRepository(db)
        added = 0
        updated = 0
        for rec in parsed_records:
            domain = repo.get_or_create_domain(
                rec["domain"],
                category=rec["category"],
                organization=rec["owner"],
            )
            existing = db.execute(
                select(TrackerIntelligence).where(
                    TrackerIntelligence.domain_id == domain.id,
                    TrackerIntelligence.source_list == source_name,
                )
            ).scalar_one_or_none()
            if existing:
                existing.tracker_name = rec["name"]
                existing.tracker_category = rec["category"]
                existing.severity_weight = rec["severity"]
                existing.list_version = list_version
                existing.owner_company = rec["owner"]
                existing.privacy_policy_url = rec["privacy_policy_url"]
                existing.is_active = True
                updated += 1
            else:
                db.add(
                    TrackerIntelligence(
                        domain_id=domain.id,
                        tracker_name=rec["name"],
                        source_list=source_name,
                        list_version=list_version,
                        tracker_category=rec["category"],
                        severity_weight=rec["severity"],
                        owner_company=rec["owner"],
                        privacy_policy_url=rec["privacy_policy_url"],
                        is_active=True,
                    )
                )
                added += 1

        log = TrackerListUpdate(
            source_name=source_name,
            source_url=safe_url,
            list_version=list_version,
            domains_added=added,
            domains_updated=updated,
            status="success",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log
    except Exception as exc:
        db.rollback()
        log = TrackerListUpdate(
            source_name=source_name,
            source_url=url[:500],
            list_version=list_version,
            domains_added=0,
            domains_updated=0,
            status="failed",
            error_message=str(exc)[:500],
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log


def get_tracker_intelligence_status(db: Session) -> dict:
    total_active = db.execute(
        select(func.count(TrackerIntelligence.id)).where(TrackerIntelligence.is_active.is_(True))
    ).scalar_one()

    sources = db.execute(
        select(
            TrackerIntelligence.source_list,
            func.count(TrackerIntelligence.id),
            func.max(TrackerIntelligence.list_version),
        )
        .where(TrackerIntelligence.is_active.is_(True))
        .group_by(TrackerIntelligence.source_list)
    ).all()

    categories = db.execute(
        select(TrackerIntelligence.tracker_category, func.count(TrackerIntelligence.id))
        .where(TrackerIntelligence.is_active.is_(True))
        .group_by(TrackerIntelligence.tracker_category)
    ).all()

    recent_updates = db.execute(
        select(TrackerListUpdate).order_by(desc(TrackerListUpdate.fetched_at)).limit(5)
    ).scalars().all()

    return {
        "total_active_entries": int(total_active),
        "sources": [
            {"source_list": s, "entry_count": int(c), "latest_version": v} for s, c, v in sources
        ],
        "categories": {cat: int(cnt) for cat, cnt in categories},
        "recent_updates": [
            {
                "source_name": u.source_name,
                "list_version": u.list_version,
                "domains_added": u.domains_added,
                "domains_updated": u.domains_updated,
                "status": u.status,
                "error_message": u.error_message,
                "fetched_at": u.fetched_at.isoformat() if u.fetched_at else None,
            }
            for u in recent_updates
        ],
    }
