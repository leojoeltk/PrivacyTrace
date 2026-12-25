def test_health_and_database_migrations(client, db_tables):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["database"] == "ok"
    assert body["redis"] == "ok"

    expected_tables = {
        "users",
        "browser_devices",
        "refresh_tokens",
        "domains",
        "tracker_intelligence",
        "website_visits",
        "third_party_requests",
        "cookies_metadata",
        "detection_events",
        "privacy_risk_assessments",
        "alerts",
        "privacy_requests",
        "consent_records",
        "audit_logs",
    }
    assert expected_tables.issubset(db_tables)


def test_register_duplicate_login_refresh_logout(client, register_and_login):
    ctx = register_and_login()
    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": ctx["email"], "password": ctx["password"]},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": ctx["email"], "password": "WrongPassword!123"},
    )
    assert bad.status_code == 401

    # Profile accessible with valid access token
    me = client.get("/api/v1/auth/me", headers=ctx["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == ctx["email"]

    # Refresh token rotation succeeds once, then fails if replayed
    old_refresh = ctx["tokens"]["refresh_token"]
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref.status_code == 200
    new_tokens = ref.json()

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401

    # Logout revokes the new refresh token
    new_headers = {"Authorization": f"Bearer {new_tokens['access_token']}"}
    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers=new_headers,
    )
    assert logout.status_code == 200

    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert after_logout.status_code == 401


def test_device_registration_status_and_revocation(client, register_and_login):
    ctx = register_and_login()

    reg = client.post(
        "/api/v1/devices",
        json={"device_name": "Chrome Windows 11", "browser_family": "chrome", "extension_version": "0.2.0"},
        headers=ctx["headers"],
    )
    assert reg.status_code == 201
    device = reg.json()
    assert device["device_token"].startswith("ptd_")

    device_headers = {"X-Device-Token": device["device_token"]}
    status_update = client.patch(
        "/api/v1/devices/status",
        json={"monitoring_enabled": True, "extension_version": "0.2.1"},
        headers=device_headers,
    )
    assert status_update.status_code == 200
    assert status_update.json()["extension_version"] == "0.2.1"

    revoke = client.post(f"/api/v1/devices/{device['id']}/revoke", headers=ctx["headers"])
    assert revoke.status_code == 200

    denied = client.patch(
        "/api/v1/devices/status",
        json={"monitoring_enabled": False},
        headers=device_headers,
    )
    assert denied.status_code == 401


def test_unauthenticated_access_blocked(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/websites").status_code == 401
    assert client.get("/api/v1/alerts").status_code == 401
    assert client.post("/api/v1/ingestion/batch", json={}).status_code == 401


def test_one_time_pairing_code_claim_and_replay_rejected(client, register_and_login):
    ctx = register_and_login()
    issued = client.post(
        "/api/v1/devices/pairing-code",
        json={"device_name": "Bridge Chrome", "browser_family": "chrome", "extension_version": "0.2.0"},
        headers=ctx["headers"],
    )
    assert issued.status_code == 200, issued.text
    code = issued.json()["pairing_code"]
    assert code.startswith("ptc_")

    # First claim succeeds and returns real ptd_ device token
    claimed = client.post("/api/v1/devices/claim", json={"pairing_code": code})
    assert claimed.status_code == 201, claimed.text
    assert claimed.json()["device_token"].startswith("ptd_")

    # Replay of same single-use code MUST fail with 401
    replay = client.post("/api/v1/devices/claim", json={"pairing_code": code})
    assert replay.status_code == 401
