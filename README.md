# PRIVACYTRACE

**Intelligent Personal Data Tracking & Privacy Protection Platform**

> `DETECT → IDENTIFY → ANALYSE → ALERT → INVESTIGATE → TAKE ACTION → MONITOR`

PRIVACYTRACE is a production-oriented personal digital privacy monitoring and remediation platform built with a Chrome Manifest V3 extension, FastAPI backend, PostgreSQL database, Redis + Celery background pipeline, Scikit-learn anomaly detection, and a React + TypeScript dashboard.

## Core Engineering Standards
- Real browser telemetry only — **no fake data, simulated detections, or hardcoded alerts**.
- Strict evidence taxonomy (`unverified`, `tracking_detected`, `data_storage_confirmed`, `potential_pii_transmission`, `confirmed_pii_transmission`, `unauthorised_disclosure`).
- Privacy-minimized ingestion — no passwords, payment details, form contents, private messages, or raw cookie values.
- Explicit user approval gate before sending any DSAR, deletion request, or privacy complaint.

## Project Structure

```text
PrivacyTrace/
├── backend/          # FastAPI REST API, WebSockets, SQLAlchemy, Alembic, Celery workers
├── extension/        # Chrome Extension (Manifest V3, TypeScript)
├── frontend/         # React + TypeScript + Tailwind CSS + Recharts dashboard
├── ml/               # Scikit-learn anomaly detection, datasets, evaluation & models
├── database/init/    # PostgreSQL initialization scripts (extensions)
├── infrastructure/   # Nginx reverse proxy & Docker assets
├── docs/             # Architecture, ER design, Windows 11 setup guide
└── scripts/          # Verification & utility scripts
```

## Documentation
- [System Architecture](docs/architecture.md)
- [Database Design & ER Diagram](docs/database_design.md)
- [Windows 11 Development Setup](docs/development_setup.md)

## Quick Start (Phase 1 Infrastructure)
```powershell
Copy-Item .env.example .env
# Edit .env with strong secrets
docker compose up -d postgres redis
./scripts/verify_phase1.ps1
```
