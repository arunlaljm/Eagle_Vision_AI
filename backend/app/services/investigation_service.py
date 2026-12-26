from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.audit_log import AuditLog
from app.models.investigation import Investigation
from app.models.user import User


def assign_investigation(
    db: Session,
    investigation_id: int,
    actor: User,
    assigned_to_user_id: str | None
) -> Investigation:
    investigation = db.query(Investigation).filter(
        Investigation.id == investigation_id
    ).with_for_update().first()
    if investigation is None:
        raise ApplicationError(404, "CASE_NOT_FOUND", "Investigation was not found.")
    if investigation.status != "OPEN":
        raise ApplicationError(409, "CASE_CLOSED", "Closed investigations cannot be assigned.")

    assignee_id = assigned_to_user_id or actor.id
    if actor.role == "INVESTIGATOR" and assignee_id != actor.id:
        raise ApplicationError(
            403,
            "ASSIGNMENT_FORBIDDEN",
            "Investigators may assign an open case only to themselves."
        )
    if (
        actor.role == "INVESTIGATOR"
        and investigation.assigned_to_user_id not in (None, actor.id)
    ):
        raise ApplicationError(
            403,
            "CASE_ASSIGNED_TO_OTHER",
            "Only an admin can reassign a case owned by another investigator."
        )
    assignee = db.get(User, assignee_id)
    if assignee is None or not assignee.is_active or assignee.role != "INVESTIGATOR":
        raise ApplicationError(
            400,
            "INVALID_ASSIGNEE",
            "The assignee must be an active investigator."
        )

    investigation.assigned_to_user_id = assignee.id
    db.add(AuditLog(
        actor_user_id=actor.id,
        action="INVESTIGATION_ASSIGNED",
        entity_type="Investigation",
        entity_id=str(investigation.id),
        details={"assigned_to_user_id": assignee.id}
    ))
    db.commit()
    db.refresh(investigation)
    return investigation


def add_investigation_note(
    db: Session,
    investigation_id: int,
    actor: User,
    note: str
) -> Investigation:
    investigation = db.query(Investigation).filter(
        Investigation.id == investigation_id
    ).with_for_update().first()
    if investigation is None:
        raise ApplicationError(404, "CASE_NOT_FOUND", "Investigation was not found.")
    if investigation.status != "OPEN":
        raise ApplicationError(409, "CASE_CLOSED", "Closed investigations cannot be updated.")
    if (
        actor.role == "INVESTIGATOR"
        and investigation.assigned_to_user_id not in (None, actor.id)
    ):
        raise ApplicationError(
            403,
            "CASE_NOT_ASSIGNED",
            "This investigation is assigned to another investigator."
        )

    timestamp = datetime.now(timezone.utc).isoformat()
    entry = f"[{timestamp}] {actor.username}: {note.strip()}"
    investigation.notes = (
        f"{investigation.notes}\n{entry}".strip()
        if investigation.notes
        else entry
    )
    db.add(AuditLog(
        actor_user_id=actor.id,
        action="INVESTIGATION_NOTE_ADDED",
        entity_type="Investigation",
        entity_id=str(investigation.id),
        details={"note": note.strip()}
    ))
    db.commit()
    db.refresh(investigation)
    return investigation


def get_investigation_timeline(
    db: Session,
    investigation: Investigation
) -> list[AuditLog]:
    return db.query(AuditLog).filter(
        (
            (AuditLog.entity_type == "Investigation")
            & (AuditLog.entity_id == str(investigation.id))
        )
        | (
            (AuditLog.entity_type == "Transaction")
            & (AuditLog.entity_id == investigation.transaction_id)
        )
    ).order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).all()
