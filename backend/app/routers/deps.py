from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_jwt_token, hash_token
from app.models.user import BrowserDevice, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
        )

    payload = decode_jwt_token(credentials.credentials, "access")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token subject.")

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found or inactive.")
    return user


def get_ingestion_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
) -> tuple[User, BrowserDevice | None]:
    """
    Authenticates telemetry ingestion via either:
    1. Revocable Extension Device Token (`X-Device-Token: ptd_...`) — recommended for extension
    2. Standard User Access JWT (`Authorization: Bearer ...`) — useful for testing / web client
    """
    if x_device_token:
        t_hash = hash_token(x_device_token.strip())
        device = db.execute(
            select(BrowserDevice).where(BrowserDevice.token_hash == t_hash)
        ).scalar_one_or_none()
        if not device or device.is_revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked browser device token.",
            )
        user = db.execute(select(User).where(User.id == device.user_id)).scalar_one_or_none()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive.")
        return user, device

    if credentials and credentials.credentials:
        user = get_current_user(credentials=credentials, db=db)
        return user, None

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Provide either X-Device-Token or Bearer access token.",
    )
