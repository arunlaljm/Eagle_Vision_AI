
from _bootstrap import BACKEND_ROOT
from pathlib import Path
import numpy as np
import torch
import joblib

from ai_engine.dl.lstm_autoencoder import LSTMAutoencoder
from ai_engine.dl.anomaly_detection import (
    calculate_reconstruction_errors,
    calculate_anomaly_threshold,
    detect_anomalies
)


def main():

    base_path = BACKEND_ROOT

    model_path = (
        base_path / "saved_models" / "lstm_autoencoder_real.pth"
    )

    scaler_path = (
        base_path / "saved_models" / "lstm_scaler.pkl"
    )

    if not model_path.exists():
        raise FileNotFoundError(model_path)

    if not scaler_path.exists():
        raise FileNotFoundError(scaler_path)

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    model = LSTMAutoencoder(
        input_features=5,
        hidden_size=64,
        latent_size=32
    ).to(device)

    model.load_state_dict(
        torch.load(model_path, map_location=device)
    )

    scaler = joblib.load(scaler_path)

    print("Model loaded successfully!")
    print("Scaler loaded successfully!")

    # Temporary smoke test with sample sequences.
    # Real validation sequences will be connected in the next task.
    sample_sequences = np.random.normal(
        size=(100, 10, 5)
    ).astype(np.float32)

    errors = calculate_reconstruction_errors(
        model,
        sample_sequences
    )

    threshold = calculate_anomaly_threshold(
        errors,
        percentile=99
    )

    predictions = detect_anomalies(
        errors,
        threshold
    )

    print("\nSample anomaly scores:", errors[:5])
    print("Sample anomaly predictions:", predictions[:5])

    print("\nTask 7 smoke test completed!")


if __name__ == "__main__":
    main()
