
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path

from ai_engine.ml.preprocessing import load_dataset, clean_dataset
from ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)
from ai_engine.ml.dataset_split import split_dataset
from ai_engine.ml.train_model import (
    train_xgboost,
    evaluate_xgboost,
    save_model
)

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)


def main():

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    X, y = prepare_features(df)

    (
        X_train, X_val, X_test,
        y_train, y_val, y_test
    ) = split_dataset(X, y)

    model = train_xgboost(X_train, y_train)

    predictions, probabilities = evaluate_xgboost(
        model, X_val, y_val
    )

    save_model(
        model,
        BACKEND_ROOT / "saved_models" / "xgboost_pipeline.pkl"
    )

    print("\nDay 3 Task 3 completed!")


if __name__ == "__main__":
    main()
