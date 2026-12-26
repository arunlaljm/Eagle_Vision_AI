
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path
from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset,
    build_preprocessor,
    fit_preprocessor,
    transform_features,
    save_preprocessor
)

from ai_engine.ml.feature_pipeline import (
    prepare_training_data,
    prepare_live_transaction
)

from ai_engine.ml.dataset_split import (
    split_dataset,
    display_split_summary
)


DATA_PATH = REPO_ROOT / "datasets" / "raw" / "paysim.csv"


def main():

    print("\n========== DAY 2 INTEGRATION TEST ==========")

    # TEST 1: Load and clean dataset
    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)

    assert not df.empty, "Dataset is empty!"
    assert "isFraud" in df.columns, "Target column missing!"

    print("\nTEST 1 PASSED: Dataset loading and cleaning")

    # TEST 2: Feature engineering
    X, y = prepare_training_data(df)

    assert len(X) == len(y), "Feature and target row counts differ!"
    assert "isFraud" not in X.columns
    assert "isFlaggedFraud" not in X.columns

    print("\nTEST 2 PASSED: Feature engineering and target separation")

    # TEST 3: Chronological splitting
    (
        X_train, X_val, X_test,
        y_train, y_val, y_test
    ) = split_dataset(X, y)

    display_split_summary(
        X_train, X_val, X_test,
        y_train, y_val, y_test
    )

    assert len(X_train) > 0
    assert len(X_val) > 0
    assert len(X_test) > 0

    assert X_train["step"].max() < X_val["step"].min()
    assert X_val["step"].max() < X_test["step"].min()

    print("\nTEST 3 PASSED: Chronological dataset splitting")

    # TEST 4: Fit and transform preprocessing
    preprocessor = build_preprocessor(X_train)

    X_train_processed = fit_preprocessor(
        preprocessor, X_train
    )

    X_val_processed = transform_features(
        preprocessor, X_val
    )

    X_test_processed = transform_features(
        preprocessor, X_test
    )

    assert X_train_processed.shape[0] == len(X_train)
    assert X_val_processed.shape[0] == len(X_val)
    assert X_test_processed.shape[0] == len(X_test)

    save_preprocessor(
        preprocessor,
        BACKEND_ROOT / "saved_models" / "preprocessing" / "preprocessor.pkl"
    )

    print("\nTEST 4 PASSED: Preprocessing and transformation")

    # TEST 5: Historical vs live feature compatibility
    sample_transaction = df.iloc[[0]].drop(
        columns=["isFraud", "isFlaggedFraud"],
        errors="ignore"
    )

    X_live = prepare_live_transaction(sample_transaction)

    assert X_live.columns.tolist() == X_train.columns.tolist(), (
        "Live and training feature columns do not match!"
    )

    X_live_processed = transform_features(
        preprocessor, X_live
    )

    assert X_live_processed.shape[1] == X_train_processed.shape[1]

    print("\nTEST 5 PASSED: Live feature compatibility")

    print("\n========== ALL DAY 2 TESTS PASSED ==========")

    print("Training shape:", X_train_processed.shape)
    print("Validation shape:", X_val_processed.shape)
    print("Testing shape:", X_test_processed.shape)
    print("Live transaction shape:", X_live_processed.shape)


if __name__ == "__main__":
    main()

