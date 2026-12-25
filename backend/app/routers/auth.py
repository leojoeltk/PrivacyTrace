from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.auth import (
    ForgotPasswordRequest,
    RefreshTokenRequest,
    ResetPasswordRequest,
    TokenPairResponse,
    UpdatePreferencesRequest,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    return auth_service.register_user(db, str(payload.email), payload.password, payload.full_name, ip)


@router.post("/login", response_model=TokenPairResponse)
def login(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    user = auth_service.authenticate_user(db, str(payload.email), payload.password, ip)
    return auth_service.issue_token_pair(db, user)


@router.post("/refresh", response_model=TokenPairResponse)
def refresh_tokens(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    return auth_service.rotate_refresh_token(db, payload.refresh_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
    payload: RefreshTokenRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    auth_service.revoke_refresh_token(db, payload.refresh_token, current_user.id, ip)
    return MessageResponse(message="Logged out and refresh token revoked.")


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    auth_service.request_password_reset(db, str(payload.email), ip)
    # Generic message prevents account enumeration
    return MessageResponse(
        message="If an active account matches that email, a password reset link has been prepared and sent (or logged in development mode when SMTP is unconfigured)."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    auth_service.reset_password_with_token(db, payload.token, payload.new_password, ip)
    return MessageResponse(message="Password updated successfully. All previous sessions were signed out.")


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/preferences", response_model=UserProfileResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.alert_preferences is not None:
        current_user.alert_preferences = payload.alert_preferences.model_dump()
    if payload.retention_days is not None:
        current_user.retention_days = payload.retention_days
    db.commit()
    db.refresh(current_user)
    return current_user


@router.delete("/data", response_model=MessageResponse)
def delete_my_account_and_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    auth_service.delete_user_account_data(db, current_user, ip)
    return MessageResponse(message="Account and all associated privacy records deleted.")
