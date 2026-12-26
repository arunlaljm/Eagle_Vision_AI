
import pandas as pd


def identify_suspicious_accounts(metrics_df):

    df = metrics_df.copy()

    # Calculate thresholds using accounts with actual activity
    active_in_degree = df.loc[df["in_degree"] > 0, "in_degree"]
    active_out_degree = df.loc[df["out_degree"] > 0, "out_degree"]

    active_incoming = df.loc[
        df["total_incoming_amount"] > 0,
        "total_incoming_amount"
    ]

    active_outgoing = df.loc[
        df["total_outgoing_amount"] > 0,
        "total_outgoing_amount"
    ]

    thresholds = {
        "in_degree": active_in_degree.quantile(0.99),
        "out_degree": active_out_degree.quantile(0.99),
        "incoming_amount": active_incoming.quantile(0.99),
        "outgoing_amount": active_outgoing.quantile(0.99)
    }

    # Identify unusual account behaviour
    df["high_in_degree"] = (
        df["in_degree"] >= thresholds["in_degree"]
    )

    df["high_out_degree"] = (
        df["out_degree"] >= thresholds["out_degree"]
    )

    df["high_incoming_amount"] = (
        df["total_incoming_amount"] >= thresholds["incoming_amount"]
    )

    df["high_outgoing_amount"] = (
        df["total_outgoing_amount"] >= thresholds["outgoing_amount"]
    )

    # Count unusual behaviour signals
    signal_columns = [
        "high_in_degree",
        "high_out_degree",
        "high_incoming_amount",
        "high_outgoing_amount"
    ]

    df["risk_signals"] = df[signal_columns].sum(axis=1)

    # Require at least two unusual signals
    suspicious_df = df[
        (df["risk_signals"] >= 2) &
        (df["incoming_transactions"] +
         df["outgoing_transactions"] >= 5)
    ].copy()

    suspicious_df = suspicious_df.sort_values(
        by="risk_signals",
        ascending=False
    )

    print("\nSuspicious account analysis completed!")

    print("Total accounts analyzed:", len(df))
    print("Potential suspicious accounts:", len(suspicious_df))

    print("\nThresholds:")
    for name, value in thresholds.items():
        print(f"{name}: {value:.2f}")

    return suspicious_df
