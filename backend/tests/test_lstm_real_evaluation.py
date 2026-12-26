
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path

import joblib
import numpy as np
import torch

from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score
)

from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)
from ai_engine.ml.feature_engineering import create_features
from ai_engine.dl.sequence_preparation import (
    split_normal_transactions,
    create_labeled_account_sequences
)
from ai_engine.dl.lstm_autoencoder import LSTMAutoencoder
from ai_engine.dl.anomaly_detection import (
    calculate_reconstruction_errors,
    calculate_anomaly_threshold,
    detect_anomalies
)


BASE_PATH = BACKEND_ROOT

DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)

MODEL_PATH = (
    BASE_PATH / "saved_models" / "lstm_autoencoder_real.pth"
)

SCALER_PATH = (
    BASE_PATH / "saved_models" / "lstm_scaler.pkl"
)

FEATURE_COLUMNS = [
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "sender_balance_change",
    "amount_to_sender_balance"
]


def prepare_sequences(df, scaler):

    df = df.copy()

    df[FEATURE_COLUMNS] = (
        df[FEATURE_COLUMNS]
        .replace([np.inf, -np.inf], np.nan)
        .fillna(0)
    )

    df[FEATURE_COLUMNS] = scaler.transform(
        df[FEATURE_COLUMNS]
    )

    return create_labeled_account_sequences(
        df,
        sequence_length=1
    )


def main():

    print("Loading PaySim dataset...")

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)
    df = create_features(df)

    _, val_df, test_df = split_normal_transactions(df)

    print("\nLoading trained model and scaler...")

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    model = LSTMAutoencoder(
        input_features=5,
        hidden_size=64,
        latent_size=32
    ).to(device)

    model.load_state_dict(
        torch.load(MODEL_PATH, map_location=device)
    )

    model.eval()

    scaler = joblib.load(SCALER_PATH)

    print("Model and scaler loaded!")

    # Prepare validation sequences
    val_sequences, val_labels = prepare_sequences(
        val_df, scaler
    )

    # Derive threshold using normal validation sequences only
    normal_val_sequences = val_sequences[val_labels == 0]

    if len(normal_val_sequences) == 0:
        raise ValueError("No normal validation sequences available.")

    normal_val_errors = calculate_reconstruction_errors(
        model, normal_val_sequences
    )

    threshold = calculate_anomaly_threshold(
        normal_val_errors,
        percentile=99
    )
    import json

    threshold_path = (
    BASE_PATH / "saved_models" / "lstm_threshold.json"
    )

    with open(threshold_path, "w") as file:
        json.dump(
        {"threshold": threshold},
        file,
        indent=4
        )

    print("Anomaly threshold saved:", threshold_path)

    # Prepare untouched test sequences
    test_sequences, test_labels = prepare_sequences(
        test_df, scaler
    )

    test_errors = calculate_reconstruction_errors(
        model, test_sequences
    )

    predictions = detect_anomalies(
        test_errors, threshold
    )

    print("\n--- LSTM TEST EVALUATION ---")

    print("Test sequences:", len(test_labels))
    print("Known fraud sequences:", int(test_labels.sum()))
    print("Predicted anomalous sequences:", int(predictions.sum()))

    print("\nPrecision:", precision_score(
        test_labels, predictions, zero_division=0
    ))

    print("Recall:", recall_score(
        test_labels, predictions, zero_division=0
    ))

    print("F1-score:", f1_score(
        test_labels, predictions, zero_division=0
    ))

    tn, fp, fn, tp = confusion_matrix(
        test_labels, predictions, labels=[0, 1]
    ).ravel()

    false_positive_rate = (
        fp / (fp + tn) if (fp + tn) else 0.0
    )

    print("False Positive Rate:", false_positive_rate)

    print("\nClassification Report:")
    print(classification_report(
        test_labels,
        predictions,
        zero_division=0
    ))

    print("\nConfusion Matrix:")
    print([[tn, fp], [fn, tp]])

    print("\nDay 4 Task 8 evaluation completed!")


if __name__ == "__main__":
    main()

