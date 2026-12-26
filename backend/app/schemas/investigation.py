from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: str
    status: str
    assigned_to_user_id: str | None
    evidence: dict
    notes: str
    outcome: str | None
    created_at: datetime
    updated_at: datetime


class AssignmentRequest(BaseModel):
    assigned_to_user_id: str | None = None


class InvestigationNoteRequest(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class AuditEventResponse(BaseModel):
    id: int
    actor_user_id: str | None
    action: str
    entity_type: str
    entity_id: str
    details: dict
    created_at: datetime
