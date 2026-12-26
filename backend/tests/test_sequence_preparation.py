
from _bootstrap import REPO_ROOT
from pathlib import Path

from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)

from ai_engine.ml.feature_engineering import create_features

from ai_engine.dl.sequence_preparation import (
    split_normal_transactions,
    scale_normal_transactions,
    create_account_sequences
)

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)


def main():

    print("Loading dataset...")

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    print("\nPreparing chronological splits...")

    train_df, val_df, test_df = split_normal_transactions(df)

    # Use a limited number of accounts initially
    # to avoid consuming too much RAM.
    account_limit = 1000
    sequence_length = 3

    account_counts = train_df["nameOrig"].value_counts()
    selected_accounts = account_counts[
        account_counts >= sequence_length
    ].head(account_limit).index

    train_df = train_df[
        train_df["nameOrig"].isin(selected_accounts)
    ].copy()

    print("\nScaling features...")

    train_scaled, val_scaled, test_scaled, scaler = (
        scale_normal_transactions(
            train_df,
            val_df,
            test_df
        )
    )

    # Generate sequences from the selected training accounts
    sequences = create_account_sequences(
        train_scaled,
        sequence_length=sequence_length
    )

    print("\n--- FINAL SEQUENCE OUTPUT ---")
    print("Training sequence shape:", sequences.shape)
    print("Sequence length:", sequences.shape[1])
    print("Number of features:", sequences.shape[2])

    print("\nDay 4 Task 3 completed!")


if __name__ == "__main__":
    main()
