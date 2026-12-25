# Phase 7 Architecture — Privacy Rights & Data Removal Centre

## Objective
PRIVACYTRACE Phase 7 extends the existing Chrome MV3 extension + FastAPI + PostgreSQL + Redis + React platform with an **evidence-based Privacy Rights & Data Removal Centre**. It reuses Phases 1–5.1 tables (`recipient_organisations`, `domains`, `website_recipient_relationships`, `consent_records`, `privacy_requests`, `audit_logs`) without duplicating entities or breaking existing routes.

## Component Flow
```text
Chrome MV3 Extension -> FastAPI /api/v1/ingestion -> PostgreSQL (domains, relationships, cookies)
                                                          |
React Dashboard (/privacy-rights/*) <---> FastAPI /api/* (Phase 7 Routers)
   |                                           |-- Organisations & Recipient Registry
   |                                           |-- Consent Management & Withdrawal
   |                                           |-- Jurisdiction Templates (India DPDP initial)
   |                                           |-- Approval-Gated Submission (Method A API / Method B Portal)
   |                                           |-- Organisation Response Recorder
   |                                           |-- Deletion Verification Engine (Levels 0-5)
   |                                           |-- AES-256-GCM Encrypted Evidence Vault (BYTEA)
   |                                           +-- Follow-Up Reminder Manager
```

## Key Design Guarantees
- **Honest Verification:** Never marks data "Deleted" when a user clicks a button or opens an external portal.
- **User Approval Gate:** Requests cannot be submitted before explicit `/approve` (and guardian confirmation when `guardian_assisted=true`).
- **Duplicate Prevention:** `submitted_at` guard + `idempotency_key` return HTTP `409 Conflict` on repeat submissions.
- **Strict User Isolation:** Every personal record, evidence file, consent record, override, and manual organisation is scoped by `user_id`.
- **Zero Fake Contacts:** Official URLs are enriched only from publicly documented policies; privacy emails are never invented.
