
import numpy as np
import pandas as pd


def create_account_sequences(
    df,
    sequence_length=10,
    account_column="nameOrig"
):
    """
    Create chronological transaction sequences
    separately for each sender account.
    """

    df = df.copy()

    df = df.sort_values(
        [account_column, "step"]
    )

    feature_columns = [
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "sender_balance_change",
        "amount_to_sender_balance"
    ]

    sequences = []

    for account_id, account_data in df.groupby(account_column):

        values = account_data[feature_columns].to_numpy(
            dtype=np.float32
        )

        if len(values) < sequence_length:
            continue

        for i in range(len(values) - sequence_length + 1):
            sequence = values[i:i + sequence_length]
            sequences.append(sequence)

    if not sequences:
        raise ValueError(
            "No sequences created. Check account history and sequence length."
        )

    sequences = np.array(sequences, dtype=np.float32)

    print("Sequence preparation completed!")
    print("Number of sequences:", len(sequences))
    print("Sequence shape:", sequences.shape)

    return sequences

from sklearn.preprocessing import StandardScaler


def split_normal_transactions(df):
    """Create chronological train, validation and test splits."""

    df = df.sort_values("step").copy()

    unique_steps = sorted(df["step"].unique())

    train_end = int(len(unique_steps) * 0.70)
    val_end = int(len(unique_steps) * 0.85)

    train_steps = unique_steps[:train_end]
    val_steps = unique_steps[train_end:val_end]
    test_steps = unique_steps[val_end:]

    train_df = df[df["step"].isin(train_steps)].copy()
    val_df = df[df["step"].isin(val_steps)].copy()
    test_df = df[df["step"].isin(test_steps)].copy()

    # Train the autoencoder using normal transactions only
    train_normal = train_df[train_df["isFraud"] == 0].copy()

    # Keep both normal and fraud transactions for evaluation
    print("\n--- SEQUENCE DATA SPLIT ---")
    print("Training normal transactions:", len(train_normal))
    print("Validation transactions:", len(val_df))
    print("Testing transactions:", len(test_df))

    return train_normal, val_df, test_df


def scale_normal_transactions(train_df, val_df, test_df):

    feature_columns = [
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "sender_balance_change",
        "amount_to_sender_balance"
    ]

    scaler = StandardScaler()

    # Fit only on normal training data
    train_scaled = train_df.copy()
    val_scaled = val_df.copy()
    test_scaled = test_df.copy()

    train_scaled[feature_columns] = scaler.fit_transform(
        train_df[feature_columns]
    )

    val_scaled[feature_columns] = scaler.transform(
        val_df[feature_columns]
    )

    test_scaled[feature_columns] = scaler.transform(
        test_df[feature_columns]
    )

    print("\nFeature scaling completed!")

    return train_scaled, val_scaled, test_scaled, scaler


def create_labeled_account_sequences(
    df,
    sequence_length=10,
    account_column="nameOrig",
    label_column="isFraud"
):
    """Create account-wise sequences and their sequence-level labels."""

    feature_columns = [
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "sender_balance_change",
        "amount_to_sender_balance"
    ]

    df = df.sort_values(
        [account_column, "step"]
    ).copy()

    sequences = []
    labels = []

    for account_id, account_data in df.groupby(account_column):

        values = account_data[feature_columns].to_numpy(
            dtype=np.float32
        )

        account_labels = account_data[label_column].to_numpy(
            dtype=np.int64
        )

        if len(values) < sequence_length:
            continue

        for i in range(len(values) - sequence_length + 1):

            sequences.append(
                values[i:i + sequence_length]
            )

            # A sequence is labelled fraud if any transaction
            # inside that sequence has a fraud label.
            labels.append(
                int(account_labels[i:i + sequence_length].max())
            )

    if not sequences:
        raise ValueError("No labelled sequences could be created.")

    return (
        np.asarray(sequences, dtype=np.float32),
        np.asarray(labels, dtype=np.int64)
    )
