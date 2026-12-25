from datetime import datetime, timezone
import json
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import BrowserDevice, User
from app.routers.deps import get_current_user, get_ingestion_principal
from app.schemas.common import MessageResponse
from app.schemas.devices import (
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceResponse,
    DeviceStatusUpdateRequest,
)
from app.services import auth_service
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/devices", tags=["Browser Devices"])


class PairCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_name: str = Field(default="Chrome Extension", min_length=2, max_length=120)
    browser_family: str = Field(default="chrome", max_length=40)
    extension_version: str = Field(default="0.2.0", max_length=30)


class PairCodeClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairing_code: str = Field(..., min_length=16, max_length=128)


def _redis_client() -> redis.Redis:
    return redis.from_url(get_settings().redis_url, decode_responses=True, socket_timeout=2.0)


@router.post("/pairing-code")
def create_pairing_code(
    payload: PairCodeRequest,
    current_user: User = Depends(get_current_user),
):
    """Issues a short-lived (60s), single-use pairing code so raw device tokens never traverse window.postMessage."""
    code = f"ptc_{secrets.token_urlsafe(24)}"
    data = json.dumps(
        {
            "user_id": str(current_user.id),
            "device_name": payload.device_name,
            "browser_family": payload.browser_family,
            "extension_version": payload.extension_version,
        }
    )
    try:
        r = _redis_client()
        r.setex(f"pair:{code}", 60, data)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pairing service temporarily unavailable.",
        )
    return {"pairing_code": code, "expires_in_seconds": 60}


@router.post("/claim", response_model=DeviceRegisterResponse, status_code=status.HTTP_201_CREATED)
def claim_pairing_code(
    payload: PairCodeClaimRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Atomically consumes a single-use pairing code directly from the extension service worker."""
    key = f"pair:{payload.pairing_code.strip()}"
    try:
        r = _redis_client()
        raw = r.getdel(key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pairing service temporarily unavailable.",
        )
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pairing code is invalid, expired, or already used.",
        )
    info = json.loads(raw)
    user = db.execute(select(User).where(User.id == UUID(info["user_id"]))).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive.")

    ip = request.client.host if request.client else None
    device, raw_token = auth_service.register_device(
        db,
        user,
        info["device_name"],
        info["browser_family"],
        info["extension_version"],
        ip,
    )
    return DeviceRegisterResponse(
        id=device.id,
        device_name=device.device_name,
        browser_family=device.browser_family,
        extension_version=device.extension_version,
        device_token=raw_token,
        created_at=device.created_at,
    )


@router.post("", response_model=DeviceRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_browser_device(
    payload: DeviceRegisterRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    device, raw_token = auth_service.register_device(
        db,
        current_user,
        payload.device_name,
        payload.browser_family,
        payload.extension_version,
        ip,
    )
    return DeviceRegisterResponse(
        id=device.id,
        device_name=device.device_name,
        browser_family=device.browser_family,
        extension_version=device.extension_version,
        device_token=raw_token,
        created_at=device.created_at,
    )


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(BrowserDevice)
        .where(BrowserDevice.user_id == current_user.id)
        .order_by(BrowserDevice.created_at.desc())
    ).scalars().all()
    return list(rows)


@router.patch("/status", response_model=DeviceResponse)
def update_device_monitoring_status(
    payload: DeviceStatusUpdateRequest,
    principal: tuple[User, BrowserDevice | None] = Depends(get_ingestion_principal),
    db: Session = Depends(get_db),
):
    _, device = principal
    if not device:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Device-Token header required for device status updates.",
        )
    if payload.monitoring_enabled is not None:
        device.monitoring_enabled = payload.monitoring_enabled
    if payload.extension_version is not None:
        device.extension_version = payload.extension_version
    device.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(device)
    return device


@router.post("/{device_id}/revoke", response_model=MessageResponse)
def revoke_device(
    device_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.execute(
        select(BrowserDevice).where(
            BrowserDevice.id == device_id,
            BrowserDevice.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    device.is_revoked = True
    record_audit_event(
        db,
        "device.revoked",
        user_id=current_user.id,
        resource_type="browser_device",
        resource_id=str(device.id),
        client_ip=request.client.host if request.client else None,
    )
    db.commit()
    return MessageResponse(message="Browser device token revoked.")
