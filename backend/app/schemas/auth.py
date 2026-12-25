from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)


class UserLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(..., min_length=20)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class AlertPreferencesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notifications_enabled: bool = True
    alert_threshold: Literal["low", "medium", "high"] = "medium"
    cooldown_seconds: int = Field(default=300, ge=30, le=3600)
    muted_categories: list[str] = Field(default_factory=list, max_length=20)


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str | None
    role: str
    is_active: bool
    alert_preferences: dict
    retention_days: int
    created_at: datetime


class UpdatePreferencesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_preferences: AlertPreferencesSchema | None = None
    retention_days: int | None = Field(default=None, ge=7, le=730)


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(..., min_length=20, max_length=256)
    new_password: str = Field(..., min_length=10, max_length=128)
