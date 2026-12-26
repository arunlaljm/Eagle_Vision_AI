
from _bootstrap import BACKEND_ROOT, REPO_ROOT
from pathlib import Path

from ai_engine.ml.preprocessing import (
    load_dataset,
    clean_dataset
)

from ai_engine.graph.graph_builder import (
    build_transaction_graph
)
from ai_engine.graph.graph_metrics import calculate_account_metrics
from ai_engine.graph.suspicious_accounts import (
    identify_suspicious_accounts
)


DATA_PATH = (
    REPO_ROOT
    / "datasets"
    / "raw"
    / "paysim.csv"
)


def main():

    print("Loading PaySim dataset...")

    df = load_dataset(DATA_PATH)
    df = clean_dataset(df)

    # Start with 100,000 rows to control memory usage
    sample_df = df.head(100_000).copy()

    print("\nBuilding transaction network...")

    graph = build_transaction_graph(sample_df)

    print("\n--- GRAPH SUMMARY ---")

    print("Accounts:", graph.number_of_nodes())
    print("Connections:", graph.number_of_edges())

    print("\nSample accounts:")

    print(list(graph.nodes())[:10])

    print("\nSample connections:")

    print(list(graph.edges(data=True))[:5])

    assert graph.number_of_nodes() > 0

    print("\nDay 5 Task 1 completed!")

    # Calculate account-level graph metrics
    metrics_df = calculate_account_metrics(graph)

    # Display most connected accounts
    print("\nTop 10 Highly Connected Accounts:")
    print(
        metrics_df.sort_values(
            by="total_connections",
            ascending=False
        ).head(10).to_string(index=False)
    )

    # Display accounts with highest incoming amounts
    print("\nTop 10 Accounts by Incoming Amount:")
    print(
        metrics_df.sort_values(
            by="total_incoming_amount",
            ascending=False
        ).head(10).to_string(index=False)
    )

    # Save metrics
    output_path = BACKEND_ROOT / "saved_models" / "graph_account_metrics.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_df.to_csv(output_path, index=False)

    print("\nGraph metrics saved successfully!")

    # Identify suspicious account candidates
    suspicious_df = identify_suspicious_accounts(metrics_df)

    print("\nTop 20 Suspicious Account Candidates:")

    print(
        suspicious_df[
            [
                "account",
                "in_degree",
                "out_degree",
                "total_incoming_amount",
                "total_outgoing_amount",
                "risk_signals"
            ]
        ].head(20).to_string(index=False)
    )

    # Save suspicious account results
    suspicious_df.to_csv(
        BACKEND_ROOT / "saved_models" / "suspicious_accounts.csv",
        index=False
    )

    print("\nSuspicious account results saved successfully!")


if __name__ == "__main__":
    main()
