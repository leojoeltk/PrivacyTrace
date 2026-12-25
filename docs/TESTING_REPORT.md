# Phase 7 Testing Report

## Test Suites Added
1. **`backend/tests/test_phase7_privacy_rights_unit.py`** (Pure unit tests — no DB required):
   - AES-256-GCM roundtrip, tamper detection, and cross-user AAD isolation
   - Encrypted text helpers & empty-string handling
   - Sensitive data redaction (passwords, tokens, cookies, `ptd_` device tokens, card numbers)
   - Upload validation & filename traversal sanitization
   - URL scheme validation (`javascript:`, `data:` rejected)
   - All 7 jurisdiction-aware templates (India DPDP Act 2023 + EU/EEA + guardian notice + non-legal-advice disclaimer)
   - `mailto:` draft generation
   - Deletion Verification Engine Levels 0–5 (verifying Level 3 emits *"Organisation reported deletion. Independent verification is unavailable."*)
   - Mock official API adapter via `httpx.MockTransport` (`approval_required`, HTTP 201 `is_test_mock=True`, HTTP 503 failure)
2. **`backend/tests/test_phase7_privacy_rights_e2e.py`** (Live PostgreSQL integration test):
   - Manual organisation creation & cross-user isolation
   - Consent recording & withdrawal confirmation gate (`automatic_deletion_performed == False`)
   - Request drafting, approval gate, guardian confirmation gate, duplicate submission `409`
   - Encrypted Evidence Vault upload, auto-redaction, cross-user `404`, authenticated download, permanent deletion
   - Mock-flagged organisation response recording & Level 3 verification evaluation
   - Overview KPI reconciliation against live database records
3. **`frontend/src/test/PrivacyRightsOverview.test.tsx`**:
   - KPI rendering, guardian-assisted warning banner, and honest verification policy notice.

## Note on Mock Integrations
Mock DSAR endpoints (`supported_api_type='mock_test'`) are strictly disabled unless `ENABLE_MOCK_DSAR_API=true` or injected via `httpx.MockTransport` in tests, and always set `is_test_mock=true`.

*Execution results from the current run are recorded in the final completion report.*
