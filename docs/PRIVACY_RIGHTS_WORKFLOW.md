# Privacy Rights Workflow (End-to-End)

1. **Detect & Record:** User visits a website monitored by the Chrome MV3 extension. Observed third-party domains and cookie metadata (values never read) sync to PostgreSQL.
2. **Investigate:** User opens **Privacy Rights Centre → Recipient Registry** or **Organisations → Investigate** to review the 3-tier classification:
   - **A. Tracking Observed**
   - **B. Potential PII Transmission**
   - **C. Direct Evidence (Metadata)**
3. **Correct Mapping (Optional):** If domain attribution is wrong or missing, user applies a user-scoped manual override or registers the organisation privately.
4. **Consent Withdrawal (Optional):** Record consent status (`unknown`, `granted`, `denied`, `withdrawn`, `expired`, `requires_verification`) and withdraw optional consent. **Note:** Withdrawing consent does *not* automatically delete previously collected records.
5. **Draft Request:** Choose one of 7 editable jurisdiction-aware templates (India DPDP Act, 2023 configured initially; EU/EEA, US General, Global extensible). Optional email and account ID are encrypted at rest with AES-256-GCM.
6. **Review & Approve:** Explicit confirmation via `POST /api/privacy-requests/{id}/approve`. Guardian-assisted mode requires explicit parent/guardian confirmation.
7. **Submit via Official Channel:**
   - **Method A (`official_api`):** Documented official API integration only (or clearly flagged `mock_test` adapter in tests).
   - **Method B (`manual_portal` / `email_draft` / `recorded_manual`):** Copy text, open verified portal or mailto draft, and manually record submission once actually sent.
8. **Upload Evidence:** Attach confirmations, receipts, or responses to the AES-256-GCM encrypted Evidence Vault.
9. **Record Organisation Response:** Log acknowledgement, identity verification request, partial deletion, rejection, legal exception, or org-reported deletion.
10. **Verify Outcome (Levels 0–5):**
    - Level 0: Not Submitted
    - Level 1: Request Submitted
    - Level 2: Organisation Acknowledged (incl. rejection/partial)
    - Level 3: Organisation Confirmed Deletion (*"Organisation reported deletion. Independent verification is unavailable."*)
    - Level 4: Additional Evidence Reviewed
    - Level 5: Independently Verified (only with genuine documented external verification)
11. **Follow Up:** Track configurable reminders without invented statutory deadlines.
