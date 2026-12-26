
from _bootstrap import REPO_ROOT
from pathlib import Path

from ai_engine.ml.preprocessing import load_dataset, clean_dataset
from ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)
from ai_engine.ml.dataset_split import split_dataset
from ai_engine.ml.predict import (
    load_trained_model,
    predict_transaction
)

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)


def main():
    # Load and prepare dataset
    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    X, y = prepare_features(df)

    # Recreate the same chronological split
    X_train, X_val, X_test, y_train, y_val, y_test = (
        split_dataset(X, y)
    )

    # Load saved model (no retraining)
    model = load_trained_model()

    # Predict one validation transaction
    sample = X_val.iloc[[0]]

    result = predict_transaction(model, sample)

    print("\n--- TRANSACTION PREDICTION ---")
    print("Prediction:", result["prediction"])
    print("Risk score:", result["risk_score"])
    print("Status:", result["status"])

    print("\nDay 3 Task 6 completed!")


if __name__ == "__main__":
    main()
