
import pandas as pd


def detect_rapid_money_flow(
    df,
    max_step_difference=1,
    min_amount_ratio=0.70
):
    required_columns = [
        "nameOrig",
        "nameDest",
        "amount",
        "step"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    transactions = df[required_columns].dropna().copy()

    transactions["amount"] = pd.to_numeric(
        transactions["amount"], errors="coerce"
    )

    transactions["step"] = pd.to_numeric(
        transactions["step"], errors="coerce"
    )

    transactions = transactions.dropna(
        subset=["amount", "step"]
    )

    transactions = transactions[
        transactions["amount"] > 0
    ].copy()

    transactions = transactions.sort_values("step")

    results = []

    # Group transactions by the receiving account
    for account, incoming in transactions.groupby("nameDest"):

        # Transactions where this account sends money
        outgoing = transactions[
            transactions["nameOrig"] == account
        ]

        if outgoing.empty:
            continue

        for incoming_tx in incoming.itertuples(index=False):

            # Find outgoing transactions occurring shortly
            # after the incoming transaction
            candidates = outgoing[
                (outgoing["step"] >= incoming_tx.step) &
                (
                    outgoing["step"] <=
                    incoming_tx.step + max_step_difference
                )
            ]

            for outgoing_tx in candidates.itertuples(index=False):

                amount_ratio = (
                    outgoing_tx.amount / incoming_tx.amount
                )

                if amount_ratio >= min_amount_ratio:

                    results.append({
                        "intermediary_account": account,
                        "source_account": incoming_tx.nameOrig,
                        "destination_account": outgoing_tx.nameDest,
                        "incoming_amount": incoming_tx.amount,
                        "outgoing_amount": outgoing_tx.amount,
                        "incoming_step": incoming_tx.step,
                        "outgoing_step": outgoing_tx.step,
                        "step_difference": (
                            outgoing_tx.step - incoming_tx.step
                        ),
                        "amount_ratio": amount_ratio
                    })

    results_df = pd.DataFrame(results)

    print("\nRapid money flow analysis completed!")
    print("Potential rapid forwarding patterns:", len(results_df))

    return results_df


def detect_rapid_money_flows(
    df,
    max_step_difference=1,
    min_amount_ratio=0.70
):
    return detect_rapid_money_flow(
        df,
        max_step_difference=max_step_difference,
        min_amount_ratio=min_amount_ratio
    )
