# Phase 7 API Documentation

All endpoints require `Authorization: Bearer <access_token>` and enforce strict `user_id` isolation.

## Overview & Profile
- `GET /api/privacy-rights/overview` — Real DB KPIs (organisations, drafted, submitted, awaiting, org-reported deletions, Level 5 verified, rejected/expired).
- `GET /api/privacy-profile` — User jurisdiction, reminder interval, vault retention, guardian mode, available jurisdictions.
- `PATCH /api/privacy-profile` — Update preferences (encrypts email & guardian name with AES-256-GCM).

## Organisations & Recipients
- `GET /api/organisations` — List curated + user-registered organisations (`?search=`, `?ownership_status=`, `?only_observed=`).
- `GET /api/organisations/{id}` — Full investigation (domains, 6 evidence categories, cookie metadata summary, previous requests).
- `POST /api/organisations` — Manually register an organisation (private to creating user).
- `PATCH /api/organisations/{id}` — Update user-registered org (or admin).
- `POST /api/organisations/{id}/evidence` — Attach categorised evidence entry.
- `POST /api/domains/{domain_id}/organisation-override` — User-scoped manual domain-to-organisation correction.
- `GET /api/recipients` — Third-Party Recipient Registry with 3-tier classification.
- `GET /api/recipients/{id}/investigation` — Single relationship observation dossier.

## Consent Management
- `GET /api/consents` — List consent records (`?status=`, `?organisation_id=`).
- `POST /api/consents` — Record consent status.
- `PATCH /api/consents/{id}` — Update consent entry.
- `POST /api/consents/{id}/withdraw` — Requires `{"confirmed_by_user": true}`; always returns `automatic_deletion_performed: false`.

## Privacy Requests, Responses & Verification
- `GET /api/privacy-requests/templates` — Preview editable jurisdiction-aware template.
- `GET /api/privacy-requests` — List requests (`?status=`, `?request_type=`, `?organisation_id=`).
- `POST /api/privacy-requests` — Create draft (Level 0).
- `GET /api/privacy-requests/{id}` — Full details, timeline events, responses, evidence, verifications, follow-ups.
- `PATCH /api/privacy-requests/{id}` — Edit draft/status (cannot jump to `submitted` without `/approve`).
- `POST /api/privacy-requests/{id}/approve` — Explicit approval gate (+ guardian confirmation if applicable).
- `POST /api/privacy-requests/{id}/submit` — Method A (`official_api`) or Method B (`recorded_manual`). Blocks duplicate submissions with HTTP `409`.
- `POST /api/privacy-requests/{id}/events` — Append manual timeline event.
- `GET /api/privacy-requests/{id}/responses` & `POST /api/privacy-requests/{id}/responses` — Record response and auto-recompute verification level.
- `GET /api/privacy-requests/{id}/verification` & `POST /api/privacy-requests/{id}/verification` — View or re-evaluate Levels 0–5.
- `POST /api/privacy-requests/{id}/followup-draft` — Generate editable follow-up message & `mailto:` link.

## Encrypted Evidence Vault
- `POST /api/privacy-requests/{id}/evidence` — Multipart upload (extension/MIME/size validated, text auto-redacted, SHA-256 hashed, AES-256-GCM encrypted).
- `GET /api/privacy-requests/{id}/evidence` — List evidence metadata for a request.
- `GET /api/evidence-vault` — List all vault items owned by the user.
- `GET /api/evidence-vault/{evidence_id}/download` — Authenticated decrypt & download (`X-Content-Type-Options: nosniff`).
- `DELETE /api/evidence-vault/{evidence_id}` — Permanently delete encrypted blob from PostgreSQL.

## Follow-ups
- `GET /api/follow-ups` — List reminders with `is_overdue` flag.
- `POST /api/follow-ups` — Create reminder with optional verified legal deadline source.
- `PATCH /api/follow-ups/{id}` — Update status (`completed`, `dismissed`, etc.), due date, or notes.
