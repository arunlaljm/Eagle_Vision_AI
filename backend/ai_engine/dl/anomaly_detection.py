
import numpy as np
import torch


def calculate_reconstruction_errors(model, sequences, batch_size=256):

    device = next(model.parameters()).device

    model.eval()

    errors = []

    with torch.no_grad():

        for start in range(0, len(sequences), batch_size):

            batch = torch.tensor(
                sequences[start:start + batch_size],
                dtype=torch.float32,
                device=device
            )

            reconstructed = model(batch)

            # Mean squared error for each sequence
            batch_errors = torch.mean(
                (batch - reconstructed) ** 2,
                dim=(1, 2)
            )

            errors.extend(
                batch_errors.cpu().numpy()
            )

    return np.array(errors)


def calculate_anomaly_threshold(normal_errors, percentile=99):

    threshold = float(
        np.percentile(normal_errors, percentile)
    )

    print("\nAnomaly threshold:", threshold)

    return threshold


def detect_anomalies(errors, threshold):

    predictions = (errors > threshold).astype(int)

    print("\n--- ANOMALY DETECTION RESULTS ---")
    print("Total sequences:", len(errors))
    print("Anomalous sequences:", int(predictions.sum()))
    print("Normal sequences:", int((predictions == 0).sum()))

    return predictions
