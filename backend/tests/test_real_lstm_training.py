
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path
import numpy as np
import torch

from sklearn.preprocessing import StandardScaler

from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)

from ai_engine.ml.feature_engineering import create_features

from ai_engine.dl.sequence_preparation import (
    split_normal_transactions,
    create_account_sequences
)

from ai_engine.dl.train_lstm import train_lstm_autoencoder


DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

FEATURE_COLUMNS = [
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "sender_balance_change",
    "amount_to_sender_balance"
]


def main():

    print("Loading PaySim dataset...")

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    # Chronological split
    train_df, val_df, test_df = split_normal_transactions(df)

    # Start with a manageable subset of accounts
    sequence_length = 3
    account_counts = train_df["nameOrig"].value_counts()
    selected_accounts = account_counts[
        account_counts >= sequence_length
    ].head(1000).index

    train_df = train_df[
        train_df["nameOrig"].isin(selected_accounts)
    ].copy()

    # Handle invalid numeric values
    train_df[FEATURE_COLUMNS] = (
        train_df[FEATURE_COLUMNS]
        .replace([np.inf, -np.inf], np.nan)
        .fillna(0)
    )

    # Fit scaler only on normal training transactions
    scaler = StandardScaler()

    train_df[FEATURE_COLUMNS] = scaler.fit_transform(
        train_df[FEATURE_COLUMNS]
    )

    print("\nCreating normal transaction sequences...")

    sequences = create_account_sequences(
        train_df,
        sequence_length=sequence_length
    )

    print("Training data shape:", sequences.shape)

    # Train actual model
    print("\nStarting actual LSTM training...")

    model = train_lstm_autoencoder(
        sequences,
        epochs=20,
        batch_size=256,
        learning_rate=0.001
    )

    # Save model and scaler
    save_dir = (
        BACKEND_ROOT / "saved_models"
    )

    save_dir.mkdir(parents=True, exist_ok=True)

    model_path = save_dir / "lstm_autoencoder_real.pth"
    scaler_path = save_dir / "lstm_scaler.pkl"

    torch.save(model.state_dict(), model_path)

    import joblib
    joblib.dump(scaler, scaler_path)

    print("\nActual LSTM model saved:", model_path)
    print("Scaler saved:", scaler_path)

    print("\nDay 4 Task 6 completed!")


if __name__ == "__main__":
    main()
