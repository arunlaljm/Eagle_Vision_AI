
import joblib
import numpy as np

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    average_precision_score,
    confusion_matrix,
    classification_report
)


def evaluate_model(model, X, y, model_name="Model"):

    predictions = model.predict(X)
    probabilities = model.predict_proba(X)[:, 1]

    print(f"\n========== {model_name} EVALUATION ==========")

    print("Accuracy:", accuracy_score(y, predictions))
    print("Precision:", precision_score(
        y, predictions, zero_division=0
    ))
    print("Recall:", recall_score(
        y, predictions, zero_division=0
    ))
    print("F1 Score:", f1_score(
        y, predictions, zero_division=0
    ))
    print("PR-AUC (Average Precision):",
          average_precision_score(y, probabilities))

    print("\nConfusion Matrix:")
    print(confusion_matrix(y, predictions))

    print("\nClassification Report:")
    print(classification_report(
        y, predictions, zero_division=0
    ))

    return {
        "accuracy": accuracy_score(y, predictions),
        "precision": precision_score(y, predictions, zero_division=0),
        "recall": recall_score(y, predictions, zero_division=0),
        "f1_score": f1_score(y, predictions, zero_division=0),
        "pr_auc": average_precision_score(y, probabilities)
    }
