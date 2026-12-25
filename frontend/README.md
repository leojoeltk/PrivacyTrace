# PRIVACYTRACE — React Dashboard (`frontend/`)

Production-quality cybersecurity dashboard built with **React 18, TypeScript, Vite, Tailwind CSS, React Router v6, TanStack Query v5, Axios, Recharts, Lucide React**, and **authenticated WebSocket live alerts**.

## Features & Integrated Modules
- **Authentication:** Login, Register, Protected Routes, in-memory access token + `sessionStorage` refresh rotation, server-side logout revocation.
- **Overview Dashboard:** Real KPIs from `GET /api/v1/summary`, risk distribution chart, highest-risk sites, and recent activity.
- **Website Monitoring:** Search, risk tier filter, sorting, pagination → opens full Investigation Dossier.
- **Investigation Page:** Explainable rule + ML risk breakdown, historical baseline, third-party domains, detections + Evidence Dossier modal (with MV3 visibility limitations), nuanced Cookie Metadata report (zero values), sanitized request timeline.
- **Tracker Intelligence:** Live Disconnect dataset status & refresh button, Domain Lookup, observed tracker table clearly separating **Verified Trackers** vs **Unverified 3P Domains**, and ML Model Registry.
- **Data Flow Visualisation:** Interactive SVG bipartite network graph (click nodes to isolate connections) + evidence table.
- **Risk Analytics:** Recharts time-series trends, website risk scores, detection category distribution, cookie stats, and risk distribution.
- **Alert Centre:** Real-time WebSocket updates (`/ws/alerts`), status/severity filters, mark read / dismiss actions.
- **Settings & Extension Pairing:** Notification threshold, cooldown, retention days, configurable risk scoring weights, Dark/Light theme, one-time Chrome extension device token generator & revocation, and cascading account deletion.

## Windows 11 Setup & Commands

Ensure the backend stack is running first (from project root):
```powershell
docker compose up -d --build
```

Then run the frontend (from `frontend/`):
```powershell
Set-Location c:\Users\Joel\OneDrive\Desktop\PrivacyTrace\frontend
npm install
npm run dev
```
Open **`http://127.0.0.1:5173`** (Vite automatically proxies `/api` and `/ws` to `http://127.0.0.1:8000`).

### Verify Typecheck, Tests & Production Build
```powershell
npm run verify
```

## Environment Configuration
Copy `.env.example` to `.env` only if deploying to a separate backend origin:
- `VITE_API_BASE_URL` — leave empty in dev to use Vite proxy.
- `VITE_WS_BASE_URL` — leave empty in dev to use Vite WS proxy.
*(Never place secrets, database credentials, or tokens in `VITE_*` variables.)*
