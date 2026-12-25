# PRIVACYTRACE — System Architecture

> **Status:** Phase 1 Foundation (Design Locked)
> **Core Workflow:** `DETECT → IDENTIFY → ANALYSE → ALERT → INVESTIGATE → TAKE ACTION → MONITOR`

---

## 1. Product Vision & Engineering Principles

PRIVACYTRACE is a personal digital privacy monitoring, detection, risk assessment, and remediation platform. It operates on **real browser telemetry**, **evidence-backed detection rules**, **honestly evaluated ML models**, and a **normalized PostgreSQL store**.

### Non-Negotiable Principles
1. **No fabricated telemetry or alerts.** Every metric, finding, and alert originates from real browser events persisted in PostgreSQL.
2. **Evidence-based honesty.** A third-party HTTP request alone is *not* proof of personal data exfiltration. Every finding carries an explicit `evidence_level`.
3. **Privacy by minimization.** The extension never captures passwords, payment card inputs, raw form contents, cookies' raw secret values, or private messages. Observable identifiers are hashed (salted SHA-256) or redacted *in the extension before transmission*.
4. **Strict Chrome Manifest V3 compliance.** No attempts to bypass HTTPS, browser sandboxes, or site authentication.
5. **User-in-the-loop remediation.** Legal requests (DSAR / deletion) and complaint PDFs are generated for review and export; they are never dispatched automatically without explicit user approval.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["User Device (Windows 11 / Chrome)"]
        EXT["Chrome Extension (MV3)\nTypeScript + Service Worker\nContent Script + Popup"]
        WEB["React Dashboard\nTypeScript + Tailwind + Recharts"]
    end

    subgraph Edge["Reverse Proxy & TLS"]
        NGX["Nginx\nHTTPS / Rate Limit / Security Headers\nREST + WebSocket Upgrade"]
    end

    subgraph Backend["Application Tier (Python / FastAPI)"]
        API["FastAPI REST API\nPydantic v2 + JWT Auth\nRBAC & Audit Middleware"]
        WS["WebSocket Manager\nReal-Time Alert Push"]
        DET["Detection & Evidence Engine\nDomain Classifiers + Tracker Lists\nRedacted Identifier Matchers"]
        ML["Risk & Anomaly Engine\nScikit-learn IsolationForest / Rules\nExplainable Factor Attribution"]
        ACT["Privacy Action Service\nDSAR / Deletion Templates\nPDF Complaint Generator"]
    end

    subgraph Async["Background Processing"]
        REDIS["Redis 7\nBroker / Cache / Rate Limit\nWS Pub-Sub"]
        CEL["Celery Workers + Beat\nBatch Analysis / Tracker Sync\nRetention Cleanup / ML Scoring"]
    end

    subgraph Data["Persistence Tier"]
        PG["PostgreSQL\nNormalized Relational Schema\nJSONB Evidence Metadata\nIndexes & Audit Logs"]
    end

    EXT -- "HTTPS POST /api/v1/events/batch\n(Device JWT, Minimized Metadata)" --> NGX
    WEB -- "HTTPS REST /api/v1/*" --> NGX
    WEB <-- "WSS /ws/alerts" --> NGX
    EXT <-- "HTTPS Alert Sync / Settings" --> NGX

    NGX --> API
    NGX --> WS

    API --> DET
    API --> ACT
    API --> PG
    API --> REDIS

    REDIS --> CEL
    CEL --> DET
    CEL --> ML
    CEL --> PG
    CEL -- "Publish Alert Event" --> REDIS
    REDIS -- "Subscribe" --> WS
```

---

## 3. Component Communication Flow

```mermaid
sequenceDiagram
    actor User
    participant Browser as Chrome Tab
    participant ExtSW as Extension Service Worker
    participant CS as Content Script
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant Redis as Redis / Celery
    participant WS as WebSocket Hub
    participant UI as React Dashboard

    User->>Browser: Visits https://example.com
    ExtSW->>Browser: Observe chrome.tabs / webRequest (metadata)
    ExtSW->>Browser: Inspect permitted chrome.cookies metadata
    CS->>ExtSW: Report storage key names & third-party DOM hints (no values)
    ExtSW->>ExtSW: Classify 1P vs 3P, match local tracker list, hash/redact identifiers
    ExtSW->>API: POST /api/v1/ingestion/events (batched, HTTPS, Device JWT)
    API->>API: Validate schema, auth, rate limit, payload sanitization
    API->>DB: Persist website_visit, domains, third_party_requests, cookies_metadata
    API->>Redis: Enqueue analyze_visit_task(visit_id)
    API-->>ExtSW: 202 Accepted (batch_id)

    Redis->>Redis: Celery worker runs Detection + ML Risk Engine
    Redis->>DB: Store detection_events & privacy_risk_assessments
    alt Risk threshold exceeded (user prefs)
        Redis->>DB: Create alert record
        Redis->>WS: Publish alert event via Redis Pub/Sub
        WS-->>UI: Push live alert over WSS
        ExtSW->>User: Show chrome.notifications alert (on next poll/push)
    end

    User->>UI: Clicks Alert → Investigate → Generate DSAR / PDF Report
    UI->>API: POST /api/v1/privacy-requests / /reports/pdf
    API->>DB: Record privacy_request & audit_log
    API-->>UI: Downloadable PDF / Tracked Request
```

---

## 4. Browser Extension Architecture & MV3 Feasibility Matrix

Because Chrome Manifest V3 intentionally limits deep inspection for user security and performance, PRIVACYTRACE documents exactly what **is** and **is not** observable without violating browser security:

| Capability | MV3 Status | Implementation Approach |
| :--- | :--- | :--- |
| Active tab URL & navigation timestamps | **Supported** | `chrome.tabs` (`onUpdated`, `onActivated`) with domain extraction |
| Third-party request destination URL, method, initiator, resource type, timestamp | **Supported** | `chrome.webRequest.onBeforeRequest` & `onCompleted` (read-only metadata; no blocking needed for monitoring) |
| Request query parameter names & sanitized pattern flags (e.g., hashed email detection in query string) | **Supported** | Parse URL query keys/values locally in SW; immediately hash/redact matches before storage or transmission |
| POST request body inspection | **Partial / Restricted** | `chrome.webRequest` cannot reliably inspect encrypted bodies across all types and MV3 restricts `webRequestBlocking`; form inputs are explicitly **excluded** to prevent credential/PII capture |
| Response / Request headers (e.g., `Referer`, `Origin`, `Set-Cookie` presence) | **Supported** | `chrome.webRequest.onSendHeaders` / `onHeadersReceived` (metadata only; `Cookie` & `Authorization` values are **stripped** locally) |
| Cookie metadata (name, domain, path, `secure`, `httpOnly`, `sameSite`, expiry, session vs persistent) | **Supported** | `chrome.cookies.getAll` — raw cookie **values are never read or transmitted** |
| LocalStorage / SessionStorage / IndexedDB presence & key names | **Supported (Permitted Sites)** | Content script checks key *names* and byte-size estimates only (values never read) |
| Known tracker identification | **Supported** | Curated open-source lists (e.g., Disconnect Services / EasyPrivacy domain index) bundled + synced via backend |
| HTTPS decrypted payload / OS-level background traffic outside Chrome | **Not Possible / Prohibited** | Explicitly out of scope; documented as platform limitation |

---

## 5. Personal Data Transmission Evidence Taxonomy

Every `detection_events` row **must** declare one of these strict evidence tiers:

| Evidence Level | Definition | Example Observable Evidence |
| :--- | :--- | :--- |
| `unverified` | Insufficient browser-side evidence to establish tracking purpose or data transfer. | Unknown third-party domain with opaque request and no matched tracker or identifier. |
| `tracking_detected` | Communication with a known tracker/analytics/ad domain or persistent third-party tracking cookie metadata observed. | Request to known analytics domain + third-party `SameSite=None` persistent cookie. |
| `data_storage_confirmed` | Observable persistent browser storage or cookie metadata written/present on a domain (name/flags/size/expiry only). | Persistent cookie with 365-day expiry or `localStorage` identifier-like key name confirmed on tab. |
| `potential_pii_transmission` | Heuristic/structural indicator suggests a personal identifier pattern may be present in a URL query parameter, path, or `Referer` header sent to a third party. | Query param `email` / `uid` matching email or UUID regex detected locally (value redacted & hashed before leaving browser). |
| `confirmed_pii_transmission` | Explicitly matched observable personal identifier (e.g., user-opted-in test canary hash or exact unencrypted email/phone pattern in a plain outbound URL parameter) verified deterministically. | Exact RFC-valid email pattern in URL query string to third party (stored only as `[REDACTED_EMAIL]` + HMAC digest + parameter name + rule ID). |
| `unauthorised_disclosure` | Reserved for cases verified against consent state / legal basis (e.g., confirmed transmission occurring *after* user-recorded opt-out/denial). Never assigned automatically from a single network request. | Confirmed tracker/PII event occurring while linked `consent_records` status is `withdrawn` or `denied`. |

---

## 6. Intelligent Risk Engine (Rule-Based + ML)

### Hybrid Scoring Design
- **Explainable Rule Score (0–70 pts):**
  - Known tracker category severity (advertising, fingerprinting, session replay, data broker vs. benign CDN).
  - Cross-site third-party cookie persistence (`SameSite=None; Secure`, lifetime > 30 days).
  - Evidence tier weight (`unverified` → 0, `tracking_detected` → 15, `data_storage_confirmed` → 20, `potential_pii_transmission` → 45, `confirmed_pii_transmission` → 65, `unauthorised_disclosure` → 70).
  - High-risk request indicators (`Referer` leakage, excessive unique third-party fan-out, missing consent record).
- **Scikit-learn Anomaly Score (0–30 pts):**
  - **Model:** `IsolationForest` (unsupervised anomaly detection) trained on **real user-collected domain/visit baseline features** (or explicitly labeled open research benchmark datasets when evaluating baseline pipelines, never invented synthetic accuracy claims).
  - **Features:** third-party domain count, known-tracker ratio, distinct resource types, persistent cookie count, query param entropy/count, baseline deviation vs. site's historical 30-day average.
  - **Honest cold-start:** Until a minimum baseline sample count (`N >= 30` visits) is reached, the ML component reports `ml_status: "insufficient_baseline"` and contributes `0` pts, leaving risk scoring purely rule-based and transparent.
- **Risk Categories:**
  - `low`: `0 – 34`
  - `medium`: `35 – 69`
  - `high`: `70 – 100`
- **Explainability:** Every assessment stores a structured `reasons` JSON array (`[{code, description, points, evidence_ref}]`) plus `model_version`.

---

## 7. Security & Privacy Architecture

- **Authentication:** Short-lived JWT Access Tokens (`15 min`) + Rotating Refresh Tokens (`7 days`, stored hashed in DB/HttpOnly cookie for web dashboard). Browser extensions register as separate `browser_devices` with revocable scoped device tokens.
- **Password Hashing:** `argon2-cffi` (Argon2id) or `bcrypt` with strong work factor.
- **Transport Security:** TLS 1.2/1.3 via Nginx in deployment; strict CORS allowlist (exact dashboard origin + extension ID).
- **Input Validation & Safety:** Pydantic v2 strict schemas (`extra="forbid"`), parameterized SQLAlchemy 2.0 ORM queries (SQLi-safe), CSP headers, rate limiting via Redis (`slowapi` / custom middleware).
- **Secrets Management:** All keys loaded via environment variables (`pydantic-settings`). `.env` is gitignored; `.env.example` contains placeholders only.
- **Data Minimization:**
  - No raw passwords, payment data, message contents, auth headers, or cookie values leave the browser.
  - Observable identifier matches are converted locally to HMAC-SHA256 digests (using per-user salt) + type tags (`email_pattern`, `phone_pattern`, `uuid_token`).
- **User Control & Retention:**
  - Configurable retention windows (e.g., raw request metadata 90 days, aggregated metrics 365 days, audit logs 365 days) enforced by Celery Beat cleanup tasks.
  - One-click **Delete My Data** endpoint performs cascading user-scoped deletion with audit entry.

---

## 8. Technology Selection Rationale

| Layer | Technology | Why It Is Required |
| :--- | :--- | :--- |
| Extension | TypeScript + Chrome MV3 | Type-safe event schemas and compliance with Chrome's mandatory modern extension architecture (service worker lifecycle). |
| Backend API | Python + FastAPI + Pydantic v2 | High-throughput async ingestion, automatic OpenAPI docs, native WebSockets, strict request validation, seamless integration with Python ML stack. |
| ORM & Migrations | SQLAlchemy 2.0 + Alembic | Explicit relational modeling, safe parameterized queries, versioned reversible PostgreSQL migrations. |
| Database | PostgreSQL | ACID compliance, strong FK/constraint integrity, `JSONB` for explainable evidence arrays, composite indexing for time-series analytics. |
| Async Queue | Redis + Celery | Offloads detection, ML scoring, PDF generation, tracker list refreshes, and retention cleanup from HTTP ingestion path; Redis Pub/Sub powers live WebSocket alerts. |
| ML Stack | Scikit-learn + Pandas + NumPy | Standard, auditable, explainable statistical/anomaly detection pipelines without black-box opacity. |
| Frontend | React + TypeScript + Tailwind + Recharts | Responsive SaaS-grade privacy dashboard with typed API clients and interactive risk/timeline charts. |
| Deployment | Docker + Compose + Nginx | Reproducible multi-service deployment with TLS termination, WebSocket upgrade support, and security headers. |

---

## 9. Planned Phase Roadmap

1. **Phase 1 — Architecture & Project Foundation** *(current)*: Monorepo structure, architecture & DB ER design, Windows 11 dev setup, Docker infra config, Git initialization.
2. **Phase 2 — Database & Backend Core**: PostgreSQL schema, SQLAlchemy 2.0 models, Alembic migrations, FastAPI app factory, config, security utilities, Argon2id auth + JWT + device registration, health checks, unit/integration tests.
3. **Phase 3 — Browser Extension (MV3)**: TypeScript extension scaffold, tracker intelligence matcher, `chrome.tabs` / `webRequest` / `cookies` / content-script metadata collectors, local redaction/hashing, secure batch uploader, popup UI, unit tests.
4. **Phase 4 — Detection & Personal Data Analysis Engine**: Backend ingestion pipeline, 1P/3P classifier, tracker intelligence sync, cookie/storage analyzers, strict evidence-tier assignment, positive/negative test suite.
5. **Phase 5 — Intelligent Risk Engine (ML + Rules)**: Hybrid scoring engine, explainability payloads, real-data `IsolationForest` training/evaluation pipeline in `ml/`, cold-start handling, model documentation & tests.
6. **Phase 6 — Real-Time Alert System**: Configurable alert thresholds, Celery worker + Beat, Redis Pub/Sub → WebSocket delivery, Chrome notification sync, delivery tests.
7. **Phase 7 — React Privacy Dashboard & Privacy Action Centre**: Responsive dashboard, live charts, website investigation view, DSAR/deletion generators, consent tracker, PDF complaint generator (ReportLab/WeasyPrint), request tracking workflow.
8. **Phase 8 — Security Hardening, E2E Testing & Production Deployment**: Full Docker Compose stack, Nginx HTTPS config, rate limiting, retention jobs, Playwright E2E tests, final user & deployment documentation.
