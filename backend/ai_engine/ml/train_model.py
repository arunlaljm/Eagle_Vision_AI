
import joblib
import os
from xgboost import XGBClassifier
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression

from ai_engine.ml.preprocessing import build_preprocessor


def train_logistic_regression(X_train, y_train):
    """Train the Logistic Regression baseline model."""

    preprocessor = build_preprocessor(X_train)

    model = Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", LogisticRegression(
            class_weight="balanced",
            max_iter=300,
            solver="lbfgs",
            random_state=42
        ))
    ])

    print("\nTraining Logistic Regression...")

    model.fit(X_train, y_train)

    print("Logistic Regression training completed!")

    return model


def evaluate_baseline(model, X_val, y_val):
    """Check baseline performance on validation data."""

    predictions = model.predict(X_val)
    probabilities = model.predict_proba(X_val)[:, 1]

    print("\n--- LOGISTIC REGRESSION BASELINE ---")

    print("Validation predictions:", len(predictions))
    print("Predicted fraud transactions:", predictions.sum())
    print("Actual fraud transactions:", y_val.sum())

    return predictions, probabilities


def save_model(model, file_path):
    """Save the complete preprocessing and model pipeline."""

    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    joblib.dump(model, file_path)

    print("\nModel saved successfully!")
    print("Location:", file_path)


def train_xgboost(X_train, y_train):

    preprocessor = build_preprocessor(X_train)

    model = Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", XGBClassifier(
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            objective="binary:logistic",
            eval_metric="aucpr",
            tree_method="hist",
            n_jobs=-1,
            random_state=42
        ))
    ])

    print("\nTraining XGBoost model...")

    model.fit(X_train, y_train)

    print("XGBoost training completed!")

    return model


def evaluate_xgboost(model, X_val, y_val):

    predictions = model.predict(X_val)
    probabilities = model.predict_proba(X_val)[:, 1]

    print("\n--- XGBOOST RESULTS ---")
    print("Validation transactions:", len(predictions))
    print("Predicted fraud:", int(predictions.sum()))
    print("Actual fraud:", int(y_val.sum()))

    return predictions, probabilities
