
from _bootstrap import REPO_ROOT
from pathlib import Path

import pandas as pd

from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)

from ai_engine.ml.feature_pipeline import (
    prepare_training_data,
    prepare_live_transaction,
    get_feature_columns
)


DATA_PATH = REPO_ROOT / "datasets" / "raw" / "paysim.csv"


def main():

    # Load historical dataset
    df = load_dataset(DATA_PATH)

    # Clean dataset
    df = clean_dataset(df)

    # Prepare training data
    X, y = prepare_training_data(df)

    # Capture expected feature order
    feature_columns = get_feature_columns(X)

    print("\nTraining feature count:", len(feature_columns))

    # Create one sample transaction
    sample_transaction = df.iloc[[0]].drop(
        columns=["isFraud", "isFlaggedFraud"],
        errors="ignore"
    )

    # Prepare live transaction
    X_live = prepare_live_transaction(sample_transaction)

    # Verify same features and order
    assert X_live.columns.tolist() == feature_columns

    print("\nTraining feature shape:", X.shape)
    print("Live feature shape:", X_live.shape)

    print("\nFeature order matches!")
    print("\nFeature pipeline test completed!")


if __name__ == "__main__":
    main()
