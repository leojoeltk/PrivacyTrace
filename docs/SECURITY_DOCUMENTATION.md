# Security & Privacy Documentation — Phase 7

## Encryption at Rest
- **Algorithm:** AES-256-GCM (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`) with random 96-bit nonce per record and version prefix `PTV1`.
- **Key Management:** Uses `VAULT_ENCRYPTION_KEY` from environment variables (preferred), falling back to a domain-separated HMAC-SHA256 derivation from `SECRET_KEY` so vault ciphertexts cannot be swapped with JWT or device token material.
- **Additional Authenticated Data (AAD):** Every encrypted blob and text field binds the owning `user_id` as AAD, preventing cross-user ciphertext transplantation even at the DB layer.
- **Encrypted Fields:** Evidence Vault file blobs, `privacy_requests.contact_email_encrypted`, `privacy_requests.account_identifier_encrypted`, `user_privacy_profiles.contact_email_encrypted`, and `user_privacy_profiles.guardian_name_encrypted`.

## Sensitive Data Redaction
Before persisting request text, responses, notes, or text-based evidence uploads (`text/*`, `application/json`, `message/rfc822`), `redact_sensitive_text()` strips passwords, bearer/API tokens, `Cookie`/`Set-Cookie` headers, JWTs, `ptd_` device tokens, and card-like digit sequences.

## Upload & URL Safety
- Allowlisted extensions (`.pdf`, `.txt`, `.json`, `.eml`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.csv`, `.html`) and MIME types.
- Filename directory traversal stripping via `PurePath(name).name` + regex sanitization.
- Max file size limit enforced (`MAX_EVIDENCE_FILE_BYTES`, default 5 MB).
- Downloads served with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.
- External portal/policy/API URLs validated to allow only `http://` or `https://` (blocks `javascript:` / `data:`).

## Access Control, Minor Protection & Auditability
- Strict `user_id` scoping on all reads, downloads, mutations, and deletions.
- Manual organisation entries created by a user are invisible to other users.
- Guardian-assisted mode prevents automated identity verification and mandates explicit `guardian_confirmed: true` before approval.
- Append-only `audit_logs` records organisation edits, consent withdrawals, approvals, submissions, vault uploads/downloads/deletions, and profile changes without logging raw secrets or PII.
