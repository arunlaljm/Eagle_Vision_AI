from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import uuid

import joblib
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score
)
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ApplicationError
from app.models.audit_log import AuditLog
from app.models.model_candidate import ModelCandidate
from app.models.transaction import Transaction
from app.models.user import User
from ai_engine.ml.feature_pipeline import prepare_live_transaction
from ai_engine.ml.predict import (
    DEPLOYED_MODEL_MANIFEST,
    MODEL_REGISTRY_DIR,
    get_deployed_model_details,
    get_deployed_model_version,
    load_trained_model
)
from ai_engine.ml.train_model import train_xgboost


BACKEND_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = BACKEND_DIR / "storage"
DATASET_DIR = STORAGE_DIR / "training_datasets"
CANDIDATE_DIR = STORAGE_DIR / "model_candidates"
REGISTRY_MODEL_DIR = MODEL_REGISTRY_DIR / "models"
_SYNTHETIC_SOURCES = ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")


def _transaction_row(transaction: Transaction) -> dict[str, object]:
    if (
        transaction.sender_account is None
        or transaction.receiver_account is None
    ):
        raise ValueError(
            f"Transaction {transaction.id} does not have both linked accounts."
        )
    sender_before = float(transaction.sender_balance_before)
    receiver_before = float(transaction.receiver_balance_before)
    amount = float(transaction.amount)
    return {
        "transaction_id": transaction.id,
        "created_at": transaction.created_at.isoformat(),
        "isFraud": int(transaction.synthetic_ground_truth is True),
        "step": transaction.step,
        "type": transaction.transaction_type,
        "amount": amount,
        "nameOrig": transaction.sender_account.account_number,
        "oldbalanceOrg": sender_before,
        "newbalanceOrig": max(0.0, sender_before - amount),
        "nameDest": transaction.receiver_account.account_number,
        "oldbalanceDest": receiver_before,
        "newbalanceDest": receiver_before + amount
    }


def _fingerprint(row: tuple[object, ...]) -> str:
    serialized = json.dumps(
        [None if pd.isna(value) else str(value) for value in row],
        separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _temporal_splits(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    ordered = frame.sort_values(
        ["created_at", "transaction_id"],
        kind="stable"
    )
    timestamps = ordered["created_at"].drop_duplicates().tolist()
    if len(timestamps) < 3:
        raise ApplicationError(
            409,
            "TRAINING_SPLIT_INSUFFICIENT",
            "At least three distinct transaction timestamps are required for chronological train, validation, and test splits."
        )

    train_end = max(1, int(len(timestamps) * 0.70))
    validation_end = max(train_end + 1, int(len(timestamps) * 0.85))
    if validation_end >= len(timestamps):
        raise ApplicationError(
            409,
            "TRAINING_SPLIT_INSUFFICIENT",
            "Not enough distinct timestamps remain for three non-overlapping chronological splits."
        )

    train_times = set(timestamps[:train_end])
    validation_times = set(timestamps[train_end:validation_end])
    test_times = set(timestamps[validation_end:])
    splits = {
        "train": ordered[ordered["created_at"].isin(train_times)].copy(),
        "validation": ordered[
            ordered["created_at"].isin(validation_times)
        ].copy(),
        "test": ordered[ordered["created_at"].isin(test_times)].copy()
    }
    for name, split in splits.items():
        if set(split["isFraud"].astype(int)) != {0, 1}:
            raise ApplicationError(
                409,
                "TRAINING_SPLIT_CLASS_MISSING",
                f"The chronological {name} split must contain both explicitly confirmed classes."
            )
    return splits


def prepare_training_dataset(db: Session) -> dict[str, object]:
    transactions = db.query(Transaction).options(
        joinedload(Transaction.sender_account),
        joinedload(Transaction.receiver_account)
    ).filter(
        Transaction.source.in_(_SYNTHETIC_SOURCES),
        Transaction.synthetic_ground_truth.is_not(None)
    ).order_by(
        Transaction.created_at.asc(),
        Transaction.id.asc()
    ).all()
    if not transactions:
        raise ApplicationError(
            409,
            "NO_CONFIRMED_LABELS",
            "No synthetic transactions have explicit confirmed labels. Assign ground truth through administrator review before preparing training data."
        )

    raw_rows = [_transaction_row(item) for item in transactions]
    raw = pd.DataFrame(raw_rows)
    targets = raw.pop("isFraud").astype(int)
    transaction_ids = raw.pop("transaction_id")
    created_at = raw.pop("created_at")
    features = prepare_live_transaction(raw)
    feature_names = list(features.columns)
    fingerprints = [
        _fingerprint(tuple(values))
        for values in features.itertuples(index=False, name=None)
    ]
    labels_by_fingerprint: dict[str, set[int]] = {}
    for fingerprint, label in zip(fingerprints, targets, strict=True):
        labels_by_fingerprint.setdefault(fingerprint, set()).add(int(label))
    conflicting = {
        fingerprint
        for fingerprint, labels in labels_by_fingerprint.items()
        if len(labels) > 1
    }
    seen: set[str] = set()
    retained_indices = []
    duplicate_count = 0
    conflict_count = 0
    for index, fingerprint in enumerate(fingerprints):
        if fingerprint in conflicting:
            conflict_count += 1
        elif fingerprint in seen:
            duplicate_count += 1
        else:
            seen.add(fingerprint)
            retained_indices.append(index)
    if not retained_indices:
        raise ApplicationError(
            409,
            "NO_DISTINCT_TRAINING_RECORDS",
            "Duplicate or conflicting feature rows left no usable labeled transactions."
        )

    prepared = features.iloc[retained_indices].reset_index(drop=True)
    prepared["isFraud"] = targets.iloc[retained_indices].reset_index(drop=True)
    prepared["transaction_id"] = transaction_ids.iloc[
        retained_indices
    ].reset_index(drop=True)
    prepared["created_at"] = created_at.iloc[
        retained_indices
    ].reset_index(drop=True)
    splits = _temporal_splits(prepared)
    source_signature = prepared[
        ["transaction_id", "created_at"] + feature_names + ["isFraud"]
    ].to_json(orient="records", date_format="iso")
    dataset_version = hashlib.sha256(
        source_signature.encode("utf-8")
    ).hexdigest()[:24]
    output_directory = DATASET_DIR / dataset_version
    output_directory.mkdir(parents=True, exist_ok=True)
    split_manifest: dict[str, dict[str, object]] = {}
    for split_name, split in splits.items():
        output = split[feature_names + ["isFraud"]]
        output.to_csv(output_directory / f"{split_name}.csv", index=False)
        split_manifest[split_name] = {
            "rows": int(len(output)),
            "fraud_labels": int(output["isFraud"].sum()),
            "legitimate_labels": int(len(output) - output["isFraud"].sum()),
            "first_transaction_at": split["created_at"].min(),
            "last_transaction_at": split["created_at"].max()
        }
    manifest = {
        "dataset_version": dataset_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "synthetic_only": True,
        "label_source": "explicit administrator ground truth",
        "unknown_labels_excluded": True,
        "temporal_split": True,
        "test_used_for_tuning": False,
        "feature_names": feature_names,
        "duplicate_rows_excluded": duplicate_count,
        "conflicting_feature_rows_excluded": conflict_count,
        "splits": split_manifest
    }
    manifest_path = output_directory / "manifest.json"
    temporary_path = manifest_path.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8"
    )
    os.replace(temporary_path, manifest_path)
    return manifest


def _metrics(model, features: pd.DataFrame, labels: pd.Series) -> dict:
    predictions = model.predict(features).astype(int)
    probabilities = model.predict_proba(features)[:, 1]
    matrix = confusion_matrix(labels, predictions, labels=[0, 1])
    true_negative, false_positive, false_negative, true_positive = (
        int(value) for value in matrix.ravel()
    )
    return {
        "precision": float(precision_score(
            labels,
            predictions,
            zero_division=0
        )),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "f1": float(f1_score(labels, predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(labels, probabilities)),
        "roc_auc": float(roc_auc_score(labels, probabilities)),
        "confusion_matrix": {
            "true_negative": true_negative,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_positive": true_positive
        },
        "false_positive_rate": (
            false_positive / (false_positive + true_negative)
            if false_positive + true_negative else None
        ),
        "false_negative_rate": (
            false_negative / (false_negative + true_positive)
            if false_negative + true_positive else None
        ),
        "samples": int(len(labels))
    }


def _load_split(dataset_version: str, split_name: str):
    dataset_path = (DATASET_DIR / dataset_version).resolve()
    if not dataset_path.is_relative_to(DATASET_DIR.resolve()):
        raise ApplicationError(
            400,
            "INVALID_DATASET_VERSION",
            "Dataset version is invalid."
        )
    manifest_path = dataset_path / "manifest.json"
    if not manifest_path.is_file():
        raise ApplicationError(
            404,
            "DATASET_NOT_FOUND",
            "Prepared training dataset was not found."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset_version") != dataset_version:
        raise ApplicationError(
            409,
            "DATASET_VERSION_MISMATCH",
            "Dataset manifest does not match the requested version."
        )
    frame = pd.read_csv(dataset_path / f"{split_name}.csv")
    feature_names = manifest.get("feature_names")
    if (
        not isinstance(feature_names, list)
        or not feature_names
        or any(name not in frame.columns for name in feature_names)
        or "isFraud" not in frame.columns
    ):
        raise ApplicationError(
            409,
            "FEATURE_SCHEMA_MISMATCH",
            "Prepared dataset feature schema is invalid."
        )
    labels = frame.pop("isFraud").astype(int)
    frame = frame[feature_names]
    return frame, labels, manifest


def train_and_evaluate_candidate(
    db: Session,
    dataset_version: str,
    created_by: User
) -> ModelCandidate:
    train_features, train_labels, manifest = _load_split(
        dataset_version,
        "train"
    )
    validation_features, validation_labels, _ = _load_split(
        dataset_version,
        "validation"
    )
    test_features, test_labels, _ = _load_split(dataset_version, "test")
    if (
        list(train_features.columns) != manifest["feature_names"]
        or list(validation_features.columns) != manifest["feature_names"]
        or list(test_features.columns) != manifest["feature_names"]
    ):
        raise ApplicationError(
            409,
            "FEATURE_SCHEMA_MISMATCH",
            "Train, validation, and test feature schemas do not match."
        )

    deployed_model = load_trained_model()
    deployed_features = list(
        getattr(deployed_model, "feature_names_in_", [])
    )
    if deployed_features and deployed_features != list(train_features.columns):
        raise ApplicationError(
            409,
            "DEPLOYED_FEATURE_SCHEMA_MISMATCH",
            "The labeled runtime feature schema is incompatible with the deployed XGBoost model."
        )
    candidate_model = train_xgboost(train_features, train_labels)
    metrics = {
        "validation": {
            "deployed": _metrics(
                deployed_model,
                validation_features,
                validation_labels
            ),
            "candidate": _metrics(
                candidate_model,
                validation_features,
                validation_labels
            )
        },
        "test": {
            "deployed": _metrics(
                deployed_model,
                test_features,
                test_labels
            ),
            "candidate": _metrics(
                candidate_model,
                test_features,
                test_labels
            )
        },
        "promotion_gate": {
            "uses": "validation only",
            "test_used_for_tuning": False
        }
    }
    candidate_id = uuid.uuid4().hex
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    artifact = CANDIDATE_DIR / f"{candidate_id}.joblib"
    joblib.dump(candidate_model, artifact)
    candidate = ModelCandidate(
        id=candidate_id,
        dataset_version=dataset_version,
        status="EVALUATED",
        artifact_path=artifact.relative_to(BACKEND_DIR).as_posix(),
        baseline_metrics=metrics["validation"]["deployed"],
        candidate_metrics=metrics,
        feature_names=list(train_features.columns),
        created_by_user_id=created_by.id
    )
    db.add(candidate)
    db.flush()
    return candidate


def _promotion_gate(candidate: ModelCandidate) -> tuple[bool, str | None]:
    baseline = candidate.baseline_metrics
    proposed = (candidate.candidate_metrics or {}).get(
        "validation",
        {}
    ).get("candidate", {})
    for metric in ("pr_auc", "recall"):
        baseline_value = baseline.get(metric)
        proposed_value = proposed.get(metric)
        if (
            not isinstance(baseline_value, (int, float))
            or not isinstance(proposed_value, (int, float))
        ):
            return False, f"Validation {metric} is unavailable."
        if proposed_value < baseline_value:
            return (
                False,
                f"Candidate validation {metric} is lower than the deployed model."
            )
    return True, None


def _write_manifest(version: str, artifact_path: str) -> None:
    MODEL_REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": version,
        "artifact_path": artifact_path,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    temporary_path = DEPLOYED_MODEL_MANIFEST.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8"
    )
    os.replace(temporary_path, DEPLOYED_MODEL_MANIFEST)


def promote_candidate(
    db: Session,
    candidate: ModelCandidate,
    administrator: User,
    reason: str
) -> ModelCandidate:
    if candidate.status != "EVALUATED":
        raise ApplicationError(
            409,
            "CANDIDATE_NOT_EVALUATED",
            "Only an evaluated model candidate may be promoted."
        )
    promotable, detail = _promotion_gate(candidate)
    if not promotable:
        raise ApplicationError(
            409,
            "CANDIDATE_VALIDATION_FAILED",
            detail or "Candidate did not pass validation."
        )
    candidate_path = (BACKEND_DIR / candidate.artifact_path).resolve()
    if not candidate_path.is_relative_to(CANDIDATE_DIR.resolve()):
        raise ApplicationError(
            409,
            "CANDIDATE_ARTIFACT_INVALID",
            "Candidate artifact is outside the managed candidate directory."
        )
    if not candidate_path.is_file():
        raise ApplicationError(
            404,
            "CANDIDATE_ARTIFACT_MISSING",
            "Candidate model artifact is missing."
        )
    candidate_model = joblib.load(candidate_path)
    model_feature_names = list(getattr(candidate_model, "feature_names_in_", []))
    if model_feature_names != candidate.feature_names:
        raise ApplicationError(
            409,
            "CANDIDATE_FEATURE_SCHEMA_MISMATCH",
            "Candidate artifact feature schema does not match its evaluation record."
        )

    current_model_path, current_version = get_deployed_model_details()
    if not current_model_path.is_file():
        raise ApplicationError(
            404,
            "DEPLOYED_MODEL_MISSING",
            "The deployed model artifact is unavailable; promotion is unsafe."
        )

    REGISTRY_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    previous_version = f"rollback-{candidate.id}"
    previous_path = REGISTRY_MODEL_DIR / f"{previous_version}.joblib"
    deployed_path = REGISTRY_MODEL_DIR / f"{candidate.id}.joblib"
    shutil.copy2(current_model_path, previous_path)
    shutil.copy2(candidate_path, deployed_path)
    previous_relative = previous_path.relative_to(BACKEND_DIR).as_posix()
    deployed_relative = deployed_path.relative_to(BACKEND_DIR).as_posix()
    previous_manifest = (
        DEPLOYED_MODEL_MANIFEST.read_text(encoding="utf-8")
        if DEPLOYED_MODEL_MANIFEST.exists() else None
    )
    _write_manifest(candidate.id, deployed_relative)
    candidate.previous_artifact_path = previous_relative
    candidate.status = "PROMOTED"
    candidate.approved_by_user_id = administrator.id
    candidate.promotion_reason = (
        f"{reason.strip()} (previous model: {current_version})"
    )
    db.add(AuditLog(
        actor_user_id=administrator.id,
        action="MODEL_CANDIDATE_PROMOTED",
        entity_type="ModelCandidate",
        entity_id=candidate.id,
        details={
            "dataset_version": candidate.dataset_version,
            "reason": reason.strip(),
            "metrics": candidate.candidate_metrics
        }
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        if previous_manifest is None:
            DEPLOYED_MODEL_MANIFEST.unlink(missing_ok=True)
        else:
            temporary_path = DEPLOYED_MODEL_MANIFEST.with_suffix(".rollback.tmp")
            temporary_path.write_text(previous_manifest, encoding="utf-8")
            os.replace(temporary_path, DEPLOYED_MODEL_MANIFEST)
        raise

    from app.services.transaction_ai_service import (
        _cached_ml_dl_integration
    )

    _cached_ml_dl_integration.cache_clear()
    db.refresh(candidate)
    return candidate


def rollback_latest_candidate(
    db: Session,
    administrator: User,
    reason: str
) -> ModelCandidate:
    candidate = db.query(ModelCandidate).filter(
        ModelCandidate.status == "PROMOTED",
        ModelCandidate.previous_artifact_path.is_not(None)
    ).order_by(
        ModelCandidate.updated_at.desc(),
        ModelCandidate.created_at.desc()
    ).first()
    if candidate is None:
        raise ApplicationError(
            409,
            "NO_MODEL_ROLLBACK_AVAILABLE",
            "No promoted candidate has a preserved previous model."
        )
    previous_path = (
        BACKEND_DIR / str(candidate.previous_artifact_path)
    ).resolve()
    if (
        not previous_path.is_relative_to(REGISTRY_MODEL_DIR.resolve())
        or not previous_path.is_file()
    ):
        raise ApplicationError(
            409,
            "ROLLBACK_ARTIFACT_MISSING",
            "The preserved rollback model is missing or outside the model registry."
        )
    previous_version = previous_path.stem
    previous_manifest = (
        DEPLOYED_MODEL_MANIFEST.read_text(encoding="utf-8")
        if DEPLOYED_MODEL_MANIFEST.exists() else None
    )
    _write_manifest(
        previous_version,
        previous_path.relative_to(BACKEND_DIR).as_posix()
    )
    candidate.status = "ROLLED_BACK"
    candidate.promotion_reason = (
        f"Rolled back by {administrator.username}: {reason.strip()}"
    )
    db.add(AuditLog(
        actor_user_id=administrator.id,
        action="MODEL_CANDIDATE_ROLLED_BACK",
        entity_type="ModelCandidate",
        entity_id=candidate.id,
        details={"reason": reason.strip()}
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        if previous_manifest is None:
            DEPLOYED_MODEL_MANIFEST.unlink(missing_ok=True)
        else:
            temporary_path = DEPLOYED_MODEL_MANIFEST.with_suffix(".rollback.tmp")
            temporary_path.write_text(previous_manifest, encoding="utf-8")
            os.replace(temporary_path, DEPLOYED_MODEL_MANIFEST)
        raise
    from app.services.transaction_ai_service import (
        _cached_ml_dl_integration
    )

    _cached_ml_dl_integration.cache_clear()
    db.refresh(candidate)
    return candidate


def candidate_response(candidate: ModelCandidate) -> dict[str, object]:
    promotable, reason = _promotion_gate(candidate)
    return {
        "id": candidate.id,
        "dataset_version": candidate.dataset_version,
        "status": candidate.status,
        "baseline_metrics": candidate.baseline_metrics,
        "candidate_metrics": candidate.candidate_metrics,
        "feature_names": candidate.feature_names,
        "created_at": candidate.created_at,
        "updated_at": candidate.updated_at,
        "promotable": candidate.status == "EVALUATED" and promotable,
        "promotion_block_reason": reason,
        "promotion_reason": candidate.promotion_reason
    }
