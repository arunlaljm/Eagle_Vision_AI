
import json
from pathlib import Path

import numpy as np
import torch

from ai_engine.dl.lstm_autoencoder import LSTMAutoencoder
from ai_engine.dl.anomaly_detection import (
    calculate_reconstruction_errors
)


MODEL_DIR = (
    Path(__file__).resolve().parents[2]
    / "saved_models"
)


def load_anomaly_detector():

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    model = LSTMAutoencoder(
        input_features=5,
        hidden_size=64,
        latent_size=32
    ).to(device)

    model_path = MODEL_DIR / "lstm_autoencoder_real.pth"

    model.load_state_dict(
        torch.load(model_path, map_location=device)
    )

    model.eval()

    with open(MODEL_DIR / "lstm_threshold.json") as file:
        threshold = json.load(file)["threshold"]

    return model, threshold


def predict_sequence_anomaly(model, threshold, sequence):

    sequence = np.asarray(
        sequence,
        dtype=np.float32
    )

    if sequence.shape != (10, 5):
        raise ValueError(
            "Expected one scaled sequence with shape (10, 5)."
        )

    errors = calculate_reconstruction_errors(
        model,
        sequence[np.newaxis, :, :]
    )

    error = float(errors[0])

    return {
        "anomaly_score": error,
        "threshold": float(threshold),
        "is_anomaly": bool(error > threshold),
        "status": (
            "ANOMALY_DETECTED"
            if error > threshold
            else "NORMAL_PATTERN"
        )
    }
