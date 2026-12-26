
from ai_engine.ml.feature_engineering import (
    create_features,
    prepare_features
)


def prepare_training_data(df):
    """
    Prepare historical dataset for model training.
    """

    df = create_features(df)

    X, y = prepare_features(df)

    print("Training features prepared!")

    return X, y


def prepare_live_transaction(transaction_df):
    """
    Prepare a new transaction for model prediction.

    Input must contain the same raw columns
    expected by the training feature pipeline.
    """

    transaction_df = create_features(transaction_df)

    X_live = transaction_df.drop(
        columns=[
            "isFraud",
            "isFlaggedFraud",
            "nameOrig",
            "nameDest"
        ],
        errors="ignore"
    )

    print("Live transaction features prepared!")

    return X_live


def get_feature_columns(X):
    """
    Return feature column names and their order.
    """

    return X.columns.tolist()
