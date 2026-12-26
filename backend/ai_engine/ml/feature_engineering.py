
import numpy as np


def calculate_balance_changes(df):
    """Calculate sender and receiver balance changes."""

    df = df.copy()

    df["sender_balance_change"] = (
        df["oldbalanceOrg"] - df["newbalanceOrig"]
    )

    df["receiver_balance_change"] = (
        df["newbalanceDest"] - df["oldbalanceDest"]
    )

    return df


def calculate_amount_ratios(df):
    """Calculate transaction amount relative to account balances."""

    df = df.copy()

    # Avoid division by zero
    df["amount_to_sender_balance"] = np.where(
        df["oldbalanceOrg"] > 0,
        df["amount"] / df["oldbalanceOrg"],
        np.nan
    )

    df["amount_to_receiver_balance"] = np.where(
        df["oldbalanceDest"] > 0,
        df["amount"] / df["oldbalanceDest"],
        np.nan
    )

    return df


def calculate_balance_errors(df):
    """Calculate balance reconciliation differences."""

    df = df.copy()

    df["sender_balance_error"] = (
        df["oldbalanceOrg"]
        - df["amount"]
        - df["newbalanceOrig"]
    )

    df["receiver_balance_error"] = (
        df["oldbalanceDest"]
        + df["amount"]
        - df["newbalanceDest"]
    )

    return df


def create_features(df):
    """Execute all feature engineering functions."""

    df = calculate_balance_changes(df)

    df = calculate_amount_ratios(df)

    df = calculate_balance_errors(df)

    print("Feature engineering completed!")

    return df


def prepare_features(df):
    """Separate input features and target label."""

    target = df["isFraud"].copy()

    excluded_columns = [
        "isFraud",
        "isFlaggedFraud",
        "nameOrig",
        "nameDest"
    ]

    X = df.drop(
        columns=excluded_columns,
        errors="ignore"
    )

    print("\nFeature preparation completed!")

    print("Input features:")
    print(X.columns.tolist())

    print("\nTarget: isFraud")

    return X, target
