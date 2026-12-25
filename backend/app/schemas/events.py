from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EvidenceLevel = Literal[
    "unverified",
    "tracking_detected",
    "data_storage_confirmed",
    "potential_pii_transmission",
    "confirmed_pii_transmission",
    "unauthorised_disclosure",
]

RiskCategory = Literal["low", "medium", "high", "critical"]
StorageType = Literal["cookie", "local_storage", "session_storage", "indexed_db"]


class IdentifierIndicatorIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    param_name: str = Field(..., alias="paramName", max_length=120)
    pattern_type: Literal["email_pattern", "phone_pattern", "uuid_token", "long_hex_token"] = Field(
        ..., alias="patternType"
    )
    sha256_prefix: str = Field(..., alias="sha256Prefix", min_length=8, max_length=64)


class WebsiteVisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    client_visit_id: str | None = Field(default=None, alias="visitId", max_length=100)
    domain: str = Field(..., min_length=1, max_length=255)
    page_url_sanitized: str = Field(..., alias="pageUrlSanitized", max_length=2048)
    page_title_truncated: str | None = Field(default=None, alias="pageTitle", max_length=200)
    started_at: datetime = Field(..., alias="startedAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")


class RequestEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    idempotency_key: str | None = Field(default=None, alias="id", max_length=128)
    first_party_domain: str = Field(..., alias="firstPartyDomain", max_length=255)
    destination_domain: str = Field(..., alias="destinationDomain", max_length=255)
    sanitized_url: str = Field(..., alias="sanitizedUrl", max_length=2048)
    resource_type: str = Field(..., alias="resourceType", max_length=30)
    http_method: str = Field(default="GET", alias="httpMethod", max_length=12)
    is_pixel_heuristic: bool = Field(default=False, alias="isPixelHeuristic")
    query_param_names: list[str] = Field(default_factory=list, alias="queryParamNames", max_length=50)
    identifier_indicators: list[IdentifierIndicatorIn] = Field(
        default_factory=list, alias="identifierIndicators", max_length=20
    )
    referer_sent: bool = Field(default=False, alias="refererSent")
    initiator_domain: str | None = Field(default=None, alias="initiatorDomain", max_length=255)
    status_code: int | None = Field(default=None, alias="statusCode", ge=100, le=599)
    request_size_bytes: int | None = Field(default=None, alias="requestSizeBytes", ge=0)
    timestamp: datetime


class CookieMetadataIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    domain: str = Field(..., max_length=255)
    storage_type: StorageType = Field(default="cookie", alias="storageType")
    redacted_name: str = Field(..., alias="redactedName", max_length=255)
    was_name_redacted: bool = Field(default=False, alias="wasNameRedacted")
    is_secure: bool | None = Field(default=None, alias="isSecure")
    is_http_only: bool | None = Field(default=None, alias="isHttpOnly")
    same_site: str | None = Field(default=None, alias="sameSite", max_length=24)
    is_session: bool = Field(default=True, alias="isSession")
    lifetime_days: float | None = Field(default=None, alias="lifetimeDays", ge=0, le=36500)
    approx_size_bytes: int | None = Field(default=None, alias="approxSizeBytes", ge=0)
    observed_at: datetime = Field(..., alias="observedAt")


class DetectionEventIn(BaseModel):
    """Matches Phase 2 DetectionRecord. Backend independently re-validates evidence & risk."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    idempotency_key: str | None = Field(default=None, alias="id", max_length=128)
    rule_code: str = Field(..., alias="ruleCode", max_length=80)
    site_domain: str = Field(..., alias="siteDomain", max_length=255)
    destination_domain: str = Field(..., alias="destinationDomain", max_length=255)
    tracker_name: str | None = Field(default=None, alias="trackerName", max_length=150)
    category: str = Field(default="unknown", max_length=40)
    detection_source: str = Field(..., alias="detectionSource", max_length=80)
    evidence_level: EvidenceLevel = Field(..., alias="evidenceLevel")
    summary: str = Field(..., max_length=1000)
    timestamp: datetime


class BatchIngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visit: WebsiteVisitIn
    requests: list[RequestEventIn] = Field(default_factory=list, max_length=300)
    cookies: list[CookieMetadataIn] = Field(default_factory=list, max_length=200)
    detections: list[DetectionEventIn] = Field(default_factory=list, max_length=200)


class RiskReasonOut(BaseModel):
    code: str
    description: str
    points: int


class RiskAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    visit_id: UUID
    rule_score: int
    ml_anomaly_score: int
    total_score: int
    risk_category: RiskCategory
    ml_status: str
    model_version: str | None
    reasons: list[dict]
    assessed_at: datetime


class BatchIngestionResponse(BaseModel):
    visit_id: UUID
    requests_inserted: int
    requests_deduplicated: int
    cookies_upserted: int
    detections_inserted: int
    detections_deduplicated: int
    alerts_created: int
    risk_assessment: RiskAssessmentOut


class VisitSummaryOut(BaseModel):
    id: UUID
    domain: str
    page_url_sanitized: str
    started_at: datetime
    ended_at: datetime | None
    third_party_count: int
    known_tracker_count: int
    cookies_count: int = 0
    risk_score: int | None
    risk_category: RiskCategory | None


class DetectionOut(BaseModel):
    id: UUID
    visit_id: UUID
    site_domain: str
    destination_domain: str | None
    rule_code: str
    category: str
    detection_source: str
    evidence_level: EvidenceLevel
    confidence_score: float = 0.7
    summary: str
    evidence_payload: dict
    detected_at: datetime


class VisitDetailOut(BaseModel):
    visit: VisitSummaryOut
    third_party_domains: list[str]
    cookies_count: int
    third_party_cookies_count: int
    detections: list[DetectionOut]
    risk_assessment: RiskAssessmentOut | None


class DashboardSummaryOut(BaseModel):
    total_websites_monitored: int
    total_visits: int
    total_third_party_requests: int = 0
    unique_third_party_domains: int
    known_trackers_detected: int
    total_cookies_detected: int = 0
    potential_exposure_events: int
    confirmed_exposure_events: int
    unread_alerts: int
    risk_distribution: dict[str, int]
