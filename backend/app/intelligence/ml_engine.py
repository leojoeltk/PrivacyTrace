from pathlib import Path
from typing import Any
from uuid import UUID

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analysis import DetectionEvent
from app.models.domain import Domain, TrackerIntelligence
from app.models.intelligence import MlModelRegistry
from app.models.telemetry import CookieMetadata, ThirdPartyRequest, WebsiteVisit

MIN_VISITS_FOR_ANOMALY_MODEL = 30
MIN_DOMAINS_FOR_CLASSIFIER = 20
MODEL_ARTIFACT_DIR = Path("/app/ml_artifacts")

VISIT_FEATURE_COLUMNS = [
    "unique_tp_domains",
    "known_tracker_count",
    "total_tp_requests",
    "persistent_cookies",
    "samesite_none_cookies",
    "pii_indicator_count",
]


def build_visit_feature_matrix(db: Session, user_id: UUID) -> pd.DataFrame:
    """Builds a real numeric feature table directly from PostgreSQL visit records."""
    visits = db.execute(
        select(WebsiteVisit).where(WebsiteVisit.user_id == user_id).order_by(WebsiteVisit.started_at.asc())
    ).scalars().all()
    if not visits:
        return pd.DataFrame(columns=["visit_id", *VISIT_FEATURE_COLUMNS])

    rows: list[dict[str, Any]] = []
    for v in visits:
        unique_tp = db.execute(
            select(func.count(func.distinct(ThirdPartyRequest.destination_domain_id))).where(
                ThirdPartyRequest.visit_id == v.id,
                ThirdPartyRequest.is_third_party.is_(True),
            )
        ).scalar_one()
        persistent_c = db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == v.id,
                CookieMetadata.is_session.is_(False),
            )
        ).scalar_one()
        ss_none = db.execute(
            select(func.count(CookieMetadata.id)).where(
                CookieMetadata.visit_id == v.id,
                CookieMetadata.same_site == "no_restriction",
            )
        ).scalar_one()
        pii_cnt = db.execute(
            select(func.count(DetectionEvent.id)).where(
                DetectionEvent.visit_id == v.id,
                DetectionEvent.evidence_level.in_(
                    ["potential_pii_transmission", "confirmed_pii_transmission"]
                ),
            )
        ).scalar_one()

        rows.append(
            {
                "visit_id": str(v.id),
                "unique_tp_domains": int(unique_tp),
                "known_tracker_count": int(v.known_tracker_count),
                "total_tp_requests": int(v.third_party_count),
                "persistent_cookies": int(persistent_c),
                "samesite_none_cookies": int(ss_none),
                "pii_indicator_count": int(pii_cnt),
            }
        )
    return pd.DataFrame(rows)


def score_visit_anomaly(db: Session, user_id: UUID, visit_id: UUID) -> dict[str, Any]:
    """
    Unsupervised IsolationForest anomaly scoring on REAL persisted user visits.
    Reports `insufficient_baseline` honestly until N >= 30 real visits exist.
    """
    df = build_visit_feature_matrix(db, user_id)
    if len(df) < MIN_VISITS_FOR_ANOMALY_MODEL:
        return {
            "ml_status": "insufficient_baseline",
            "ml_anomaly_score": 0,
            "model_version": None,
            "explanation": (
                f"Collected {len(df)}/{MIN_VISITS_FOR_ANOMALY_MODEL} real visits required before "
                "enabling IsolationForest anomaly scoring."
            ),
        }

    X = df[VISIT_FEATURE_COLUMNS].astype(float).values
    iso = IsolationForest(n_estimators=100, contamination=0.08, random_state=42)
    iso.fit(X)

    target_idx = df.index[df["visit_id"] == str(visit_id)].tolist()
    if not target_idx:
        return {
            "ml_status": "insufficient_baseline",
            "ml_anomaly_score": 0,
            "model_version": "iforest-v1.0.0",
            "explanation": "Visit not found in feature matrix.",
        }

    raw_score = float(iso.decision_function(X[target_idx])[0])  # Lower = more anomalous
    pred = int(iso.predict(X[target_idx])[0])  # -1 = anomaly, 1 = normal

    if pred == -1:
        # Map negative decision score conservatively into 5..25 anomaly points
        pts = int(np.clip(round(abs(raw_score) * 80 + 8), 5, 25))
        return {
            "ml_status": "scored",
            "ml_anomaly_score": pts,
            "model_version": "iforest-v1.0.0",
            "explanation": (
                f"ML prediction (unverified anomaly signal): visit feature profile deviated "
                f"from {len(df)} historical real visits (decision_score={raw_score:.3f})."
            ),
        }

    return {
        "ml_status": "scored",
        "ml_anomaly_score": 0,
        "model_version": "iforest-v1.0.0",
        "explanation": f"Visit falls within normal historical tracking distribution ({len(df)} visits).",
    }


def _extract_domain_lexical_features(fqdn: str) -> list[float]:
    host = fqdn.lower()
    labels = host.split(".")
    keywords = ("ad", "ads", "track", "pixel", "stat", "analytics", "metric", "tag", "sync", "beacon", "log")
    kw_hits = sum(1 for kw in keywords if kw in host)
    return [
        float(len(host)),
        float(len(labels)),
        float(sum(c.isdigit() for c in host)),
        float(host.count("-")),
        float(kw_hits),
        float(1 if any(k in labels[0] for k in ("cdn", "static", "img", "fonts")) else 0),
    ]


def train_and_evaluate_domain_classifier(db: Session, version: str = "1.0.0") -> dict[str, Any]:
    """
    Trains & evaluates a reproducible RandomForest lexical domain classifier using
    ONLY real records present in PostgreSQL (`domains` joined with `tracker_intelligence`).
    Explicitly refuses to fabricate synthetic accuracy metrics if labeled classes are too small.
    """
    tracker_domain_ids = set(
        db.execute(
            select(TrackerIntelligence.domain_id).where(TrackerIntelligence.is_active.is_(True))
        ).scalars().all()
    )
    all_domains = db.execute(select(Domain)).scalars().all()

    rows = []
    for d in all_domains:
        label = 1 if d.id in tracker_domain_ids else 0
        feats = _extract_domain_lexical_features(str(d.fqdn))
        rows.append({"fqdn": str(d.fqdn), "label": label, "feats": feats})

    df = pd.DataFrame(rows)
    positives = int((df["label"] == 1).sum()) if len(df) else 0
    negatives = int((df["label"] == 0).sum()) if len(df) else 0

    if len(df) < MIN_DOMAINS_FOR_CLASSIFIER or positives < 5 or negatives < 5:
        return {
            "status": "insufficient_real_data",
            "sample_count": len(df),
            "positive_tracker_domains": positives,
            "negative_non_tracker_domains": negatives,
            "message": (
                "Insufficient real labeled positive/negative domains in PostgreSQL for honest "
                "train/test evaluation (need >=20 total, >=5 trackers, >=5 non-trackers). "
                "PRIVACYTRACE does not train on invented datasets or report synthetic accuracy."
            ),
        }

    X = np.array(df["feats"].tolist(), dtype=float)
    y = df["label"].to_numpy(dtype=int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.3, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=120, max_depth=6, class_weight="balanced", random_state=42
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)
    y_prob = clf.predict_proba(X_test)[:, 1]

    precision = float(precision_score(y_test, y_pred, zero_division=0))
    recall = float(recall_score(y_test, y_pred, zero_division=0))
    f1 = float(f1_score(y_test, y_pred, zero_division=0))
    cm = confusion_matrix(y_test, y_pred).tolist()
    roc_auc = float(roc_auc_score(y_test, y_prob)) if len(set(y_test)) > 1 else None

    MODEL_ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    artifact_file = MODEL_ARTIFACT_DIR / f"domain_rf_v{version}.joblib"
    joblib.dump(clf, artifact_file)

    metrics = {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "confusion_matrix": cm,
        "test_samples": int(len(y_test)),
        "train_samples": int(len(y_train)),
    }
    limitations = (
        "Lexical domain-name features alone cannot prove tracking intent or data disclosure. "
        "Predictions are assistive signals only and must never replace intelligence-list or "
        "direct-evidence verification. Re-evaluate after expanding real Disconnect list entries."
    )

    existing = db.execute(
        select(MlModelRegistry).where(
            MlModelRegistry.model_name == "domain_tracker_classifier",
            MlModelRegistry.version == version,
        )
    ).scalar_one_or_none()
    if existing:
        existing.sample_count = int(len(df))
        existing.metrics = metrics
        existing.artifact_path = str(artifact_file)
    else:
        db.add(
            MlModelRegistry(
                model_name="domain_tracker_classifier",
                version=version,
                algorithm="RandomForestClassifier (scikit-learn)",
                dataset_provenance=(
                    f"PostgreSQL domains + tracker_intelligence "
                    f"(positives={positives}, negatives={negatives})"
                ),
                sample_count=int(len(df)),
                metrics=metrics,
                limitations=limitations,
                artifact_path=str(artifact_file),
                is_active=True,
            )
        )
    db.commit()

    return {
        "status": "evaluated",
        "model_name": "domain_tracker_classifier",
        "version": version,
        "sample_count": int(len(df)),
        "metrics": metrics,
        "limitations": limitations,
    }
