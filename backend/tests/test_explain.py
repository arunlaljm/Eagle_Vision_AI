
from _bootstrap import REPO_ROOT
from pathlib import Path
import joblib

from ai_engine.ml.preprocessing import load_dataset, clean_dataset
from ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)
from ai_engine.ml.dataset_split import split_dataset
from ai_engine.ml.explain import (
    explain_xgboost,
    display_feature_importance
)

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

MODEL_PATH = (
    REPO_ROOT
    / "saved_models"
    / "xgboost_pipeline.pkl"
)


def main():

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    X, y = prepare_features(df)

    X_train, X_val, X_test, y_train, y_val, y_test = (
        split_dataset(X, y)
    )

    model = joblib.load(MODEL_PATH)

    # Explain a manageable validation sample
    X_sample = X_val.sample(
        n=min(500, len(X_val)),
        random_state=42
    )

    explainer, shap_values, X_explain = explain_xgboost(
        model,
        X_sample
    )

    importance_df = display_feature_importance(
        shap_values,
        X_explain
    )

    print("\nDay 3 Task 5 completed!")


if __name__ == "__main__":
    main()
