from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    detection_event_id: UUID | None
    risk_assessment_id: UUID | None
    title: str
    message: str
    risk_category: Literal["low", "medium", "high", "critical"]
    evidence_level: str
    status: Literal["unread", "read", "dismissed", "escalated"]
    delivered_ws: bool
    delivered_extension: bool
    created_at: datetime
    acknowledged_at: datetime | None


class AlertStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["unread", "read", "dismissed", "escalated"]
