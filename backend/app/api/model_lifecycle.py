from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.errors import ApplicationError
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.model_candidate import ModelCandidate
from app.models.user import User
from app.services.model_lifecycle_service import (
    DATASET_DIR,
    candidate_response,
    prepare_training_dataset,
    promote_candidate,
    rollback_latest_candidate,
    train_and_evaluate_candidate
)
from ai_engine.ml.predict import get_deployed_model_version


router = APIRouter(
    prefix="/admin/model-lifecycle",
    tags=["model-lifecycle"],
    dependencies=[Depends(require_roles("ADMIN"))]
)


class CandidateTrainingRequest(BaseModel):
    dataset_version: str = Field(min_length=24, max_length=24)


class CandidateApprovalRequest(BaseModel):
    confirmed: bool
    reason: str = Field(min_length=3, max_length=4000)


def _audit(
    db: Session,
    administrator: User,
    action: str,
    entity_id: str,
    details: dict
) -> None:
    db.add(AuditLog(
        actor_user_id=administrator.id,
        action=action,
        entity_type="ModelCandidate",
        entity_id=entity_id,
        details=details
    ))


@router.get("/status")
def model_lifecycle_status(db: Session = Depends(get_db)):
    latest_dataset = None
    if DATASET_DIR.exists():
        manifests = sorted(
            DATASET_DIR.glob("*/manifest.json"),
            key=lambda path: path.stat().st_mtime,
            reverse=True
        )
        if manifests:
            latest_dataset = json.loads(
                manifests[0].read_text(encoding="utf-8")
            )
    candidates = db.query(ModelCandidate).order_by(
        ModelCandidate.created_at.desc()
    ).limit(20).all()
    return {
        "deployed_xgboost_version": get_deployed_model_version(),
        "latest_dataset": latest_dataset,
        "candidates": [
            candidate_response(candidate)
            for candidate in candidates
        ],
        "rollback_available": any(
            candidate.status == "PROMOTED"
            and candidate.previous_artifact_path
            for candidate in candidates
        ),
        "generated_at": datetime.now(timezone.utc)
    }


@router.post("/datasets/prepare")
def prepare_dataset(
    administrator: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    manifest = prepare_training_dataset(db)
    _audit(
        db,
        administrator,
        "MODEL_TRAINING_DATA_PREPARED",
        str(manifest["dataset_version"]),
        {
            "dataset_version": manifest["dataset_version"],
            "splits": manifest["splits"],
            "duplicate_rows_excluded": manifest["duplicate_rows_excluded"],
            "conflicting_feature_rows_excluded": manifest[
                "conflicting_feature_rows_excluded"
            ],
            "synthetic_only": True
        }
    )
    db.commit()
    return manifest


@router.post("/candidates/train")
def train_candidate(
    payload: CandidateTrainingRequest,
    administrator: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    candidate = train_and_evaluate_candidate(
        db,
        payload.dataset_version,
        administrator
    )
    _audit(
        db,
        administrator,
        "MODEL_CANDIDATE_TRAINED_AND_EVALUATED",
        candidate.id,
        {
            "dataset_version": candidate.dataset_version,
            "candidate_metrics": candidate.candidate_metrics,
            "baseline_metrics": candidate.baseline_metrics
        }
    )
    db.commit()
    db.refresh(candidate)
    return candidate_response(candidate)


@router.post("/candidates/{candidate_id}/promote")
def promote_model_candidate(
    candidate_id: str,
    payload: CandidateApprovalRequest,
    administrator: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    if not payload.confirmed:
        raise ApplicationError(
            400,
            "PROMOTION_CONFIRMATION_REQUIRED",
            "Explicit administrator confirmation is required."
        )
    candidate = db.get(ModelCandidate, candidate_id)
    if candidate is None:
        raise ApplicationError(
            404,
            "MODEL_CANDIDATE_NOT_FOUND",
            "Model candidate was not found."
        )
    promoted = promote_candidate(
        db,
        candidate,
        administrator,
        payload.reason
    )
    return candidate_response(promoted)


@router.post("/rollback")
def rollback_model_candidate(
    payload: CandidateApprovalRequest,
    administrator: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    if not payload.confirmed:
        raise ApplicationError(
            400,
            "ROLLBACK_CONFIRMATION_REQUIRED",
            "Explicit administrator confirmation is required."
        )
    candidate = rollback_latest_candidate(
        db,
        administrator,
        payload.reason
    )
    return candidate_response(candidate)
