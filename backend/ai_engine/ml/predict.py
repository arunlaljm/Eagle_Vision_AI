
import joblib
import json
import pandas as pd
from pathlib import Path

MODEL_DIR = (
    Path(__file__).resolve().parents[3]
    / "saved_models"
)
BACKEND_DIR = Path(__file__).resolve().parents[2]
MODEL_REGISTRY_DIR = BACKEND_DIR / "storage" / "model_registry"
DEPLOYED_MODEL_MANIFEST = MODEL_REGISTRY_DIR / "deployed_xgboost.json"


def get_deployed_model_details() -> tuple[Path, str]:
    if not DEPLOYED_MODEL_MANIFEST.exists():
        return MODEL_DIR / "xgboost_pipeline.pkl", "xgboost_pipeline.pkl"

    with DEPLOYED_MODEL_MANIFEST.open(encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    version = manifest.get("version")
    relative_path = manifest.get("artifact_path")
    if (
        not isinstance(version, str)
        or not version.strip()
        or not isinstance(relative_path, str)
        or not relative_path.strip()
    ):
        raise ValueError("The deployed XGBoost model manifest is invalid.")

    allowed_directory = (MODEL_REGISTRY_DIR / "models").resolve()
    model_path = (BACKEND_DIR / relative_path).resolve()
    if not model_path.is_relative_to(allowed_directory):
        raise ValueError("The deployed XGBoost model path is outside the registry.")
    return model_path, version


def get_deployed_model_version() -> str:
    return get_deployed_model_details()[1]


def load_trained_model(model_name="xgboost_pipeline.pkl"):
    """Load the previously trained model."""

    model_path = (
        get_deployed_model_details()[0]
        if model_name == "xgboost_pipeline.pkl"
        else MODEL_DIR / model_name
    )

    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")

    model = joblib.load(model_path)

    print("Model loaded successfully!")

    return model


def predict_transaction(model, transaction):
    """Predict fraud risk for one prepared transaction."""

    if isinstance(transaction, dict):
        transaction = pd.DataFrame([transaction])

    predictions = model.predict(transaction)
    probabilities = model.predict_proba(transaction)[:, 1]

    result = {
        "prediction": int(predictions[0]),
        "risk_score": float(probabilities[0]),
        "status": (
            "HIGH_RISK" if predictions[0] == 1
            else "LOW_RISK"
        )
    }

    return result
