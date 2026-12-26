
import _bootstrap
import numpy as np

from ai_engine.dl.predict_anomaly import (
    load_anomaly_detector,
    predict_sequence_anomaly
)


def main():

    model, threshold = load_anomaly_detector()

    # Temporary input to verify the prediction module.
    # This is already-scaled sample data, not a real transaction.
    sample_sequence = np.random.normal(
        size=(10, 5)
    ).astype(np.float32)

    result = predict_sequence_anomaly(
        model,
        threshold,
        sample_sequence
    )

    print("\n--- LSTM ANOMALY PREDICTION ---")
    print("Anomaly score:", result["anomaly_score"])
    print("Threshold:", result["threshold"])
    print("Anomaly detected:", result["is_anomaly"])
    print("Status:", result["status"])

    print("\nTask 9 completed!")


if __name__ == "__main__":
    main()
