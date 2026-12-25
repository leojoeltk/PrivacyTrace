# PRIVACYTRACE — Normalized PostgreSQL Database Design

> **Engine:** PostgreSQL (16+ recommended in Docker; compatible with local PostgreSQL 19 on Windows 11)
> **Extensions:** `pgcrypto` (UUID generation if needed), `citext` (case-insensitive emails & domains)

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ browser_devices : registers
    users ||--o{ website_visits : owns
    users ||--o{ alerts : receives
    users ||--o{ privacy_requests : submits
    users ||--o{ consent_records : manages
    users ||--o{ audit_logs : generates

    browser_devices ||--o{ website_visits : captures

    domains ||--o{ website_visits : "first-party host"
    domains ||--o{ third_party_requests : "destination"
    domains ||--o{ tracker_intelligence : "classified as"
    domains ||--o{ cookies_metadata : "scoped to"
    domains ||--o{ consent_records : "applies to"
    domains ||--o{ privacy_requests : "target org"

    website_visits ||--o{ third_party_requests : contains
    website_visits ||--o{ cookies_metadata : observes
    website_visits ||--o{ detection_events : produces
    website_visits ||--o{ privacy_risk_assessments : evaluated_by

    third_party_requests ||--o{ detection_events : triggers
    tracker_intelligence ||--o{ detection_events : matches

    detection_events ||--o{ alerts : raises
    detection_events ||--o{ privacy_requests : referenced_by
    privacy_risk_assessments ||--o{ alerts : scores
```

---

## 2. Core Tables & Constraints (All 13 Required Entities)

### 2.1 `users`
Stores authenticated platform accounts and user-level privacy/alert preferences.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Generated via `gen_random_uuid()` |
| `email` | `CITEXT` | NOT NULL, UNIQUE | Case-insensitive login email |
| `password_hash` | `TEXT` | NOT NULL | Argon2id hash |
| `full_name` | `VARCHAR(120)` | NULL | Optional display name |
| `role` | `VARCHAR(20)` | NOT NULL, DEFAULT `'user'`, CHECK (`'user'`,`'admin'`) | RBAC |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Account status |
| `identifier_salt` | `VARCHAR(64)` | NOT NULL | Per-user HMAC salt for privacy-preserving digests |
| `alert_preferences` | `JSONB` | NOT NULL, DEFAULT `{}` | Risk threshold, muted categories, notification toggles |
| `retention_days` | `INTEGER` | NOT NULL, DEFAULT `90`, CHECK (`7..730`) | User-configured raw event retention |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

### 2.2 `browser_devices`
Tracks each paired Chrome extension installation so tokens can be independently revoked.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `device_name` | `VARCHAR(120)` | NOT NULL | e.g., "Work Chrome - Windows 11" |
| `browser_family` | `VARCHAR(40)` | NOT NULL, DEFAULT `'chrome'` | |
| `extension_version` | `VARCHAR(30)` | NOT NULL | |
| `token_hash` | `VARCHAR(128)` | NOT NULL, UNIQUE | SHA-256 of device API token |
| `is_revoked` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `last_seen_at` | `TIMESTAMPTZ` | NULL | Heartbeat / last batch ingestion |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_browser_devices_user_id (user_id)`

### 2.3 `domains`
Canonical registry of every first-party and third-party domain observed across the platform.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `fqdn` | `CITEXT` | NOT NULL, UNIQUE | Lowercase hostname (`analytics.example.com`) |
| `etld_plus_one` | `CITEXT` | NOT NULL | Registrable domain (`example.com`) for 1P/3P checks |
| `category` | `VARCHAR(50)` | NOT NULL, DEFAULT `'unknown'` | e.g., `advertising`, `analytics`, `cdn`, `social`, `unknown` |
| `organization` | `VARCHAR(150)` | NULL | Known parent org if available |
| `first_seen_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |
| `last_seen_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_domains_etld1 (etld_plus_one)`, `idx_domains_category (category)`

### 2.4 `tracker_intelligence`
Versioned threat/tracker intelligence entries imported from real open lists (e.g., Disconnect Services, EasyPrivacy).
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `domain_id` | `UUID` | FK → `domains.id` ON DELETE CASCADE, NOT NULL | |
| `source_list` | `VARCHAR(80)` | NOT NULL | e.g., `disconnect_services`, `easyprivacy` |
| `list_version` | `VARCHAR(60)` | NOT NULL | Upstream commit/date tag |
| `tracker_category` | `VARCHAR(60)` | NOT NULL | `advertising`, `analytics`, `fingerprinting`, `social`, `cryptomining`, etc. |
| `severity_weight` | `SMALLINT` | NOT NULL, CHECK (`1..10`) | Input weight for rule risk scoring |
| `owner_company` | `VARCHAR(150)` | NULL | Vendor / parent entity |
| `privacy_policy_url` | `TEXT` | NULL | Used in Privacy Action Centre |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Constraints:** `UNIQUE (domain_id, source_list)`
- **Indexes:** `idx_tracker_intel_active_cat (is_active, tracker_category)`

### 2.5 `website_visits`
Represents a user's visit session on a first-party website tab.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `device_id` | `UUID` | FK → `browser_devices.id` ON DELETE SET NULL, NULL | |
| `domain_id` | `UUID` | FK → `domains.id` ON DELETE RESTRICT, NOT NULL | First-party domain |
| `page_url_sanitized` | `TEXT` | NOT NULL | Origin + path only (sensitive query params stripped) |
| `page_title_truncated` | `VARCHAR(200)` | NULL | Optional, truncated |
| `started_at` | `TIMESTAMPTZ` | NOT NULL | Client event timestamp |
| `ended_at` | `TIMESTAMPTZ` | NULL | |
| `third_party_count` | `INTEGER` | NOT NULL, DEFAULT `0` | Denormalized summary |
| `known_tracker_count` | `INTEGER` | NOT NULL, DEFAULT `0` | Denormalized summary |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | Server ingestion timestamp |

- **Indexes:** `idx_visits_user_started (user_id, started_at DESC)`, `idx_visits_domain_started (domain_id, started_at DESC)`

### 2.6 `third_party_requests`
Stores privacy-minimized metadata of outbound browser requests initiated during a visit.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `visit_id` | `UUID` | FK → `website_visits.id` ON DELETE CASCADE, NOT NULL | |
| `destination_domain_id` | `UUID` | FK → `domains.id` ON DELETE RESTRICT, NOT NULL | |
| `is_third_party` | `BOOLEAN` | NOT NULL | Computed via eTLD+1 comparison |
| `http_method` | `VARCHAR(12)` | NOT NULL | `GET`, `POST`, etc. |
| `resource_type` | `VARCHAR(30)` | NOT NULL | `script`, `xmlhttprequest`, `image`, `beacon`, etc. |
| `sanitized_path` | `TEXT` | NOT NULL | Path without raw identifiers |
| `query_param_names` | `TEXT[]` | NOT NULL, DEFAULT `{}` | Names only (values redacted/hashed) |
| `identifier_indicators` | `JSONB` | NOT NULL, DEFAULT `[]` | Redacted tags + salted HMAC hashes |
| `referer_sent` | `BOOLEAN` | NOT NULL, DEFAULT `false` | Whether `Referer` header was present |
| `status_code` | `SMALLINT` | NULL | HTTP response status if observed |
| `request_size_bytes` | `INTEGER` | NULL | Metadata estimate |
| `observed_at` | `TIMESTAMPTZ` | NOT NULL | |

- **Indexes:** `idx_tp_req_visit (visit_id)`, `idx_tp_req_dest_time (destination_domain_id, observed_at DESC)`, `idx_tp_req_is_tp (visit_id, is_third_party)`

### 2.7 `cookies_metadata`
Stores browser cookie and storage **metadata only** (never cookie/storage values).
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `visit_id` | `UUID` | FK → `website_visits.id` ON DELETE CASCADE, NOT NULL | |
| `domain_id` | `UUID` | FK → `domains.id` ON DELETE RESTRICT, NOT NULL | |
| `storage_type` | `VARCHAR(20)` | NOT NULL, CHECK (`'cookie'`,`'local_storage'`,`'session_storage'`,`'indexed_db'`) | |
| `key_name` | `VARCHAR(255)` | NOT NULL | Cookie or storage key name |
| `is_third_party` | `BOOLEAN` | NOT NULL | Relative to visit first-party domain |
| `is_session` | `BOOLEAN` | NOT NULL, DEFAULT `true` | |
| `is_secure` | `BOOLEAN` | NULL | Cookie flag |
| `is_http_only` | `BOOLEAN` | NULL | Cookie flag |
| `same_site` | `VARCHAR(20)` | NULL | `no_restriction`, `lax`, `strict`, `unspecified` |
| `lifetime_days` | `DOUBLE PRECISION` | NULL | Computed expiry − observed_at |
| `approx_size_bytes` | `INTEGER` | NULL | Size estimate only |
| `observed_at` | `TIMESTAMPTZ` | NOT NULL | |

- **Indexes:** `idx_cookies_visit (visit_id)`, `idx_cookies_domain_tp (domain_id, is_third_party)`

### 2.8 `detection_events`
Output of the rule-based personal data transmission analysis engine with strict evidence labeling.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `visit_id` | `UUID` | FK → `website_visits.id` ON DELETE CASCADE, NOT NULL | |
| `request_id` | `UUID` | FK → `third_party_requests.id` ON DELETE SET NULL, NULL | |
| `tracker_intel_id` | `UUID` | FK → `tracker_intelligence.id` ON DELETE SET NULL, NULL | |
| `rule_code` | `VARCHAR(80)` | NOT NULL | e.g., `KNOWN_TRACKER_AD`, `URL_EMAIL_PATTERN_3P` |
| `evidence_level` | `VARCHAR(40)` | NOT NULL, CHECK (`'unverified'`,`'tracking_detected'`,`'data_storage_confirmed'`,`'potential_pii_transmission'`,`'confirmed_pii_transmission'`,`'unauthorised_disclosure'`) | |
| `summary` | `TEXT` | NOT NULL | Human-readable finding explanation |
| `evidence_payload` | `JSONB` | NOT NULL, DEFAULT `{}` | Redacted proof metadata |
| `detected_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_detection_visit (visit_id)`, `idx_detection_evidence_time (evidence_level, detected_at DESC)`

### 2.9 `privacy_risk_assessments`
Stores explainable combined (rule + ML) risk scores per website visit.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `visit_id` | `UUID` | FK → `website_visits.id` ON DELETE CASCADE, NOT NULL | |
| `rule_score` | `SMALLINT` | NOT NULL, CHECK (`0..70`) | |
| `ml_anomaly_score` | `SMALLINT` | NOT NULL, DEFAULT `0`, CHECK (`0..30`) | |
| `total_score` | `SMALLINT` | NOT NULL, CHECK (`0..100`) | `rule_score + ml_anomaly_score` |
| `risk_category` | `VARCHAR(16)` | NOT NULL, CHECK (`'low'`,`'medium'`,`'high'`) | |
| `ml_status` | `VARCHAR(30)` | NOT NULL | `scored`, `insufficient_baseline`, `disabled` |
| `model_version` | `VARCHAR(50)` | NULL | e.g., `iforest-v1.0.0` |
| `reasons` | `JSONB` | NOT NULL, DEFAULT `[]` | Array of explainability factor objects |
| `assessed_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_risk_visit (visit_id)`, `idx_risk_category_time (risk_category, assessed_at DESC)`

### 2.10 `alerts`
User-facing real-time privacy alerts created when detection/risk thresholds are exceeded.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `detection_event_id` | `UUID` | FK → `detection_events.id` ON DELETE SET NULL, NULL | |
| `risk_assessment_id` | `UUID` | FK → `privacy_risk_assessments.id` ON DELETE SET NULL, NULL | |
| `title` | `VARCHAR(200)` | NOT NULL | |
| `message` | `TEXT` | NOT NULL | |
| `risk_category` | `VARCHAR(16)` | NOT NULL, CHECK (`'low'`,`'medium'`,`'high'`) | |
| `evidence_level` | `VARCHAR(40)` | NOT NULL | |
| `status` | `VARCHAR(24)` | NOT NULL, DEFAULT `'unread'`, CHECK (`'unread'`,`'read'`,`'dismissed'`,`'escalated'`) | |
| `delivered_ws` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `delivered_extension` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |
| `acknowledged_at` | `TIMESTAMPTZ` | NULL | |

- **Indexes:** `idx_alerts_user_status_time (user_id, status, created_at DESC)`

### 2.11 `privacy_requests`
Powers the Privacy Action Centre (DSAR, deletion requests, complaint PDFs, lifecycle tracking).
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `target_domain_id` | `UUID` | FK → `domains.id` ON DELETE SET NULL, NULL | Organization domain |
| `detection_event_id` | `UUID` | FK → `detection_events.id` ON DELETE SET NULL, NULL | Optional linked evidence |
| `request_type` | `VARCHAR(30)` | NOT NULL, CHECK (`'data_access'`,`'data_deletion'`,`'complaint_report'`,`'consent_inquiry'`) | |
| `status` | `VARCHAR(30)` | NOT NULL, DEFAULT `'draft'`, CHECK (`'draft'`,`'approved'`,`'submitted'`,`'responded'`,`'resolved'`,`'closed'`) | Never auto-submitted |
| `organization_name` | `VARCHAR(200)` | NOT NULL | |
| `recipient_contact` | `VARCHAR(255)` | NULL | DPO / privacy email entered or verified by user |
| `generated_content` | `TEXT` | NOT NULL | Formal request body (Markdown/text) |
| `pdf_storage_path` | `TEXT` | NULL | Relative path to generated evidence PDF |
| `user_approved_at` | `TIMESTAMPTZ` | NULL | Explicit approval gate |
| `submitted_at` | `TIMESTAMPTZ` | NULL | |
| `follow_up_due_at` | `TIMESTAMPTZ` | NULL | Default +30 days upon submission |
| `response_notes` | `TEXT` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_privacy_req_user_status (user_id, status, follow_up_due_at)`

### 2.12 `consent_records`
Tracks user consent states and withdrawal links per domain so future detections can be evaluated accurately.
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `domain_id` | `UUID` | FK → `domains.id` ON DELETE CASCADE, NOT NULL | |
| `purpose` | `VARCHAR(60)` | NOT NULL | e.g., `advertising`, `analytics`, `functional` |
| `status` | `VARCHAR(24)` | NOT NULL, CHECK (`'granted'`,`'denied'`,`'withdrawn'`,`'unknown'`) | |
| `settings_url` | `TEXT` | NULL | Link to site's consent management settings |
| `notes` | `TEXT` | NULL | |
| `recorded_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Constraints:** `UNIQUE (user_id, domain_id, purpose)`

### 2.13 `audit_logs`
Append-only security and compliance log (never stores secrets, raw PII, or passwords).
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `BIGSERIAL` | PK | Sequential for ordering |
| `user_id` | `UUID` | FK → `users.id` ON DELETE SET NULL, NULL | |
| `action` | `VARCHAR(100)` | NOT NULL | e.g., `auth.login.failed`, `request.pdf.exported`, `data.deleted` |
| `resource_type` | `VARCHAR(60)` | NULL | |
| `resource_id` | `VARCHAR(80)` | NULL | |
| `ip_hash` | `VARCHAR(64)` | NULL | SHA-256 of client IP |
| `metadata` | `JSONB` | NOT NULL, DEFAULT `{}` | Sanitized context only |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` | |

- **Indexes:** `idx_audit_user_time (user_id, created_at DESC)`, `idx_audit_action_time (action, created_at DESC)`

---

## 3. Data Retention & Privacy Deletion Policy

| Table | Default Retention | Deletion Mechanism |
| :--- | :--- | :--- |
| `third_party_requests`, `cookies_metadata` | Per-user `users.retention_days` (default 90d) | Daily Celery Beat purge task |
| `website_visits`, `detection_events`, `privacy_risk_assessments` | `retention_days` (summary counts retained in aggregated daily views if opted in, else purged) | Daily Celery Beat purge task |
| `alerts` | 180 days after acknowledgment | Daily Celery Beat purge task |
| `audit_logs` | 365 days | Daily Celery Beat purge task |
| `privacy_requests`, `consent_records` | Retained until user deletes them | Explicit user action or account deletion |
| Full User Erasure | Immediate | `DELETE FROM users WHERE id = :uid` cascades all personal records; writes minimal anonymized `data.deleted` audit event |
