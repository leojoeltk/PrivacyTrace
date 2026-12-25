"""End-to-end integration tests for Phase 7 Privacy Rights Engine against PostgreSQL."""
from __future__ import annotations

import io
import uuid

from fastapi.testclient import TestClient

from app.services.privacy_rights.verification_engine import UNVERIFIED_ORG_REPORTED_MESSAGE


def test_phase7_full_privacy_rights_workflow_and_isolation(client: TestClient, register_and_login):
    user_a = register_and_login()
    user_b = register_and_login()
    headers_a = user_a["headers"]
    headers_b = user_b["headers"]

    # 1. Manual organisation registration (private to user A)
    org_name = f"Test Org {uuid.uuid4().hex[:6]}"
    org_res = client.post(
        "/api/organisations",
        headers=headers_a,
        json={
            "name": org_name,
            "legal_entity_name": f"{org_name} Pvt Ltd",
            "category": "analytics",
            "official_website_url": "https://example.com",
            "privacy_policy_url": "https://example.com/privacy",
            "privacy_request_url": "https://example.com/privacy-request",
            "ownership_status": "manual",
            "ownership_evidence": "User verified privacy notice",
        },
    )
    assert org_res.status_code == 201, org_res.text
    org_id = org_res.json()["id"]

    # User B must NOT see User A's manually registered organisation
    b_org = client.get(f"/api/organisations/{org_id}", headers=headers_b)
    assert b_org.status_code == 404

    # 2. Record consent & withdraw consent (explicit confirmation required)
    consent_res = client.post(
        "/api/consents",
        headers=headers_a,
        json={
            "organisation_id": org_id,
            "purpose": "Targeted Advertising",
            "status": "granted",
            "is_optional": True,
        },
    )
    assert consent_res.status_code == 201, consent_res.text
    consent_id = consent_res.json()["id"]

    # Withdrawal without confirmation fails
    bad_wd = client.post(
        f"/api/consents/{consent_id}/withdraw",
        headers=headers_a,
        json={"confirmed_by_user": False},
    )
    assert bad_wd.status_code == 400

    wd = client.post(
        f"/api/consents/{consent_id}/withdraw",
        headers=headers_a,
        json={"confirmed_by_user": True, "notes": "Withdrawn via dashboard"},
    )
    assert wd.status_code == 200
    assert wd.json()["status"] == "withdrawn"
    assert wd.json()["automatic_deletion_performed"] is False

    # 3. Create deletion request draft (guardian mode test included)
    req_res = client.post(
        "/api/privacy-requests",
        headers=headers_a,
        json={
            "organisation_id": org_id,
            "request_type": "data_deletion",
            "jurisdiction": "IN",
            "contact_email": "verify-me@example.com",
            "data_categories": ["cookies", "tracking_id"],
            "guardian_assisted": True,
        },
    )
    assert req_res.status_code == 201, req_res.text
    req_data = req_res.json()
    req_id = req_data["id"]
    assert req_data["status"] == "draft"
    assert req_data["latest_verification"]["verification_level"] == 0

    # User B cannot access User A's request
    assert client.get(f"/api/privacy-requests/{req_id}", headers=headers_b).status_code == 404

    # Cannot submit before approval
    early_sub = client.post(
        f"/api/privacy-requests/{req_id}/submit",
        headers=headers_a,
        json={"submission_method": "recorded_manual", "confirmed_by_user": True},
    )
    assert early_sub.status_code == 400

    # Guardian-assisted request requires guardian confirmation
    bad_app = client.post(
        f"/api/privacy-requests/{req_id}/approve",
        headers=headers_a,
        json={"confirmed_by_user": True, "guardian_confirmed": False},
    )
    assert bad_app.status_code == 400

    app_ok = client.post(
        f"/api/privacy-requests/{req_id}/approve",
        headers=headers_a,
        json={"confirmed_by_user": True, "guardian_confirmed": True},
    )
    assert app_ok.status_code == 200
    assert app_ok.json()["status"] == "ready_for_submission"

    # 4. Submit manually & verify duplicate prevention
    sub_ok = client.post(
        f"/api/privacy-requests/{req_id}/submit",
        headers=headers_a,
        json={
            "submission_method": "recorded_manual",
            "confirmed_by_user": True,
            "organisation_reference_number": "ORG-REF-100",
        },
    )
    assert sub_ok.status_code == 200, sub_ok.text
    assert sub_ok.json()["status"] == "submitted"
    assert sub_ok.json()["latest_verification"]["verification_level"] == 1

    dup = client.post(
        f"/api/privacy-requests/{req_id}/submit",
        headers=headers_a,
        json={"submission_method": "recorded_manual", "confirmed_by_user": True},
    )
    assert dup.status_code == 409

    # 5. Encrypted Evidence Vault upload with auto-redaction + isolation + download + delete
    ev_res = client.post(
        f"/api/privacy-requests/{req_id}/evidence",
        headers=headers_a,
        files={"file": ("receipt.txt", io.BytesIO(b"Receipt OK token=secret123456"), "text/plain")},
        data={"evidence_type": "submission_confirmation", "title": "Portal Receipt"},
    )
    assert ev_res.status_code == 201, ev_res.text
    ev_id = ev_res.json()["id"]
    assert ev_res.json()["redaction_count"] >= 1
    assert ev_res.json()["encrypted_at_rest"] is True

    # User B cannot download User A's evidence
    assert client.get(f"/api/evidence-vault/{ev_id}/download", headers=headers_b).status_code == 404

    dl = client.get(f"/api/evidence-vault/{ev_id}/download", headers=headers_a)
    assert dl.status_code == 200
    assert b"secret123456" not in dl.content
    assert b"Receipt OK" in dl.content

    # 6. Record org-reported deletion response (flagged as test mock!)
    resp_ok = client.post(
        f"/api/privacy-requests/{req_id}/responses",
        headers=headers_a,
        json={
            "response_type": "deleted_claimed",
            "summary": "Organisation reported records deleted from active marketing DB.",
            "scope_claimed": "Active marketing DB only",
            "retention_reasons": "30-day encrypted backup overwrite",
            "source": "mock_test",
            "is_test_mock": True,
        },
    )
    assert resp_ok.status_code == 201, resp_ok.text
    assert resp_ok.json()["request_status"] == "completed_org_reported"
    assert resp_ok.json()["is_test_mock"] is True
    assert resp_ok.json()["verification"]["verification_level"] == 3
    assert resp_ok.json()["verification"]["status_message"] == UNVERIFIED_ORG_REPORTED_MESSAGE

    # 7. Overview KPIs reflect actual DB records
    ov = client.get("/api/privacy-rights/overview", headers=headers_a)
    assert ov.status_code == 200
    assert ov.json()["requests_submitted"] >= 1
    assert ov.json()["organisation_reported_deletions"] >= 1
    assert ov.json()["independently_verified_outcomes"] == 0
    assert ov.json()["evidence_vault_items"] >= 1

    # 8. Delete evidence permanently
    del_ev = client.delete(f"/api/evidence-vault/{ev_id}", headers=headers_a)
    assert del_ev.status_code == 200
    assert client.get(f"/api/evidence-vault/{ev_id}/download", headers=headers_a).status_code == 404
