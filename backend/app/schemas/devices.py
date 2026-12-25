from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DeviceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_name: str = Field(..., min_length=2, max_length=120)
    browser_family: str = Field(default="chrome", max_length=40)
    extension_version: str = Field(default="0.2.0", max_length=30)


class DeviceRegisterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_name: str
    browser_family: str
    extension_version: str
    device_token: str  # Returned ONCE on registration; only HMAC hash stored in DB
    created_at: datetime


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_name: str
    browser_family: str
    extension_version: str
    is_revoked: bool
    monitoring_enabled: bool
    last_seen_at: datetime | None
    created_at: datetime


class DeviceStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monitoring_enabled: bool | None = None
    extension_version: str | None = Field(default=None, max_length=30)
