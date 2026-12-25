"""Official request submission adapters & safe approval-gated workflow helpers.

Two submission methods:
- METHOD A (`official_api`): Only sends to documented, explicitly supported official API
  endpoints (or an explicitly flagged mock test endpoint when ENABLE_MOCK_DSAR_API=true).
  Requires explicit user approval AND an idempotency key to prevent duplicate submissions.
- METHOD B (`manual_portal` / `email_draft` / `recorded_manual`): Prepares safe official
  portal URL / mailto draft links for user submission. NEVER claims opening a link means
  the request was submitted!
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.vault_crypto import validate_safe_url
from app.models.governance import PrivacyRequest
from app.models.recipients import RecipientOrganisation


def build_mailto_draft(
    recipient_email: str | None,
    subject: str,
    body: str,
) -> str | None:
    """Build a safe mailto: URI for the user's own email app without auto-sending."""
    if not recipient_email or "@" not in recipient_email:
        return None
    # Limit body length to prevent OS mailto truncation errors
    safe_body = body[:1800]
    return f"mailto:{quote(recipient_email.strip())}?subject={quote(subject[:180])}&body={quote(safe_body)}"


def submit_via_official_api(
    req: PrivacyRequest,
    org: RecipientOrganisation | None,
    *,
    subject: str,
    contact_email: str | None,
    account_identifier: str | None,
    mock_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Send an approved privacy request to a supported official API endpoint.

    Returns a structured dict with:
      ok, is_test_mock, status_code, organisation_reference_number, message, error
    Never swallows failures or fabricates acknowledgements.
    """
    settings = get_settings()
    if not req.user_approved_at:
        return {
            "ok": False,
            "is_test_mock": False,
            "status_code": None,
            "organisation_reference_number": None,
            "message": "Explicit user approval is required before sending any request.",
            "error": "approval_required",
        }

    if not org or not org.supported_api_type or not org.supported_api_endpoint:
        return {
            "ok": False,
            "is_test_mock": False,
            "status_code": None,
            "organisation_reference_number": None,
            "message": (
                "No documented official API integration is configured for this organisation. "
                "Use Method B (official privacy request portal or email draft)."
            ),
            "error": "no_official_api",
        }

    is_mock = org.supported_api_type == "mock_test"
    if is_mock and not settings.enable_mock_dsar_api and mock_transport is None:
        return {
            "ok": False,
            "is_test_mock": True,
            "status_code": None,
            "organisation_reference_number": None,
            "message": "Mock DSAR test integration is disabled outside test environments.",
            "error": "mock_disabled",
        }

    try:
        endpoint = validate_safe_url(org.supported_api_endpoint)
    except ValueError as exc:
        return {
            "ok": False,
            "is_test_mock": is_mock,
            "status_code": None,
            "organisation_reference_number": None,
            "message": str(exc),
            "error": "invalid_endpoint",
        }
    if not endpoint:
        return {
            "ok": False,
            "is_test_mock": is_mock,
            "status_code": None,
            "organisation_reference_number": None,
            "message": "Official API endpoint URL is empty.",
            "error": "invalid_endpoint",
        }

    payload = {
        "privacytrace_reference": req.reference_code,
        "idempotency_key": req.idempotency_key,
        "request_type": req.request_type,
        "jurisdiction": req.jurisdiction,
        "subject": subject,
        "body": req.generated_content,
        "data_categories": req.data_categories or [],
        "purpose": req.purpose,
        "contact_email": contact_email,
        "account_identifier": account_identifier,
        "guardian_assisted": req.guardian_assisted,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": req.idempotency_key or str(req.id),
        "User-Agent": "PRIVACYTRACE-Rights-Client/0.7",
    }

    try:
        with httpx.Client(timeout=10.0, transport=mock_transport, follow_redirects=False) as client:
            resp = client.post(endpoint, json=payload, headers=headers)
        if 200 <= resp.status_code < 300:
            org_ref = None
            try:
                data = resp.json()
                raw_ref = data.get("reference_number") or data.get("ticket_id") or data.get("id")
                if raw_ref:
                    org_ref = str(raw_ref)[:120]
            except Exception:
                org_ref = None
            return {
                "ok": True,
                "is_test_mock": is_mock,
                "status_code": resp.status_code,
                "organisation_reference_number": org_ref,
                "message": (
                    "[TEST MOCK] Mock endpoint accepted request (not a real organisation)."
                    if is_mock
                    else f"Official API accepted the request (HTTP {resp.status_code})."
                ),
                "error": None,
            }
        return {
            "ok": False,
            "is_test_mock": is_mock,
            "status_code": resp.status_code,
            "organisation_reference_number": None,
            "message": f"Organisation endpoint returned HTTP {resp.status_code}. Request was NOT marked submitted.",
            "error": f"http_{resp.status_code}",
        }
    except httpx.TimeoutException:
        return {
            "ok": False,
            "is_test_mock": is_mock,
            "status_code": None,
            "organisation_reference_number": None,
            "message": "Official API request timed out. Please retry manually or use Method B.",
            "error": "timeout",
        }
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "is_test_mock": is_mock,
            "status_code": None,
            "organisation_reference_number": None,
            "message": f"Network/transport error calling official API ({type(exc).__name__}).",
            "error": "transport_error",
        }
