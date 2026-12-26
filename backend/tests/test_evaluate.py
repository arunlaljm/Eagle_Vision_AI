
from _bootstrap import REPO_ROOT
from pathlib import Path
import joblib

from ai_engine.ml.preprocessing import load_dataset, clean_dataset
from ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)
from ai_engine.ml.dataset_split import split_dataset
from ai_engine.ml.evaluate import evaluate_model


DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

MODEL_DIR = REPO_ROOT / "saved_models"


def main():

    # Load and prepare dataset
    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    X, y = prepare_features(df)

    # Same chronological split used during training
    X_train, X_val, X_test, y_train, y_val, y_test = (
        split_dataset(X, y)
    )

    # Load trained models
    logistic_model = joblib.load(
        MODEL_DIR / "logistic_regression_pipeline.pkl"
    )

    xgboost_model = joblib.load(
        MODEL_DIR / "xgboost_pipeline.pkl"
    )

    # Evaluate both on identical validation data
    logistic_results = evaluate_model(
        logistic_model,
        X_val,
        y_val,
        "Logistic Regression"
    )

    xgboost_results = evaluate_model(
        xgboost_model,
        X_val,
        y_val,
        "XGBoost"
    )

    print("\n========== MODEL COMPARISON ==========")

    for metric in logistic_results:
        print(
            f"{metric}: "
            f"Logistic Regression = {logistic_results[metric]:.4f}, "
            f"XGBoost = {xgboost_results[metric]:.4f}"
        )

    print("\nDay 3 Task 4 completed!")


if __name__ == "__main__":
    main()
