from datetime import datetime, timezone
import secrets
from urllib.parse import quote
from uuid import UUID

from fastapi import HTTPException, status
import redis
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    generate_device_token,
    generate_identifier_salt,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import BrowserDevice, RefreshToken, User, default_alert_preferences
from app.services.audit_service import record_audit_event
from app.services.email_service import send_password_reset_email


def register_user(
    db: Session, email: str, password: str, full_name: str | None, client_ip: str | None
) -> User:
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        identifier_salt=generate_identifier_salt(),
        alert_preferences=default_alert_preferences(),
        retention_days=get_settings().default_retention_days,
    )
    db.add(user)
    db.flush()
    record_audit_event(db, "auth.register", user_id=user.id, resource_type="user", resource_id=str(user.id), client_ip=client_ip)
    db.commit()
    db.refresh(user)
    return user


def issue_token_pair(db: Session, user: User) -> dict:
    settings = get_settings()
    access_token, _, _ = create_jwt_token(user.id, user.role, "access")
    refresh_token, refresh_exp, _ = create_jwt_token(user.id, user.role, "refresh")

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=refresh_exp,
            is_revoked=False,
        )
    )
    db.commit()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in_seconds": settings.access_token_expire_minutes * 60,
    }


def authenticate_user(db: Session, email: str, password: str, client_ip: str | None) -> User:
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        record_audit_event(db, "auth.login.failed", user_id=user.id if user else None, client_ip=client_ip)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    record_audit_event(db, "auth.login.success", user_id=user.id, resource_type="user", resource_id=str(user.id), client_ip=client_ip)
    db.commit()
    return user


def rotate_refresh_token(db: Session, raw_refresh: str) -> dict:
    payload = decode_jwt_token(raw_refresh, "refresh")
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    t_hash = hash_token(raw_refresh)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == t_hash)
    ).scalar_one_or_none()
    if not stored or stored.is_revoked or stored.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired or revoked.")

    user = db.execute(select(User).where(User.id == stored.user_id)).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive.")

    stored.is_revoked = True
    return issue_token_pair(db, user)


def revoke_refresh_token(db: Session, raw_refresh: str, user_id: UUID, client_ip: str | None) -> None:
    t_hash = hash_token(raw_refresh)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == t_hash, RefreshToken.user_id == user_id)
    ).scalar_one_or_none()
    if stored:
        stored.is_revoked = True
    record_audit_event(db, "auth.logout", user_id=user_id, client_ip=client_ip)
    db.commit()


def register_device(
    db: Session,
    user: User,
    device_name: str,
    browser_family: str,
    extension_version: str,
    client_ip: str | None,
) -> tuple[BrowserDevice, str]:
    raw_token, token_hash = generate_device_token()
    device = BrowserDevice(
        user_id=user.id,
        device_name=device_name,
        browser_family=browser_family,
        extension_version=extension_version,
        token_hash=token_hash,
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(device)
    db.flush()
    record_audit_event(
        db,
        "device.registered",
        user_id=user.id,
        resource_type="browser_device",
        resource_id=str(device.id),
        client_ip=client_ip,
    )
    db.commit()
    db.refresh(device)
    return device, raw_token


def delete_user_account_data(db: Session, user: User, client_ip: str | None) -> None:
    uid = user.id
    db.delete(user)
    db.flush()
    record_audit_event(
        db,
        "data.account_deleted",
        user_id=None,
        resource_type="user",
        resource_id=str(uid),
        client_ip=client_ip,
    )
    db.commit()


def _get_redis_client() -> redis.Redis:
    return redis.from_url(get_settings().redis_url, decode_responses=True, socket_timeout=2.0)


def request_password_reset(
    db: Session,
    email: str,
    client_ip: str | None,
    redis_client: redis.Redis | None = None,
) -> None:
    """Issue a single-use, HMAC-hashed reset token in Redis without disclosing account existence."""
    settings = get_settings()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not user or not user.is_active:
        record_audit_event(db, "auth.password_reset.requested_unknown", user_id=None, client_ip=client_ip)
        db.commit()
        return

    raw_token = f"ptrst_{secrets.token_urlsafe(32)}"
    token_hash = hash_token(raw_token)
    ttl_seconds = max(60, settings.password_reset_expire_minutes * 60)

    r = redis_client or _get_redis_client()
    try:
        r.setex(f"pwdreset:{token_hash}", ttl_seconds, str(user.id))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset service temporarily unavailable.",
        )

    base = settings.frontend_base_url.rstrip("/")
    reset_url = f"{base}/reset-password?token={quote(raw_token)}"
    sent = send_password_reset_email(user.email, reset_url, settings.password_reset_expire_minutes)
    record_audit_event(
        db,
        "auth.password_reset.requested",
        user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        client_ip=client_ip,
        metadata={"email_sent_smtp": sent},
    )
    db.commit()


def reset_password_with_token(
    db: Session,
    raw_token: str,
    new_password: str,
    client_ip: str | None,
    redis_client: redis.Redis | None = None,
) -> None:
    """Atomically consume a reset token, update Argon2id password, and revoke all refresh tokens."""
    token_hash = hash_token(raw_token.strip())
    r = redis_client or _get_redis_client()
    try:
        stored_user_id = r.getdel(f"pwdreset:{token_hash}")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset service temporarily unavailable.",
        )

    if not stored_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid, expired, or has already been used.",
        )

    try:
        user_id = UUID(str(stored_user_id))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token payload is invalid.",
        )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account not found or inactive.",
        )

    user.password_hash = hash_password(new_password)
    # Revoke all active refresh tokens so stolen sessions cannot persist after password reset
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False))
        .values(is_revoked=True)
    )
    record_audit_event(
        db,
        "auth.password_reset.completed",
        user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        client_ip=client_ip,
    )
    db.commit()
