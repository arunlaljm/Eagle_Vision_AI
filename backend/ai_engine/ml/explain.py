
import shap
import numpy as np
import pandas as pd


def explain_xgboost(model, X_sample, max_samples=1000):

    # Extract preprocessing and trained XGBoost model
    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]

    # Transform original features
    X_processed = preprocessor.transform(X_sample)

    # Get encoded feature names
    feature_names = preprocessor.get_feature_names_out()

    # Convert sparse matrix if necessary
    if hasattr(X_processed, "toarray"):
        X_processed = X_processed.toarray()

    # Limit data for explanation
    X_processed = X_processed[:max_samples]

    X_explain = pd.DataFrame(
        X_processed,
        columns=feature_names
    )

    # SHAP explainer
    explainer = shap.TreeExplainer(classifier)

    shap_values = explainer.shap_values(X_explain)

    print("\nSHAP explanation completed!")

    return explainer, shap_values, X_explain


def display_feature_importance(shap_values, X_explain):

    importance = np.abs(shap_values).mean(axis=0)

    importance_df = pd.DataFrame({
        "feature": X_explain.columns,
        "importance": importance
    })

    importance_df = importance_df.sort_values(
        by="importance",
        ascending=False
    )

    print("\n--- TOP 15 IMPORTANT FEATURES ---")
    print(importance_df.head(15).to_string(index=False))

    return importance_df
