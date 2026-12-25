from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.analysis import Alert
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.alerts import AlertOut, AlertStatusUpdateRequest
from app.schemas.common import PaginatedResponse
from app.services.alert_service import update_alert_status

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("", response_model=PaginatedResponse[AlertOut])
def list_alerts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    alert_status: str | None = Query(
        default=None, alias="status", pattern="^(unread|read|dismissed|escalated)$"
    ),
    risk_category: str | None = Query(default=None, pattern="^(low|medium|high|critical)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = select(Alert).where(Alert.user_id == current_user.id)
    if alert_status:
        base = base.where(Alert.status == alert_status)
    if risk_category:
        base = base.where(Alert.risk_category == risk_category)

    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = db.execute(
        base.order_by(desc(Alert.created_at)).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return PaginatedResponse(
        items=[AlertOut.model_validate(a) for a in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


@router.patch("/{alert_id}", response_model=AlertOut)
def patch_alert_status(
    alert_id: UUID,
    payload: AlertStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = update_alert_status(db, current_user.id, alert_id, payload.status)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)
