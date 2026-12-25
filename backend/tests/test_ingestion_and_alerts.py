from datetime import datetime, timezone


def _sample_phase2_payload(visit_id: str, email_indicator: bool = False):
    now = datetime.now(timezone.utc).isoformat()
    indicators = (
        [{"paramName": "email", "patternType": "email_pattern", "sha256Prefix": "a1b2c3d4e5f6"}]
        if email_indicator
        else []
    )
    return {
        "visit": {
            "visitId": visit_id,
            "domain": "news.example.com",
            "pageUrlSanitized": "https://news.example.com/article?secret=should_be_stripped",
            "startedAt": now,
        },
        "requests": [
            {
                "id": f"req-{visit_id}-1",
                "firstPartyDomain": "news.example.com",
                "destinationDomain": "stats.g.doubleclick.net",
                "sanitizedUrl": "https://stats.g.doubleclick.net/collect",
                "resourceType": "image",
                "httpMethod": "GET",
                "isPixelHeuristic": True,
                "queryParamNames": ["uid", "session_token"],
                "identifierIndicators": indicators,
                "timestamp": now,
            },
            {
                "id": f"req-{visit_id}-2",
                "firstPartyDomain": "news.example.com",
                "destinationDomain": "cdn.news.example.com",
                "sanitizedUrl": "https://cdn.news.example.com/app.js",
                "resourceType": "script",
                "httpMethod": "GET",
                "queryParamNames": [],
                "identifierIndicators": [],
                "timestamp": now,
            },
        ],
        "cookies": [
            {
                "domain": ".doubleclick.net",
                "storageType": "cookie",
                "redactedName": "IDE",
                "wasNameRedacted": False,
                "isSecure": True,
                "isHttpOnly": True,
                "sameSite": "no_restriction",
                "isSession": False,
                "lifetimeDays": 365.0,
                "observedAt": now,
            },
            {
                "domain": "news.example.com",
                "storageType": "cookie",
                "redactedName": "session_token",
                "wasNameRedacted": False,
                "isSecure": False,
                "isHttpOnly": True,
                "sameSite": "lax",
                "isSession": True,
                "observedAt": now,
            },
        ],
        "detections": [
            {
                "id": f"det-{visit_id}-1",
                "ruleCode": "KNOWN_TRACKER_ADVERTISING",
                "siteDomain": "news.example.com",
                "destinationDomain": "stats.g.doubleclick.net",
                "trackerName": "Google DoubleClick",
                "category": "advertising",
                "detectionSource": "privacytrace_curated_seed",
                "evidenceLevel": "tracking_detected",
                "summary": "Known advertising tracker contacted.",
                "timestamp": now,
            }
        ],
    }


def test_ingestion_idempotency_backend_revalidation_and_alerts(client, register_and_login):
    ctx = register_and_login()
    dev = client.post(
        "/api/v1/devices",
        json={"device_name": "Extension Test", "browser_family": "chrome", "extension_version": "0.2.0"},
        headers=ctx["headers"],
    ).json()
    dev_headers = {"X-Device-Token": dev["device_token"]}

    payload = _sample_phase2_payload("visit-idem-001", email_indicator=True)
    res1 = client.post("/api/v1/ingestion/batch", json=payload, headers=dev_headers)
    assert res1.status_code == 202, res1.text
    b1 = res1.json()
    assert b1["requests_inserted"] == 2
    assert b1["cookies_upserted"] == 2
    assert b1["detections_inserted"] == 1  # Single canonical backend-verified detection (no double-count!)
    assert b1["detections_deduplicated"] == 1  # Duplicate client KNOWN_TRACKER_* deduped
    assert b1["alerts_created"] >= 1
    assert b1["risk_assessment"]["risk_category"] == "high"
    assert b1["risk_assessment"]["ml_status"] == "insufficient_baseline"

    # Re-submitting exact same batch MUST deduplicate requests, detections & alerts
    res2 = client.post("/api/v1/ingestion/batch", json=payload, headers=dev_headers)
    assert res2.status_code == 202
    b2 = res2.json()
    assert b2["requests_inserted"] == 0
    assert b2["requests_deduplicated"] == 2
    assert b2["detections_inserted"] == 0
    assert b2["alerts_created"] == 0

    # Verify raw query string was stripped and sensitive cookie name redacted server-side
    detail = client.get(f"/api/v1/visits/{b1['visit_id']}", headers=ctx["headers"])
    assert detail.status_code == 200
    assert "should_be_stripped" not in detail.text
    assert "stats.g.doubleclick.net" in detail.json()["third_party_domains"]
    assert "cdn.news.example.com" not in detail.json()["third_party_domains"]  # 1P subdomain!

    # Verify alert retrieval & status transition
    alerts_res = client.get("/api/v1/alerts?status=unread", headers=ctx["headers"])
    assert alerts_res.status_code == 200
    alerts = alerts_res.json()["items"]
    assert len(alerts) >= 1

    alert_id = alerts[0]["id"]
    ack = client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "read"}, headers=ctx["headers"])
    assert ack.status_code == 200
    assert ack.json()["status"] == "read"
    assert ack.json()["acknowledged_at"] is not None


def test_invalid_extra_fields_rejected(client, register_and_login):
    ctx = register_and_login()
    bad_payload = _sample_phase2_payload("visit-bad-001")
    # Inject forbidden raw cookie value field — strict Pydantic extra="forbid" must reject!
    bad_payload["cookies"][0]["value"] = "SECRET_COOKIE_VALUE"
    res = client.post("/api/v1/ingestion/batch", json=bad_payload, headers=ctx["headers"])
    assert res.status_code == 422
