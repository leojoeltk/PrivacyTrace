from datetime import datetime, timedelta, timezone

from app.intelligence.cookie_intelligence import analyze_cookies_metadata
from app.intelligence.pii_analyzer import analyze_request_pii_exposure
from app.intelligence.risk_engine import calculate_explainable_risk
from app.intelligence.tracker_intelligence import (
    parse_disconnect_payload,
    validate_safe_external_https_url,
)
from app.models.telemetry import CookieMetadata


def test_domain_intelligence_known_vs_benign_vs_unknown(client, register_and_login):
    ctx = register_and_login()

    known = client.get(
        "/api/v1/intelligence/domains/stats.g.doubleclick.net?first_party=news.example.com",
        headers=ctx["headers"],
    )
    assert known.status_code == 200
    k = known.json()
    assert k["is_known_tracker"] is True
    assert k["is_third_party"] is True
    assert k["category"] == "advertising"
    assert k["detection_confidence"] >= 0.85

    benign = client.get(
        "/api/v1/intelligence/domains/fonts.gstatic.com?first_party=news.example.com",
        headers=ctx["headers"],
    )
    assert benign.status_code == 200
    b = benign.json()
    assert b["is_known_tracker"] is False
    assert b["category"] == "fonts_utility"

    unknown = client.get(
        "/api/v1/intelligence/domains/unlisted-partner.example.org?first_party=news.example.com",
        headers=ctx["headers"],
    )
    assert unknown.status_code == 200
    assert unknown.json()["is_known_tracker"] is False
    assert unknown.json()["category"] == "unknown"


def test_pii_exposure_classification_and_redaction():
    # Plain unknown 3P request -> unverified (never claims PII sharing)
    plain = analyze_request_pii_exposure(
        is_third_party=True, is_known_tracker=False, query_param_names=["v"], identifier_indicators=[]
    )
    assert plain.evidence_level == "unverified"

    # Known tracker without identifier -> tracking_detected only
    trk = analyze_request_pii_exposure(
        is_third_party=True, is_known_tracker=True, query_param_names=["tid"], identifier_indicators=[]
    )
    assert trk.evidence_level == "tracking_detected"

    # Sensitive param + prohibited secret param -> potential_pii_transmission + redacted
    pot = analyze_request_pii_exposure(
        is_third_party=True,
        is_known_tracker=True,
        query_param_names=["user_email", "auth_token"],
        identifier_indicators=[],
    )
    assert pot.evidence_level == "potential_pii_transmission"
    assert "[REDACTED_SENSITIVE]" in pot.redacted_param_names
    assert "auth_token" not in pot.redacted_param_names

    # Direct email indicator -> confirmed_pii_transmission
    conf = analyze_request_pii_exposure(
        is_third_party=True,
        is_known_tracker=True,
        query_param_names=["email"],
        identifier_indicators=[{"paramName": "email", "patternType": "email_pattern", "sha256Prefix": "abcdef123456"}],
    )
    assert conf.evidence_level == "confirmed_pii_transmission"
    assert "email_address" in conf.categories


def test_cookie_intelligence_nuanced_analysis():
    cookies = [
        CookieMetadata(
            visit_id="00000000-0000-0000-0000-000000000001",
            domain_id="00000000-0000-0000-0000-000000000002",
            storage_type="cookie",
            key_name="IDE",
            was_name_redacted=False,
            is_third_party=True,
            is_session=False,
            is_secure=True,
            is_http_only=True,
            same_site="no_restriction",
            lifetime_days=365.0,
        ),
        CookieMetadata(
            visit_id="00000000-0000-0000-0000-000000000001",
            domain_id="00000000-0000-0000-0000-000000000003",
            storage_type="cookie",
            key_name="theme",
            was_name_redacted=False,
            is_third_party=False,
            is_session=True,
            is_secure=True,
            is_http_only=False,
            same_site="lax",
            lifetime_days=None,
        ),
    ]
    report = analyze_cookies_metadata(cookies)
    assert report.third_party_count == 1
    assert report.samesite_none_count == 1
    assert any(f.severity == "medium" for f in report.findings)
    assert any(f.severity == "informational" for f in report.findings)


def test_explainable_risk_scoring_prevents_false_high():
    # Many benign 3P domains alone must NOT produce High or Critical
    benign = calculate_explainable_risk(
        distinct_tracker_domains=0,
        high_severity_tracker_domains=0,
        distinct_third_party_domains=15,
        has_confirmed_pii=False,
        has_potential_pii=False,
        third_party_persistent_samesite_none=0,
        insecure_sensitive_cookies=0,
        behaviour_anomaly_points=0,
        behaviour_anomalies=[],
    )
    assert benign.risk_category == "low"
    assert benign.total_score < 25

    # Combined confirmed PII + high-severity trackers + anomaly -> Critical
    crit = calculate_explainable_risk(
        distinct_tracker_domains=4,
        high_severity_tracker_domains=3,
        distinct_third_party_domains=10,
        has_confirmed_pii=True,
        has_potential_pii=False,
        third_party_persistent_samesite_none=2,
        insecure_sensitive_cookies=1,
        behaviour_anomaly_points=12,
        behaviour_anomalies=[{"code": "TRACKER_SPIKE", "description": "Spike", "points": 12}],
        ml_anomaly_score=15,
        ml_explanation="ML deviation",
    )
    assert crit.risk_category == "critical"
    assert crit.total_score >= 75
    assert len(crit.reasons) >= 4


def test_disconnect_parser_and_ssrf_guard():
    sample = {
        "categories": {
            "Advertising": [{"TestAd": {"https://testad.com/": ["testad.com", "cdn.testad.com"]}}],
            "FingerprintingInvasive": [{"FpCo": {"https://fpco.com/": ["fpco.com"]}}],
        }
    }
    parsed = parse_disconnect_payload(sample)
    assert len(parsed) == 3
    assert any(p["category"] == "fingerprinting" for p in parsed)

    for bad_url in ("http://raw.githubusercontent.com/a", "https://127.0.0.1/list.json", "https://evil.example.com/list.json"):
        try:
            validate_safe_external_https_url(bad_url)
            raise AssertionError(f"Should have blocked {bad_url}")
        except ValueError:
            pass


def test_end_to_end_data_flow_behaviour_evidence_and_risk_weights(client, register_and_login):
    ctx = register_and_login()
    base_time = datetime.now(timezone.utc) - timedelta(hours=4)

    # Create 3 baseline visits to establish real history for shop.example.com
    for i in range(3):
        t = (base_time + timedelta(minutes=i * 15)).isoformat()
        res = client.post(
            "/api/v1/ingestion/batch",
            json={
                "visit": {
                    "visitId": f"beh-visit-{i}",
                    "domain": "shop.example.com",
                    "pageUrlSanitized": "https://shop.example.com/",
                    "startedAt": t,
                },
                "requests": [
                    {
                        "id": f"beh-req-{i}",
                        "firstPartyDomain": "shop.example.com",
                        "destinationDomain": "www.google-analytics.com",
                        "sanitizedUrl": "https://www.google-analytics.com/g/collect",
                        "resourceType": "xmlhttprequest",
                        "httpMethod": "POST",
                        "timestamp": t,
                    }
                ],
                "cookies": [],
                "detections": [],
            },
            headers=ctx["headers"],
        )
        assert res.status_code == 202

    # 4th visit introduces sudden new trackers -> triggers behavioural anomaly!
    t4 = datetime.now(timezone.utc).isoformat()
    spike = client.post(
        "/api/v1/ingestion/batch",
        json={
            "visit": {
                "visitId": "beh-visit-spike",
                "domain": "shop.example.com",
                "pageUrlSanitized": "https://shop.example.com/checkout",
                "startedAt": t4,
            },
            "requests": [
                {
                    "id": "spike-req-1",
                    "firstPartyDomain": "shop.example.com",
                    "destinationDomain": "criteo.com",
                    "sanitizedUrl": "https://criteo.com/sync",
                    "resourceType": "script",
                    "httpMethod": "GET",
                    "timestamp": t4,
                },
                {
                    "id": "spike-req-2",
                    "firstPartyDomain": "shop.example.com",
                    "destinationDomain": "taboola.com",
                    "sanitizedUrl": "https://taboola.com/libtrc",
                    "resourceType": "script",
                    "httpMethod": "GET",
                    "timestamp": t4,
                },
                {
                    "id": "spike-req-3",
                    "firstPartyDomain": "shop.example.com",
                    "destinationDomain": "fpjs.io",
                    "sanitizedUrl": "https://fpjs.io/agent",
                    "resourceType": "script",
                    "httpMethod": "GET",
                    "timestamp": t4,
                },
            ],
            "cookies": [],
            "detections": [],
        },
        headers=ctx["headers"],
    )
    assert spike.status_code == 202
    reasons_codes = {r["code"] for r in spike.json()["risk_assessment"]["reasons"]}
    assert "NEW_THIRD_PARTY_SERVICES" in reasons_codes or "TRACKER_SPIKE" in reasons_codes

    # Verify data flows persisted cleanly
    flows = client.get("/api/v1/intelligence/data-flows", headers=ctx["headers"])
    assert flows.status_code == 200
    assert flows.json()["total"] >= 4

    # Verify evidence dossier endpoint returns full explanation + visibility limitation
    dets = client.get("/api/v1/detections", headers=ctx["headers"]).json()["items"]
    assert len(dets) >= 1
    ev = client.get(f"/api/v1/intelligence/evidence/{dets[0]['id']}", headers=ctx["headers"])
    assert ev.status_code == 200
    assert "visibility_limitation" in ev.json()
    assert ev.json()["confidence_score"] > 0

    # Verify configurable risk weights API
    put_w = client.put(
        "/api/v1/intelligence/risk-weights",
        json={"weights": {"tracker_domain": 1.5, "pii_evidence": 1.2}},
        headers=ctx["headers"],
    )
    assert put_w.status_code == 200
    assert put_w.json()["weights"]["tracker_domain"] == 1.5

    # Verify ML honest evaluation endpoint returns valid JSON (never crashes or fakes data)
    ml_eval = client.post("/api/v1/intelligence/ml/evaluate", headers=ctx["headers"])
    assert ml_eval.status_code == 200
    assert ml_eval.json()["status"] in ("evaluated", "insufficient_real_data")
