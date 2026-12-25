from datetime import datetime, timezone


def test_recipient_intelligence_centre_end_to_end(client, register_and_login):
    ctx = register_and_login()
    now = datetime.now(timezone.utc).isoformat()

    # Ingest verified tracker, benign infra, unknown 3P, and direct identifier indicator
    ing = client.post(
        "/api/v1/ingestion/batch",
        json={
            "visit": {
                "visitId": "rcp-visit-1",
                "domain": "techblog.example.com",
                "pageUrlSanitized": "https://techblog.example.com/post",
                "startedAt": now,
            },
            "requests": [
                {
                    "id": "rcp-req-1",
                    "firstPartyDomain": "techblog.example.com",
                    "destinationDomain": "stats.g.doubleclick.net",
                    "sanitizedUrl": "https://stats.g.doubleclick.net/collect",
                    "initiatorDomain": "techblog.example.com",
                    "resourceType": "image",
                    "httpMethod": "GET",
                    "queryParamNames": ["email", "auth_token"],
                    "identifierIndicators": [
                        {"paramName": "email", "patternType": "email_pattern", "sha256Prefix": "112233445566"}
                    ],
                    "timestamp": now,
                },
                {
                    "id": "rcp-req-2",
                    "firstPartyDomain": "techblog.example.com",
                    "destinationDomain": "fonts.gstatic.com",
                    "sanitizedUrl": "https://fonts.gstatic.com/s/inter.woff2",
                    "initiatorDomain": "techblog.example.com",
                    "resourceType": "font",
                    "httpMethod": "GET",
                    "timestamp": now,
                },
                {
                    "id": "rcp-req-3",
                    "firstPartyDomain": "techblog.example.com",
                    "destinationDomain": "mystery-partner.example.net",
                    "sanitizedUrl": "https://mystery-partner.example.net/widget",
                    "initiatorDomain": "techblog.example.com",
                    "resourceType": "script",
                    "httpMethod": "GET",
                    "timestamp": now,
                },
            ],
            "cookies": [],
            "detections": [],
        },
        headers=ctx["headers"],
    )
    assert ing.status_code == 202, ing.text

    # 1. Overview KPIs reflect actual DB records
    ov = client.get("/api/v1/recipients/overview", headers=ctx["headers"])
    assert ov.status_code == 200
    o = ov.json()
    assert o["total_unique_third_party_domains"] == 3
    assert o["known_tracker_domains"] >= 1
    assert o["unverified_domains"] >= 1
    assert o["websites_contacting_third_parties"] == 1
    assert o["evidence_breakdown"]["confirmed_pii_transmission"] == 1
    assert o["evidence_breakdown"]["unverified"] == 2

    # 2. Request Explorer (flat + grouped) + redaction check
    flat = client.get("/api/v1/recipients/requests?grouped=false", headers=ctx["headers"])
    assert flat.status_code == 200
    assert flat.json()["total"] == 3
    assert "auth_token" not in flat.text  # Strictly redacted!

    grouped = client.get("/api/v1/recipients/requests?grouped=true&sort_by=frequency", headers=ctx["headers"])
    assert grouped.status_code == 200
    assert grouped.json()["total"] == 3

    # 3. Domain Investigation: verified vs inferred vs unknown honesty
    inv_inferred = client.get("/api/v1/recipients/domains/stats.g.doubleclick.net", headers=ctx["headers"])
    assert inv_inferred.status_code == 200
    inv = inv_inferred.json()
    assert inv["is_known_tracker"] is True
    assert inv["organisation"]["name"] == "Google LLC"
    assert inv["organisation"]["parent_organisation"] == "Alphabet Inc."
    assert inv["total_requests"] == 1
    assert len(inv["confirmed_facts"]) >= 1
    assert len(inv["visibility_limitation"]) > 10

    inv_unknown = client.get("/api/v1/recipients/domains/mystery-partner.example.net", headers=ctx["headers"])
    assert inv_unknown.status_code == 200
    assert inv_unknown.json()["organisation"] is None
    assert inv_unknown.json()["ownership_status"] == "unknown"

    # 4. Organisations Directory & Detail
    orgs = client.get("/api/v1/recipients/organisations", headers=ctx["headers"])
    assert orgs.status_code == 200
    assert orgs.json()["total"] >= 1
    google_org = next((x for x in orgs.json()["items"] if x["name"] == "Google LLC"), None)
    assert google_org is not None
    org_detail = client.get(f"/api/v1/recipients/organisations/{google_org['id']}", headers=ctx["headers"])
    assert org_detail.status_code == 200
    assert len(org_detail.json()["domains"]) >= 1

    # 5. 3-Tier Relationship Graph (Site -> 3P Domain -> Org)
    graph = client.get("/api/v1/recipients/graph", headers=ctx["headers"])
    assert graph.status_code == 200
    edges = graph.json()["edges"]
    assert len(edges) == 3
    assert any(e["organisation"] == "Google LLC" for e in edges)

    # 6. Historical Recipient Activity
    hist = client.get("/api/v1/recipients/history?days=30&site=techblog", headers=ctx["headers"])
    assert hist.status_code == 200
    assert len(hist.json()["items"]) == 3
    assert all(item["is_newly_appeared"] is True for item in hist.json()["items"])

    # 7. Transmission Evidence Viewer
    ev = client.get("/api/v1/recipients/evidence?classification=confirmed_pii_transmission", headers=ctx["headers"])
    assert ev.status_code == 200
    assert ev.json()["total"] == 1
    assert "limitations" in ev.json()["items"][0]
