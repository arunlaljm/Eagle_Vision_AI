import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, oauth2_scheme
from app.core.security import decode_access_token
from app.database.database import get_db, SessionLocal
from app.models.live_event import LiveEvent
from app.models.transaction import Transaction
from app.models.user import User


router = APIRouter(prefix="/events", tags=["live-events"])


def _exclude_simulation_events(query, include_demo_deposits=False):
    source = LiveEvent.payload["source"].as_string()
    query = query.outerjoin(
        Transaction,
        and_(
            LiveEvent.entity_type == "Transaction",
            LiveEvent.entity_id == Transaction.id
        )
    )
    return query.filter(
        or_(
            LiveEvent.entity_type != "Transaction",
            Transaction.source == "PRODUCTION",
            and_(
                Transaction.source == "SIMULATED_DEMO",
                or_(
                    include_demo_deposits,
                    Transaction.transaction_type == "TRANSFER"
                )
            )
        )
    ).filter(
        or_(
            source.is_(None),
            source != "SIMULATION"
        )
    )


@router.get("/recent")
def recent_events(
    since_id: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = _exclude_simulation_events(
        db.query(LiveEvent).filter(LiveEvent.id > since_id),
        include_demo_deposits=user.role == "CUSTOMER"
    )
    if user.role == "CUSTOMER":
        query = query.filter(LiveEvent.customer_user_id == user.id)
    else:
        query = query.filter(LiveEvent.staff_visible.is_(True))
    events = query.order_by(LiveEvent.id.asc()).limit(limit).all()
    return [
        {
            "event_id": event.event_id,
            "sequence_id": event.id,
            "event_type": event.event_type,
            "entity_type": event.entity_type,
            "entity_id": event.entity_id,
            "timestamp": event.created_at.isoformat(),
            "payload": event.payload
        }
        for event in events
    ]


def _event_stream_principal(token: str = Depends(oauth2_scheme)) -> tuple[str, str]:
    try:
        payload = decode_access_token(token)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
            headers={"WWW-Authenticate": "Bearer"}
        ) from error
    with SessionLocal() as db:
        user = db.get(User, payload["sub"])
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Inactive or unknown account.",
                headers={"WWW-Authenticate": "Bearer"}
            )
        return user.id, user.role


@router.get("/stream")
async def event_stream(
    since_id: int = Query(default=0, ge=0),
    principal: tuple[str, str] = Depends(_event_stream_principal)
):
    user_id, role = principal
    last_id = since_id

    async def generate():
        nonlocal last_id
        yield ": connected\n\n"
        while True:
            db = SessionLocal()
            try:
                query = _exclude_simulation_events(
                    db.query(LiveEvent).filter(LiveEvent.id > last_id),
                    include_demo_deposits=role == "CUSTOMER"
                )
                if role == "CUSTOMER":
                    query = query.filter(LiveEvent.customer_user_id == user_id)
                else:
                    query = query.filter(LiveEvent.staff_visible.is_(True))
                events = query.order_by(LiveEvent.id.asc()).limit(100).all()
                if events:
                    for event in events:
                        last_id = event.id
                        data = {
                            "event_id": event.event_id,
                            "sequence_id": event.id,
                            "event_type": event.event_type,
                            "entity_type": event.entity_type,
                            "entity_id": event.entity_id,
                            "timestamp": event.created_at.isoformat(),
                            "payload": event.payload
                        }
                        yield f"id: {event.id}\n"
                        yield f"event: {event.event_type}\n"
                        yield f"data: {json.dumps(data)}\n\n"
                else:
                    yield ": keepalive\n\n"
            finally:
                db.close()
            await asyncio.sleep(1)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )
