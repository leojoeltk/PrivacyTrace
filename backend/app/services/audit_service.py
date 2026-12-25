from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.security import hash_ip
from app.models.governance import AuditLog


def record_audit_event(
    db: Session,
    action: str,
    user_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    client_ip: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append-only audit log entry. Never pass raw passwords, tokens, or PII."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_hash=hash_ip(client_ip),
        metadata_json=metadata or {},
    )
    db.add(entry)
    db.flush()
