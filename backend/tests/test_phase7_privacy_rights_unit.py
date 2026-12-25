"""Pure unit tests for Phase 7 encryption, redaction, templates, verification & mock submission adapter."""
from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import httpx
import pytest

from app.core.vault_crypto import (
    decrypt_bytes,
    decrypt_text,
    encrypt_bytes,
    encrypt_text,
    redact_sensitive_text,
    sanitize_filename,
    validate_evidence_upload,
    validate_safe_url,
)
from app.services.privacy_rights.jurisdictions import (
    generate_followup_template,
    generate_request_template,
    list_jurisdictions,
)
from app.services.privacy_rights.submission_service import build_mailto_draft, submit_via_official_api
from app.services.privacy_rights.verification_engine import (
    UNVERIFIED_ORG_REPORTED_MESSAGE,
    evaluate_verification,
)


def test_vault_aes256gcm_roundtrip_and_aad_isolation():
    plaintext = b"Receipt #9921 for deletion request"
    blob = encrypt_bytes(plaintext, aad=b"user-a")
    assert blob != plaintext
    assert decrypt_bytes(blob, aad=b"user-a") == plaintext

    with pytest.raises(ValueError):
        decrypt_bytes(blob, aad=b"user-b")

    tampered = blob[:-1] + bytes([blob[-1] ^ 0xFF])
    with pytest.raises(ValueError):
        decrypt_bytes(tampered, aad=b"user-a")


def test_vault_encrypt_decrypt_text():
    enc = encrypt_text("person@example.com", aad="u1")
    assert enc is not None
    assert "person@example.com" not in enc
    assert decrypt_text(enc, aad="u1") == "person@example.com"
    assert encrypt_text("   ") is None


def test_sensitive_text_redaction():
    sample = (
        "password=SuperSecret123 token=abcdef123456\n"
        "Cookie: session=xyz987\n"
        "ptd_1234567890abcdefghijklmnop\n"
        "4111-1111-1111-1111"
    )
    redacted, count = redact_sensitive_text(sample)
    assert count == 5
    assert "SuperSecret123" not in redacted
    assert "abcdef123456" not in redacted
    assert "xyz987" not in redacted
    assert "ptd_1234567890" not in redacted
    assert "4111-1111-1111-1111" not in redacted


def test_upload_validation_and_filename_sanitization():
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    safe, mime = validate_evidence_upload("confirmation.pdf", "application/pdf", 1024)
    assert safe == "confirmation.pdf"
    assert mime == "application/pdf"

    with pytest.raises(ValueError):
        validate_evidence_upload("malware.exe", "application/octet-stream", 100)
    with pytest.raises(ValueError):
        validate_evidence_upload("empty.txt", "text/plain", 0)
    with pytest.raises(ValueError):
        validate_evidence_upload("huge.pdf", "application/pdf", 50 * 1024 * 1024)


def test_validate_safe_url_blocks_javascript():
    assert validate_safe_url("https://policies.google.com/privacy") == "https://policies.google.com/privacy"
    with pytest.raises(ValueError):
        validate_safe_url("javascript:alert(1)")
    with pytest.raises(ValueError):
        validate_safe_url("data:text/html,hi")


def test_jurisdiction_templates_cover_all_types_and_avoid_unverified_deadlines():
    jurisdictions = list_jurisdictions()
    codes = {j["code"] for j in jurisdictions}
    assert "IN" in codes
    assert "EU_EEA" in codes

    for rtype in (
        "data_deletion",
        "erasure",
        "consent_withdrawal",
        "data_access",
        "data_correction",
        "opt_out",
        "data_sharing_inquiry",
    ):
        tpl = generate_request_template(
            request_type=rtype,
            organisation_name="Acme Analytics",
            jurisdiction="IN",
            observed_domain="track.acme.example",
            guardian_assisted=True,
        )
        assert "Acme Analytics" in tpl["body"]
        assert "DPDP Act, 2023" in tpl["body"]
        assert "Guardian-Assisted Notice" in tpl["body"]
        assert "not legal advice" in tpl["disclaimer"].lower()

    fu = generate_followup_template(
        organisation_name="Acme Analytics",
        request_type="data_deletion",
        reference_code="PTR-2026-ABC123",
        org_reference_number="TICKET-77",
        submitted_date="2026-12-01",
    )
    assert "PTR-2026-ABC123" in fu
    assert "TICKET-77" in fu


def test_mailto_draft_uri():
    uri = build_mailto_draft("privacy@example.com", "Deletion Request", "Hello team")
    assert uri is not None and uri.startswith("mailto:privacy%40example.com")
    assert build_mailto_draft(None, "Subject", "Body") is None


def test_verification_engine_levels_0_to_5_honesty():
    now = datetime.now(timezone.utc)
    draft_req = SimpleNamespace(submitted_at=None, status="draft", acknowledged_at=None)
    v0 = evaluate_verification(draft_req, [])
    assert v0.verification_level == 0

    sub_req = SimpleNamespace(submitted_at=now, status="submitted", acknowledged_at=None)
    v1 = evaluate_verification(sub_req, [])
    assert v1.verification_level == 1

    ack_resp = SimpleNamespace(
        response_type="acknowledgement",
        response_date=now,
        scope_claimed=None,
        data_categories_addressed=[],
        exceptions_mentioned=[],
        retention_reasons=None,
    )
    v2 = evaluate_verification(sub_req, [ack_resp])
    assert v2.verification_level == 2

    rej_resp = SimpleNamespace(
        response_type="rejected",
        response_date=now,
        scope_claimed=None,
        data_categories_addressed=[],
        exceptions_mentioned=["legal hold"],
        retention_reasons="Statutory tax records",
    )
    v2_rej = evaluate_verification(sub_req, [rej_resp])
    assert v2_rej.verification_level == 2
    assert "rejection" in v2_rej.status_message.lower()

    del_resp = SimpleNamespace(
        response_type="deleted_claimed",
        response_date=now,
        scope_claimed="Marketing database",
        data_categories_addressed=["cookies"],
        exceptions_mentioned=["backup overwrite 30d"],
        retention_reasons="Backup cycle",
    )
    v3 = evaluate_verification(sub_req, [del_resp])
    assert v3.verification_level == 3
    assert v3.status_message == UNVERIFIED_ORG_REPORTED_MESSAGE
    assert v3.independent_verification_available is False

    v4 = evaluate_verification(sub_req, [del_resp], evidence_count=2, additional_evidence_reviewed=True)
    assert v4.verification_level == 4
    assert v4.independent_verification_available is False

    v5 = evaluate_verification(
        sub_req,
        [del_resp],
        evidence_count=2,
        additional_evidence_reviewed=True,
        independent_verification_available=True,
        independent_verification_note="Signed external audit log verified",
    )
    assert v5.verification_level == 5
    assert v5.independent_verification_available is True


def test_mock_official_api_submission_adapter():
    now = datetime.now(timezone.utc)
    org = SimpleNamespace(
        supported_api_type="mock_test",
        supported_api_endpoint="https://mock-dsar.local.test/requests",
    )
    unapproved = SimpleNamespace(
        id=uuid.uuid4(),
        reference_code="PTR-2026-001",
        idempotency_key="idem-1",
        request_type="data_deletion",
        jurisdiction="IN",
        generated_content="Please delete",
        data_categories=["cookies"],
        purpose="Test",
        guardian_assisted=False,
        user_approved_at=None,
    )
    res_unapproved = submit_via_official_api(
        unapproved, org, subject="Test", contact_email=None, account_identifier=None
    )
    assert res_unapproved["ok"] is False
    assert res_unapproved["error"] == "approval_required"

    approved = SimpleNamespace(**{**unapproved.__dict__, "user_approved_at": now})

    def _ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(201, json={"ticket_id": "MOCK-DSAR-42"})

    res_ok = submit_via_official_api(
        approved,
        org,
        subject="Test",
        contact_email="user@example.com",
        account_identifier="acct-1",
        mock_transport=httpx.MockTransport(_ok_handler),
    )
    assert res_ok["ok"] is True
    assert res_ok["is_test_mock"] is True
    assert res_ok["organisation_reference_number"] == "MOCK-DSAR-42"

    def _fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    res_fail = submit_via_official_api(
        approved,
        org,
        subject="Test",
        contact_email=None,
        account_identifier=None,
        mock_transport=httpx.MockTransport(_fail_handler),
    )
    assert res_fail["ok"] is False
    assert res_fail["error"] == "http_503"
