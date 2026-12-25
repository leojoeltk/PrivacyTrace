from datetime import datetime, timezone
import hashlib
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.intelligence.behaviour_analyzer import evaluate_and_update_behaviour
from app.intelligence.data_flow_analyzer import upsert_data_flow
from app.intelligence.domain_intelligence import analyze_domain
from app.intelligence.ml_engine import score_visit_anomaly
from app.intelligence.pii_analyzer import analyze_request_pii_exposure
from app.intelligence.recipient_intelligence import (
    resolve_domain_ownership,
    upsert_website_recipient_relationship,
)
from app.intelligence.risk_engine import calculate_explainable_risk, get_user_risk_weights
from app.models.analysis import Alert, DetectionEvent, PrivacyRiskAssessment
from app.models.domain import Domain, TrackerIntelligence
from app.models.telemetry import CookieMetadata, ThirdPartyRequest, WebsiteVisit
from app.models.user import BrowserDevice, User
from app.repositories.domain_repo import DomainRepository
from app.repositories.telemetry_repo import TelemetryRepository
from app.schemas.events import BatchIngestionRequest
from app.services.alert_service import create_alert_if_eligible
from app.utils.domain_utils import (
    is_third_party_domain,
    normalize_hostname,
    redact_key_name,
    sanitize_url,
)

CLIENT_ALLOWED_EVIDENCE = {
    "unverified",
    "tracking_detected",
    "data_storage_confirmed",
    "potential_pii_transmission",
    "confirmed_pii_transmission",
}


def _deterministic_key(*parts: str) -> str:
    joined = "|".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:48]


def _classify_detection_risk(evidence_level: str, tracker_severity: int | None) -> str:
    if evidence_level == "confirmed_pii_transmission":
        return "critical" if tracker_severity and tracker_severity >= 8 else "high"
    if evidence_level == "potential_pii_transmission":
        return "high"
    if tracker_severity and tracker_severity >= 8:
        return "high"
    if evidence_level == "tracking_detected":
        return "medium"
    return "low"


def _compute_backend_risk(db: Session, user: User, visit: WebsiteVisit) -> PrivacyRiskAssessment:
    """Runs Phase 4 behaviour analyzer, ML anomaly scorer, and configurable risk engine."""
    tp_domains_count = int(
        db.execute(
            select(func.count(func.distinct(ThirdPartyRequest.destination_domain_id))).where(
                ThirdPartyRequest.visit_id == visit.id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        ).scalar_one()
    )

    tracker_domain_rows = db.execute(
        select(
            func.distinct(DetectionEvent.destination_domain_id),
            TrackerIntelligence.severity_weight,
        )
        .join(TrackerIntelligence, DetectionEvent.tracker_intel_id == TrackerIntelligence.id)
        .where(
            DetectionEvent.visit_id == visit.id,
            DetectionEvent.tracker_intel_id.is_not(None),
        )
    ).all()
    distinct_tracker_ids = {r[0] for r in tracker_domain_rows if r[0] is not None}
    high_sev_tracker_ids = {r[0] for r in tracker_domain_rows if r[0] is not None and (r[1] or 0) >= 8}

    tp_persistent_samesite_none = int(
        db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == visit.id,
                CookieMetadata.is_third_party.is_(True),
                CookieMetadata.is_session.is_(False),
                CookieMetadata.same_site == "no_restriction",
            )
        ).scalar_one()
    )

    insecure_sensitive = int(
        db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == visit.id,
                CookieMetadata.storage_type == "cookie",
                CookieMetadata.was_name_redacted.is_(True),
                CookieMetadata.is_secure.is_(False),
            )
        ).scalar_one()
    )

    evidences = set(
        db.execute(
            select(DetectionEvent.evidence_level).where(DetectionEvent.visit_id == visit.id)
        ).scalars().all()
    )

    # Update denormalized visit counts BEFORE behavioural comparison
    visit.third_party_count = int(
        db.execute(
            select(func.count(ThirdPartyRequest.id)).where(
                ThirdPartyRequest.visit_id == visit.id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        ).scalar_one()
    )
    visit.known_tracker_count = len(distinct_tracker_ids)

    behaviour = evaluate_and_update_behaviour(db, user.id, visit.domain_id, visit)
    ml_result = score_visit_anomaly(db, user.id, visit.id)
    weights = get_user_risk_weights(db, user.id)

    risk = calculate_explainable_risk(
        distinct_tracker_domains=len(distinct_tracker_ids),
        high_severity_tracker_domains=len(high_sev_tracker_ids),
        distinct_third_party_domains=tp_domains_count,
        has_confirmed_pii="confirmed_pii_transmission" in evidences,
        has_potential_pii="potential_pii_transmission" in evidences,
        third_party_persistent_samesite_none=tp_persistent_samesite_none,
        insecure_sensitive_cookies=insecure_sensitive,
        behaviour_anomaly_points=behaviour.anomaly_points,
        behaviour_anomalies=behaviour.anomalies,
        ml_anomaly_score=ml_result["ml_anomaly_score"],
        ml_explanation=ml_result["explanation"],
        weights=weights,
    )

    assessment = PrivacyRiskAssessment(
        visit_id=visit.id,
        rule_score=risk.rule_score,
        ml_anomaly_score=risk.ml_anomaly_score,
        total_score=risk.total_score,
        risk_category=risk.risk_category,
        ml_status=ml_result["ml_status"],
        model_version=ml_result["model_version"],
        reasons=risk.reasons,
    )
    db.add(assessment)
    db.flush()
    return assessment


def process_ingestion_batch(
    db: Session,
    user: User,
    device: BrowserDevice | None,
    payload: BatchIngestionRequest,
) -> tuple[WebsiteVisit, dict[str, int], PrivacyRiskAssessment, list[Alert]]:
    """
    Validates, deduplicates, runs Phase 4 intelligence modules, persists data flows,
    computes explainable risk, and creates deduplicated alerts.
    """
    domain_repo = DomainRepository(db)
    tel_repo = TelemetryRepository(db)

    site_host = normalize_hostname(payload.visit.domain)
    site_domain = domain_repo.get_or_create_domain(site_host)

    visit: WebsiteVisit | None = None
    if payload.visit.client_visit_id:
        visit = tel_repo.get_visit_by_client_id(user.id, payload.visit.client_visit_id)

    sanitized_page_url = sanitize_url(payload.visit.page_url_sanitized)
    if sanitized_page_url == "[invalid-url]":
        sanitized_page_url = f"https://{site_host}/"

    if visit:
        visit.page_url_sanitized = sanitized_page_url
        if payload.visit.ended_at:
            visit.ended_at = payload.visit.ended_at
    else:
        try:
            with db.begin_nested():
                visit = WebsiteVisit(
                    user_id=user.id,
                    device_id=device.id if device else None,
                    domain_id=site_domain.id,
                    client_visit_id=payload.visit.client_visit_id,
                    page_url_sanitized=sanitized_page_url,
                    page_title_truncated=payload.visit.page_title_truncated,
                    started_at=payload.visit.started_at,
                    ended_at=payload.visit.ended_at,
                )
                db.add(visit)
                db.flush()
        except IntegrityError:
            visit = tel_repo.get_visit_by_client_id(user.id, payload.visit.client_visit_id or "")
            if not visit:
                raise

    stats = {
        "requests_inserted": 0,
        "requests_deduplicated": 0,
        "cookies_upserted": 0,
        "detections_inserted": 0,
        "detections_deduplicated": 0,
    }
    created_detections: list[tuple[DetectionEvent, str | None, str]] = []

    for req in payload.requests:
        dest_host = normalize_hostname(req.destination_domain)
        dest_domain = domain_repo.get_or_create_domain(dest_host)
        is_tp = is_third_party_domain(site_host, dest_host)
        cleaned_url = sanitize_url(req.sanitized_url)
        sanitized_path = "/" if cleaned_url == "[invalid-url]" else (urlsplit(cleaned_url).path or "/")[:512]
        redacted_params = [redact_key_name(p)[0] for p in req.query_param_names[:50]]

        idem_key = req.idempotency_key or _deterministic_key(
            dest_host, req.http_method, req.resource_type, sanitized_path, req.timestamp.isoformat()
        )
        exists = db.execute(
            select(ThirdPartyRequest.id).where(
                ThirdPartyRequest.visit_id == visit.id,
                ThirdPartyRequest.idempotency_key == idem_key,
            )
        ).scalar_one_or_none()
        if exists:
            stats["requests_deduplicated"] += 1
            continue

        safe_initiator = normalize_hostname(req.initiator_domain) if req.initiator_domain else None

        if is_tp:
            resolve_domain_ownership(db, dest_domain)
            profile = analyze_domain(db, dest_host, first_party_hostname=site_host)
            tracker_match = domain_repo.match_tracker(dest_host)
            pii_finding = analyze_request_pii_exposure(
                is_third_party=is_tp,
                is_known_tracker=profile.is_known_tracker,
                query_param_names=req.query_param_names,
                identifier_indicators=[i.model_dump() for i in req.identifier_indicators],
            )
            req_evidence_level = pii_finding.evidence_level
            req_confidence = max(profile.detection_confidence, pii_finding.confidence_score)
        else:
            profile = None
            tracker_match = None
            pii_finding = None
            req_evidence_level = "unverified"
            req_confidence = 0.2

        try:
            with db.begin_nested():
                req_row = ThirdPartyRequest(
                    visit_id=visit.id,
                    destination_domain_id=dest_domain.id,
                    idempotency_key=idem_key,
                    is_third_party=is_tp,
                    http_method=req.http_method.upper()[:12],
                    resource_type=req.resource_type[:30],
                    sanitized_path=sanitized_path,
                    query_param_names=redacted_params,
                    identifier_indicators=[i.model_dump() for i in req.identifier_indicators],
                    referer_sent=req.referer_sent,
                    initiator_domain=safe_initiator[:255] if safe_initiator else None,
                    evidence_level=req_evidence_level,
                    confidence_score=req_confidence,
                    status_code=req.status_code,
                    request_size_bytes=req.request_size_bytes,
                    observed_at=req.timestamp,
                )
                db.add(req_row)
                db.flush()
        except IntegrityError:
            stats["requests_deduplicated"] += 1
            continue
        stats["requests_inserted"] += 1

        if not is_tp or profile is None or pii_finding is None:
            continue

        upsert_website_recipient_relationship(
            db=db,
            user_id=user.id,
            site_domain_id=site_domain.id,
            recipient_domain_id=dest_domain.id,
            is_known_tracker=profile.is_known_tracker,
            category=profile.category,
            evidence_level=pii_finding.evidence_level,
            observed_at=req.timestamp,
        )

        # Record evidence-based website -> destination data flow
        upsert_data_flow(
            db=db,
            user_id=user.id,
            visit_id=visit.id,
            site_domain_id=site_domain.id,
            destination_domain_id=dest_domain.id,
            tracker_intel_id=tracker_match.id if tracker_match else None,
            resource_type=req.resource_type,
            is_third_party=True,
            observed_param_names=pii_finding.redacted_param_names,
            evidence_level=pii_finding.evidence_level,
            confidence_score=max(profile.detection_confidence, pii_finding.confidence_score),
            classification=profile.category,
            observed_at=req.timestamp,
        )

        if pii_finding.evidence_level in ("confirmed_pii_transmission", "potential_pii_transmission"):
            rule_code = (
                "BACKEND_DIRECT_IDENTIFIER_3P"
                if pii_finding.evidence_level == "confirmed_pii_transmission"
                else "BACKEND_POTENTIAL_PII_3P"
            )
            det = _insert_detection_if_new(
                db=db,
                user=user,
                device=device,
                visit=visit,
                request_id=req_row.id,
                dest_domain=dest_domain,
                tracker_intel_id=tracker_match.id if tracker_match else None,
                idem_key=_deterministic_key("req-pii", idem_key),
                rule_code=rule_code,
                category="identifier" if not tracker_match else tracker_match.tracker_category,
                source="pii_exposure_analyzer",
                evidence_level=pii_finding.evidence_level,
                confidence_score=pii_finding.confidence_score,
                summary=pii_finding.description,
                payload={
                    "pii_categories": pii_finding.categories,
                    "redacted_params": pii_finding.redacted_param_names,
                    "visibility_limitation": pii_finding.visibility_limitation,
                },
                detected_at=req.timestamp,
            )
            if det:
                stats["detections_inserted"] += 1
                created_detections.append(
                    (
                        det,
                        dest_host,
                        _classify_detection_risk(
                            det.evidence_level,
                            tracker_match.severity_weight if tracker_match else None,
                        ),
                    )
                )
        elif tracker_match:
            det = _insert_detection_if_new(
                db=db,
                user=user,
                device=device,
                visit=visit,
                request_id=req_row.id,
                dest_domain=dest_domain,
                tracker_intel_id=tracker_match.id,
                idem_key=_deterministic_key("req-trk", idem_key),
                rule_code=f"VERIFIED_TRACKER_{tracker_match.tracker_category.upper()}",
                category=tracker_match.tracker_category,
                source=tracker_match.source_list,
                evidence_level="tracking_detected",
                confidence_score=profile.detection_confidence,
                summary=profile.explanation,
                payload={
                    "tracker_name": tracker_match.tracker_name,
                    "organization": profile.organization,
                    "severity_weight": tracker_match.severity_weight,
                    "intelligence_source": profile.intelligence_source,
                },
                detected_at=req.timestamp,
            )
            if det:
                stats["detections_inserted"] += 1
                created_detections.append(
                    (det, dest_host, _classify_detection_risk("tracking_detected", tracker_match.severity_weight))
                )

    for cookie in payload.cookies:
        c_host = normalize_hostname(cookie.domain)
        c_domain = domain_repo.get_or_create_domain(c_host)
        safe_name, auto_redacted = redact_key_name(cookie.redacted_name)
        is_tp = is_third_party_domain(site_host, c_host)

        existing_cookie = db.execute(
            select(CookieMetadata).where(
                CookieMetadata.visit_id == visit.id,
                CookieMetadata.domain_id == c_domain.id,
                CookieMetadata.storage_type == cookie.storage_type,
                CookieMetadata.key_name == safe_name,
            )
        ).scalar_one_or_none()

        if existing_cookie:
            existing_cookie.is_secure = cookie.is_secure
            existing_cookie.is_http_only = cookie.is_http_only
            existing_cookie.same_site = cookie.same_site
            existing_cookie.is_session = cookie.is_session
            existing_cookie.lifetime_days = cookie.lifetime_days
            existing_cookie.approx_size_bytes = cookie.approx_size_bytes
            existing_cookie.observed_at = cookie.observed_at
        else:
            db.add(
                CookieMetadata(
                    visit_id=visit.id,
                    domain_id=c_domain.id,
                    storage_type=cookie.storage_type,
                    key_name=safe_name,
                    was_name_redacted=bool(cookie.was_name_redacted or auto_redacted),
                    is_third_party=is_tp,
                    is_session=cookie.is_session,
                    is_secure=cookie.is_secure,
                    is_http_only=cookie.is_http_only,
                    same_site=cookie.same_site,
                    lifetime_days=cookie.lifetime_days,
                    approx_size_bytes=cookie.approx_size_bytes,
                    observed_at=cookie.observed_at,
                )
            )
        stats["cookies_upserted"] += 1

    REQUEST_DERIVED_RULE_PREFIXES = (
        "KNOWN_TRACKER_",
        "URL_DIRECT_IDENTIFIER_3P",
        "TRACKER_IDENTIFIER_TOKEN_3P",
    )

    for det_in in payload.detections:
        # Skip client detections that duplicate backend request-derived detections when requests were sent
        if payload.requests and det_in.rule_code.startswith(REQUEST_DERIVED_RULE_PREFIXES):
            stats["detections_deduplicated"] += 1
            continue

        dest_host = normalize_hostname(det_in.destination_domain)
        dest_domain = domain_repo.get_or_create_domain(dest_host)
        tracker_match = (
            domain_repo.match_tracker(dest_host)
            if is_third_party_domain(site_host, dest_host)
            else None
        )

        ev_level = det_in.evidence_level
        if ev_level not in CLIENT_ALLOWED_EVIDENCE:
            ev_level = "unverified"
        # Never accept uncorroborated client-claimed confirmed PII without request-level indicator proof
        if ev_level == "confirmed_pii_transmission":
            ev_level = "potential_pii_transmission"

        idem_key = det_in.idempotency_key or _deterministic_key(
            "det", det_in.rule_code, dest_host, det_in.timestamp.isoformat()
        )
        det = _insert_detection_if_new(
            db=db,
            user=user,
            device=device,
            visit=visit,
            request_id=None,
            dest_domain=dest_domain,
            tracker_intel_id=tracker_match.id if tracker_match else None,
            idem_key=idem_key,
            rule_code=det_in.rule_code[:80],
            category=(tracker_match.tracker_category if tracker_match else det_in.category)[:40],
            source=det_in.detection_source[:80],
            evidence_level=ev_level,
            confidence_score=0.90 if tracker_match else 0.55,
            summary=det_in.summary[:1000],
            payload={"client_reported_tracker": det_in.tracker_name, "backend_verified": bool(tracker_match)},
            detected_at=det_in.timestamp,
        )
        if det:
            stats["detections_inserted"] += 1
            created_detections.append(
                (
                    det,
                    dest_host,
                    _classify_detection_risk(ev_level, tracker_match.severity_weight if tracker_match else None),
                )
            )
        else:
            stats["detections_deduplicated"] += 1

    risk_assessment = _compute_backend_risk(db, user, visit)

    alerts_created: list[Alert] = []
    for det, dest_host, risk_cat in created_detections:
        alert = create_alert_if_eligible(
            db=db,
            user=user,
            site_domain=site_host,
            destination_domain=dest_host,
            detection=det,
            risk_category=risk_cat,
            risk_assessment=risk_assessment,
        )
        if alert:
            alerts_created.append(alert)

    if device:
        device.last_seen_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(risk_assessment)
    return visit, stats, risk_assessment, alerts_created


def _insert_detection_if_new(
    db: Session,
    user: User,
    device: BrowserDevice | None,
    visit: WebsiteVisit,
    request_id: UUID | None,
    dest_domain: Domain,
    tracker_intel_id: UUID | None,
    idem_key: str,
    rule_code: str,
    category: str,
    source: str,
    evidence_level: str,
    confidence_score: float,
    summary: str,
    payload: dict[str, Any],
    detected_at: datetime,
) -> DetectionEvent | None:
    existing = db.execute(
        select(DetectionEvent.id).where(
            DetectionEvent.visit_id == visit.id,
            DetectionEvent.idempotency_key == idem_key,
        )
    ).scalar_one_or_none()
    if existing:
        return None

    det = DetectionEvent(
        user_id=user.id,
        device_id=device.id if device else None,
        visit_id=visit.id,
        request_id=request_id,
        destination_domain_id=dest_domain.id,
        tracker_intel_id=tracker_intel_id,
        idempotency_key=idem_key,
        rule_code=rule_code,
        category=category,
        detection_source=source,
        evidence_level=evidence_level,
        confidence_score=confidence_score,
        ml_prediction=None,
        summary=summary,
        evidence_payload=payload,
        detected_at=detected_at,
    )
    db.add(det)
    db.flush()
    return det
