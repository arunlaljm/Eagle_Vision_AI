import pandas as pd


def calculate_graph_risk_score(
    metrics_df,
    suspicious_df,
    rapid_flow_df=None,
    cycles_df=None
):
    """
    Calculate account-level graph risk scores.

    This is a heuristic graph risk score,
    not a probability of fraud.
    """

    if metrics_df is None or metrics_df.empty:
        return pd.DataFrame(
            columns=["account", "graph_risk_score", "graph_risk_level"]
        )

    results = metrics_df.copy()
    results["graph_risk_score"] = 0

    # 1. Suspicious account signals
    if suspicious_df is not None and not suspicious_df.empty:
        if "account" in suspicious_df.columns:
            suspicious_accounts = set(
                suspicious_df["account"].dropna().unique()
            )
            results.loc[
                results["account"].isin(suspicious_accounts),
                "graph_risk_score"
            ] += 40

    # 2. Rapid money-flow signals
    if rapid_flow_df is not None and not rapid_flow_df.empty:
        rapid_accounts = set()

        for column in ["intermediary_account", "account"]:
            if column in rapid_flow_df.columns:
                rapid_accounts.update(
                    rapid_flow_df[column].dropna().unique()
                )

        results.loc[
            results["account"].isin(rapid_accounts),
            "graph_risk_score"
        ] += 30

    # 3. Transaction cycle signals
    if cycles_df is not None and not cycles_df.empty:
        cycle_accounts = set()

        for column in ["cycle_accounts", "accounts", "cycle"]:
            if column not in cycles_df.columns:
                continue

            for value in cycles_df[column].dropna():
                if isinstance(value, (list, tuple, set)):
                    cycle_accounts.update(value)
                elif isinstance(value, str):
                    cycle_accounts.update(
                        account.strip()
                        for account in value.replace(" -> ", " ")
                        .replace(",", " ")
                        .split()
                    )

        results.loc[
            results["account"].isin(cycle_accounts),
            "graph_risk_score"
        ] += 20

    results["graph_risk_score"] = (
        results["graph_risk_score"].clip(0, 100)
    )

    results["graph_risk_level"] = pd.cut(
        results["graph_risk_score"],
        bins=[-1, 29, 59, 100],
        labels=["LOW", "MEDIUM", "HIGH"]
    )

    print("\nGraph risk scoring completed!")
    print("Accounts analyzed:", len(results))
    print("\nRisk distribution:")
    print(results["graph_risk_level"].value_counts())

    return results
