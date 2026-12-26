from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.core.errors import ApplicationError
from app.database.database import get_db
from app.models.investigation import Investigation
from app.models.user import User
from app.schemas.investigation import (
    AssignmentRequest,
    AuditEventResponse,
    InvestigationNoteRequest,
    InvestigationResponse
)
from app.models.audit_log import AuditLog
from pydantic import BaseModel, Field
from app.services.investigation_service import (
    add_investigation_note,
    assign_investigation,
    get_investigation_timeline
)


router = APIRouter(prefix="/investigations", tags=["investigations"])
staff_access = [Depends(require_roles("ADMIN", "INVESTIGATOR"))]


class InvestigationCreateRequest(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=36)
    notes: str = Field(default="", max_length=4000)


@router.post("", response_model=InvestigationResponse, dependencies=staff_access)
def create_investigation(payload: InvestigationCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.transaction import Transaction
    transaction = db.get(Transaction, payload.transaction_id)
    if transaction is None or transaction.source not in {
        "PRODUCTION",
        "SIMULATION",
        "SIMULATED_DEMO"
    }:
        raise ApplicationError(404, "TRANSACTION_NOT_FOUND", "Transaction was not found.")
    existing = db.query(Investigation).filter(
        Investigation.transaction_id == transaction.id
    ).first()
    if existing:
        return existing
    investigation = Investigation(
        transaction_id=transaction.id,
        status="OPEN",
        assigned_to_user_id=user.id if user.role == "INVESTIGATOR" else None,
        evidence={},
        notes=payload.notes.strip()
    )
    db.add(investigation)
    db.flush()
    db.add(AuditLog(
        actor_user_id=user.id,
        action="INVESTIGATION_CREATED",
        entity_type="Investigation",
        entity_id=str(investigation.id),
        details={"transaction_id": transaction.id, "notes": payload.notes.strip()}
    ))
    db.commit()
    db.refresh(investigation)
    return investigation


class InvestigationStatusRequest(BaseModel):
    notes: str = Field(default="", max_length=4000)


@router.get("", response_model=list[InvestigationResponse], dependencies=staff_access)
def list_investigations(
    status: str | None = Query(default=None, max_length=20),
    source: Literal[
        "PRODUCTION",
        "SIMULATION",
        "SIMULATED_DEMO",
        "DEMO",
        "ALL"
    ] = "PRODUCTION",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from app.models.transaction import Transaction
    query = db.query(Investigation).join(
        Transaction,
        Investigation.transaction_id == Transaction.id
    )
    if source == "DEMO":
        query = query.filter(
            Transaction.source.in_(("SIMULATION", "SIMULATED_DEMO"))
        )
    elif source != "ALL":
        query = query.filter(Transaction.source == source)
    if user.role == "INVESTIGATOR":
        query = query.filter(
            (Investigation.assigned_to_user_id == user.id)
            | (Investigation.assigned_to_user_id.is_(None))
        )
    if status:
        query = query.filter(Investigation.status == status.upper())
    return query.order_by(Investigation.created_at.desc()).all()


@router.post(
    "/{investigation_id}/assignment",
    response_model=InvestigationResponse,
    dependencies=staff_access
)
def assign_case(
    investigation_id: int,
    payload: AssignmentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return assign_investigation(
        db,
        investigation_id,
        user,
        payload.assigned_to_user_id
    )


@router.post(
    "/{investigation_id}/notes",
    response_model=InvestigationResponse,
    dependencies=staff_access
)
def add_note(
    investigation_id: int,
    payload: InvestigationNoteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return add_investigation_note(
        db,
        investigation_id,
        user,
        payload.note
    )


@router.get(
    "/{investigation_id}/timeline",
    response_model=list[AuditEventResponse],
    dependencies=staff_access
)
def get_case_timeline(
    investigation_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    investigation = db.get(Investigation, investigation_id)
    if investigation is None:
        raise ApplicationError(404, "CASE_NOT_FOUND", "Investigation was not found.")
    if (
        user.role == "INVESTIGATOR"
        and investigation.assigned_to_user_id not in (None, user.id)
    ):
        raise ApplicationError(
            403,
            "CASE_NOT_ASSIGNED",
            "This investigation is assigned to another investigator."
        )
    return get_investigation_timeline(db, investigation)


@router.post("/{investigation_id}/resolve", response_model=InvestigationResponse, dependencies=staff_access)
def resolve_case(investigation_id: int, payload: InvestigationStatusRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    investigation = db.get(Investigation, investigation_id)
    if investigation is None:
        raise ApplicationError(404, "CASE_NOT_FOUND", "Investigation was not found.")
    investigation.status = "RESOLVED"
    if payload.notes.strip():
        investigation.notes = f"{investigation.notes}\n[{user.username}] {payload.notes.strip()}".strip()
    db.add(AuditLog(actor_user_id=user.id, action="INVESTIGATION_RESOLVED", entity_type="Investigation", entity_id=str(investigation.id), details={"notes": payload.notes}))
    db.commit()
    db.refresh(investigation)
    return investigation


@router.post("/{investigation_id}/escalate", response_model=InvestigationResponse, dependencies=staff_access)
def escalate_case(investigation_id: int, payload: InvestigationStatusRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    investigation = db.get(Investigation, investigation_id)
    if investigation is None:
        raise ApplicationError(404, "CASE_NOT_FOUND", "Investigation was not found.")
    investigation.status = "ESCALATED"
    if payload.notes.strip():
        investigation.notes = f"{investigation.notes}\n[{user.username}] {payload.notes.strip()}".strip()
    db.add(AuditLog(actor_user_id=user.id, action="INVESTIGATION_ESCALATED", entity_type="Investigation", entity_id=str(investigation.id), details={"notes": payload.notes}))
    db.commit()
    db.refresh(investigation)
    return investigation
