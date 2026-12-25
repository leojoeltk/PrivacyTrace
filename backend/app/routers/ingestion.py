from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import BrowserDevice, User
from app.routers.deps import get_ingestion_principal
from app.schemas.events import (
    BatchIngestionRequest,
    BatchIngestionResponse,
    RiskAssessmentOut,
)
from app.services.event_processor import process_ingestion_batch
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/ingestion", tags=["Extension Telemetry Ingestion"])


@router.post("/batch", response_model=BatchIngestionResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_batch(
    payload: BatchIngestionRequest,
    principal: tuple[User, BrowserDevice | None] = Depends(get_ingestion_principal),
    db: Session = Depends(get_db),
):
    """
    Receives privacy-minimized visit, request, cookie-metadata, and detection
    batches from the Phase 2 Chrome Extension. Re-validates domains, tracker intelligence,
    evidence tiers, and risk scores independently on the backend.
    """
    user, device = principal
    visit, stats, risk_assessment, alerts_created = process_ingestion_batch(
        db=db,
        user=user,
        device=device,
        payload=payload,
    )

    # Push newly created alerts to connected authenticated WebSocket clients
    for alert in alerts_created:
        delivered = await ws_manager.broadcast_to_user(
            user.id,
            {
                "type": "alert.created",
                "alert": {
                    "id": str(alert.id),
                    "title": alert.title,
                    "message": alert.message,
                    "risk_category": alert.risk_category,
                    "evidence_level": alert.evidence_level,
                    "created_at": alert.created_at.isoformat(),
                },
            },
        )
        if delivered:
            alert.delivered_ws = True
    if alerts_created:
        db.commit()

    return BatchIngestionResponse(
        visit_id=visit.id,
        requests_inserted=stats["requests_inserted"],
        requests_deduplicated=stats["requests_deduplicated"],
        cookies_upserted=stats["cookies_upserted"],
        detections_inserted=stats["detections_inserted"],
        detections_deduplicated=stats["detections_deduplicated"],
        alerts_created=len(alerts_created),
        risk_assessment=RiskAssessmentOut.model_validate(risk_assessment),
    )
