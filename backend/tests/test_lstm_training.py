
from _bootstrap import BACKEND_ROOT
from pathlib import Path
import numpy as np
import torch

from ai_engine.dl.train_lstm import train_lstm_autoencoder


def main():

    # Temporary test data to verify the training function.
    # We will replace this with actual PaySim sequences next.
    sequences = np.random.normal(
        size=(1000, 10, 5)
    ).astype(np.float32)

    model = train_lstm_autoencoder(
        sequences,
        epochs=5,
        batch_size=64
    )

    model_path = (
        BACKEND_ROOT / "saved_models"
        / "lstm_autoencoder.pth"
    )

    model_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    torch.save(
        model.state_dict(),
        model_path
    )

    print("\nModel saved at:", model_path)


if __name__ == "__main__":
    main()
