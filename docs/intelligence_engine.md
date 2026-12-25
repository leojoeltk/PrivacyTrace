# PRIVACYTRACE — Phase 4 Intelligence & Detection Engine

> **Modules:** `backend/app/intelligence/`
> **Database Migration:** `0002_intelligence_engine`

---

## 1. Architecture Overview

```text
Extension Batch Payload
   └─► Domain Intelligence (`domain_intelligence.py`)
         ├── Tracker DB Match (`tracker_intelligence` table, Disconnect updater w/ SSRF guard)
         ├── Benign Infrastructure Catalog (CDNs, fonts, security utilities)
         └── Unknown Domain (marked `unverified`, never accused by default)
   └─► PII Exposure Analyzer (`pii_analyzer.py`)
         ├── Strips/redacts prohibited secret param names immediately
         ├── Distinguishes tracking vs potential PII vs direct observable evidence
         └── Explicitly reports MV3 visibility limitation
   └─► Data Flow Analyzer (`data_flow_analyzer.py`)
         └── Deduplicated `data_flows` edge per `(visit, destination, resource_type)`
   └─► Cookie Intelligence (`cookie_intelligence.py`)
         └── Nuanced metadata hygiene review (values never accepted or stored)
   └─► Behaviour Analyzer (`behaviour_analyzer.py`)
         └── Compares visit vs real `behaviour_baselines` (gated at >= 3 prior visits)
   └─► ML Engine (`ml_engine.py`, Scikit-learn + Pandas + NumPy)
         ├── `IsolationForest` anomaly scorer (gated at >= 30 real visits)
         └── `RandomForestClassifier` lexical baseline (evaluates ONLY real DB labels)
   └─► Explainable Risk Engine (`risk_engine.py`)
         └── Configurable per-user weights → Low / Medium / High / Critical + factor list
   └─► Evidence Dossier Engine (`evidence_engine.py`)
         └── Full auditable finding explanation with source, confidence & limitations
```

---

## 2. Risk Categories & Scoring Philosophy

| Category | Score Range | Notes |
| :--- | :--- | :--- |
| `low` | `0 – 24` | Normal browsing, benign 3P utilities, or minimal metadata |
| `medium` | `25 – 49` | Verified tracker presence or notable cookie/behavioural signals |
| `high` | `50 – 74` | Multiple high-severity trackers, potential/confirmed PII indicator, or spikes |
| `critical` | `75 – 100` | Combined severe exposure signals (e.g., direct PII indicator + high-severity trackers + anomaly) |

**Anti-inflation guarantees:**
- Duplicate requests never inflate scores (`data_flows` and distinct-domain aggregations).
- Third-party fan-out weight defaults to `0.5` and is capped at 6 points, so benign sites contacting 15 CDNs stay **Low**.
- Rule-based detections and ML anomaly signals are strictly separated in `reasons[].source` (`rule_engine` vs `behaviour_analyzer` vs `ml_engine_prediction`).

---

## 3. Machine Learning Honesty & Limitations

- **Zero invented datasets / zero fake accuracy claims.**
- `score_visit_anomaly` (`IsolationForest`) returns `ml_status: "insufficient_baseline"` and contributes `0` points until `>= 30` real visits exist for the user.
- `train_and_evaluate_domain_classifier` (`RandomForestClassifier`, stratified 70/30 split) trains strictly on real records in PostgreSQL (`domains` + `tracker_intelligence`), logging `precision`, `recall`, `f1_score`, `roc_auc`, and `confusion_matrix` into `ml_model_registry` — and returns `insufficient_real_data` if labeled positives/negatives are too sparse.
- **False positive / detection limitations:**
  - Encrypted HTTPS request bodies and server-side data sharing are invisible under Chrome MV3.
  - Lexical domain features alone cannot prove tracking intent or legal consent violation.
  - Single missing cookie flags (e.g., non-`HttpOnly`) often serve legitimate client-side functionality.

---

## 4. Phase 4 API Endpoints (`/api/v1/intelligence`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/intelligence/trackers/status` | Active tracker count, source attribution, versions, category breakdown, update history |
| `POST` | `/api/v1/intelligence/trackers/refresh` | SSRF-guarded HTTPS refresh from Disconnect `services.json` |
| `GET` | `/api/v1/intelligence/domains/{fqdn}` | Full domain intelligence lookup (`?first_party=`) |
| `GET` | `/api/v1/intelligence/data-flows` | Paginated evidence-backed website → 3P domain flows |
| `GET` | `/api/v1/intelligence/cookies/analysis/{visit_id}` | Nuanced cookie metadata report (zero raw values) |
| `GET` | `/api/v1/intelligence/behaviour/{domain}` | Historical baseline metrics for a site |
| `GET`/`PUT` | `/api/v1/intelligence/risk-weights` | Read/update configurable risk weights |
| `GET` | `/api/v1/intelligence/evidence/{detection_id}` | Complete detection evidence & explanation dossier |
| `POST` | `/api/v1/intelligence/ml/evaluate` | Run reproducible scikit-learn evaluation on real DB records |
| `GET` | `/api/v1/intelligence/ml/models` | List versioned model registry entries & metrics |
