from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.models.notification import Notification
from app.models.audit_log import AuditLog
from app.schemas.notification import NotificationResponse


router = APIRouter(prefix="/notifications", tags=["notifications"])


class SupportRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=120)
    message: str = Field(min_length=3, max_length=4000)


@router.post("/support")
def create_support_request(
    payload: SupportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    import secrets
    ticket = f"VB-{secrets.token_hex(4).upper()}"
    db.add(Notification(
        user_id=user.id,
        title="Support request received",
        message=f"{ticket}: {payload.topic}",
        payload={
            "ticket": ticket,
            "topic": payload.topic,
            "status": "OPEN"
        }
    ))
    db.add(AuditLog(
        actor_user_id=user.id,
        action="SUPPORT_REQUEST_CREATED",
        entity_type="Notification",
        entity_id=ticket,
        details={"topic": payload.topic, "message": payload.message}
    ))
    db.commit()
    return {"ticket": ticket, "status": "OPEN"}


@router.get("/me", response_model=list[NotificationResponse])
def list_my_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(Notification).filter(
        Notification.user_id == user.id
    ).order_by(Notification.created_at.desc(), Notification.id.desc()).all()


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == user.id
    ).first()
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification was not found."
        )
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification
