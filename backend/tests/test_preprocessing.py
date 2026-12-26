
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from backend.ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)

from backend.ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)

from backend.ai_engine.ml.dataset_split import (
    split_dataset,
    display_split_summary
)

from backend.ai_engine.ml.preprocessing import (
    build_preprocessor,
    fit_preprocessor,
    transform_features,
    save_preprocessor
)
DATA_PATH = REPO_ROOT / "datasets" / "raw" / "paysim.csv"


def main():

    # Step 1: Load dataset
    df = load_dataset(DATA_PATH)

    # Step 2: Clean dataset
    df = clean_dataset(df)

    # Step 3: Create new features
    df = create_features(df)

    # Step 4: Separate input and target
    X, y = prepare_features(df)

    print("\nFinal feature shape:", X.shape)
    print("Target shape:", y.shape)

    print("\nSample engineered features:")
    print(X.head())

    # Step 5: Split dataset
    X_train, X_val, X_test, y_train, y_val, y_test = split_dataset(X, y)

        # Step 6: Display split information
    display_split_summary(
            X_train, X_val, X_test,
            y_train, y_val, y_test
        )
# Step 7: Build preprocessing pipeline
    preprocessor = build_preprocessor(X_train)

    # Step 8: Fit using training data only
    X_train_processed = fit_preprocessor(
        preprocessor,
        X_train
    )

    # Step 9: Transform validation data
    X_val_processed = transform_features(
        preprocessor,
        X_val
    )

    # Step 10: Transform testing data
    X_test_processed = transform_features(
        preprocessor,
        X_test
    )

    # Step 11: Save fitted pipeline
    save_preprocessor(
        preprocessor,
        BACKEND_ROOT / "saved_models" / "preprocessing" / "preprocessor.pkl"
    )

    print("\nProcessed dataset shapes:")
    print("Training:", X_train_processed.shape)
    print("Validation:", X_val_processed.shape)
    print("Testing:", X_test_processed.shape)



if __name__ == "__main__":
    main()
