# Database Schema — Phase 7 Migration (`0004_privacy_rights_engine`)

## Reused & Extended Existing Tables
- **`recipient_organisations`**: Added `legal_entity_name`, `legal_entity_verified`, `official_website_url`, `privacy_policy_source`, `privacy_request_url`, `privacy_contact_email`, `dpo_contact_info`, `consent_management_url`, `supported_api_type`, `supported_api_endpoint`, `is_user_registered`, `created_by_user_id` (FK `users.id`), `updated_at`; extended `ck_recipient_org_ownership_status` with `'manual'`.
- **`consent_records`**: Added `organisation_id` (FK), `source`, `is_optional`, `consented_at`, `withdrawn_at`, `expires_at`; made `domain_id` nullable; updated `ck_consent_status` to `'granted','denied','withdrawn','unknown','expired','requires_verification'`.
- **`privacy_requests`**: Added `reference_code` (unique), `organisation_id` (FK), `official_target_url`, `jurisdiction`, `purpose`, `data_categories` (JSONB), `contact_email_encrypted`, `account_identifier_encrypted`, `submission_method`, `organisation_reference_number`, `acknowledged_at`, `completed_at`, `last_update_summary`, `evidence_redaction_applied`, `idempotency_key`, `guardian_assisted`, `is_test_mock`; expanded request type & 12-status check constraints (retaining legacy Phase 1 statuses for compatibility).

## New Tables
1. **`user_privacy_profiles`** — Per-user jurisdiction, reminder interval, vault retention days, encrypted reply email, minor/guardian mode.
2. **`organisation_evidence`** — Six evidence categories (`browser_metadata`, `cookie_metadata`, `storage_metadata`, `user_provided`, `org_confirmed`, `unverified`).
3. **`user_domain_org_overrides`** — Per-user manual domain-to-organisation corrections (`UNIQUE(user_id, domain_id)`).
4. **`privacy_request_events`** — Immutable lifecycle timeline log.
5. **`privacy_request_evidence`** — Encrypted Evidence Vault storing AES-256-GCM ciphertext in PostgreSQL `BYTEA` with SHA-256 integrity hash.
6. **`organisation_responses`** — Recorded manual or API responses with scope, exceptions, retention reasons, and `is_test_mock` flag.
7. **`deletion_verifications`** — Level 0–5 verification snapshots with explicit limitations.
8. **`follow_up_reminders`** — Configurable reminders with optional authoritative legal deadline source & verification timestamp.

## Rollback
Migration `0004_privacy_rights_engine` implements a complete `downgrade()` back to `0003_recipient_intelligence`.
