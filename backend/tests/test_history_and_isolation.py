from datetime import datetime, timezone


def test_user_data_isolation_and_history_endpoints(client, register_and_login):
    user_a = register_and_login()
    user_b = register_and_login()

    now = datetime.now(timezone.utc).isoformat()
    ingest = client.post(
        "/api/v1/ingestion/batch",
        json={
            "visit": {
                "visitId": "iso-visit-a",
                "domain": "private-site-a.example.org",
                "pageUrlSanitized": "https://private-site-a.example.org/",
                "startedAt": now,
            },
            "requests": [
                {
                    "id": "iso-req-1",
                    "firstPartyDomain": "private-site-a.example.org",
                    "destinationDomain": "www.google-analytics.com",
                    "sanitizedUrl": "https://www.google-analytics.com/g/collect",
                    "resourceType": "xmlhttprequest",
                    "httpMethod": "POST",
                    "timestamp": now,
                }
            ],
            "cookies": [],
            "detections": [],
        },
        headers=user_a["headers"],
    )
    assert ingest.status_code == 202
    visit_id_a = ingest.json()["visit_id"]

    # User A sees their visit, summary & detections
    summary_a = client.get("/api/v1/summary", headers=user_a["headers"]).json()
    assert summary_a["total_websites_monitored"] == 1
    assert summary_a["known_trackers_detected"] >= 1

    # User B MUST NOT see User A's visit, history, detections, or summary
    summary_b = client.get("/api/v1/summary", headers=user_b["headers"]).json()
    assert summary_b["total_websites_monitored"] == 0
    assert summary_b["total_visits"] == 0

    history_b = client.get("/api/v1/websites", headers=user_b["headers"]).json()
    assert history_b["total"] == 0

    cross_access = client.get(f"/api/v1/visits/{visit_id_a}", headers=user_b["headers"])
    assert cross_access.status_code == 404

    # User-controlled deletion removes all personal data cleanly
    deleted = client.delete("/api/v1/auth/data", headers=user_a["headers"])
    assert deleted.status_code == 200
    assert client.get("/api/v1/auth/me", headers=user_a["headers"]).status_code == 401
