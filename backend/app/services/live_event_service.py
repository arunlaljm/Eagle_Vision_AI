from sqlalchemy.orm import Session

from app.models.live_event import LiveEvent


def publish_live_event(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict,
    customer_user_id: str | None = None,
    staff_visible: bool = True
) -> LiveEvent:
    event = LiveEvent(
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        customer_user_id=customer_user_id,
        staff_visible=staff_visible,
        payload=payload
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
