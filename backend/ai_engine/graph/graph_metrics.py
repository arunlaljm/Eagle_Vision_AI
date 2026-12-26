
import pandas as pd
import networkx as nx


def calculate_account_metrics(graph):

    if not isinstance(graph, nx.DiGraph):
        raise TypeError("Expected a NetworkX directed graph.")

    metrics = []

    for account in graph.nodes():

        incoming_edges = graph.in_edges(account, data=True)
        outgoing_edges = graph.out_edges(account, data=True)

        total_incoming_amount = sum(
            data.get("total_amount", 0)
            for _, _, data in incoming_edges
        )

        total_outgoing_amount = sum(
            data.get("total_amount", 0)
            for _, _, data in outgoing_edges
        )

        incoming_transactions = sum(
            data.get("transaction_count", 0)
            for _, _, data in incoming_edges
        )

        outgoing_transactions = sum(
            data.get("transaction_count", 0)
            for _, _, data in outgoing_edges
        )

        metrics.append({
            "account": account,
            "in_degree": graph.in_degree(account),
            "out_degree": graph.out_degree(account),
            "total_incoming_amount": total_incoming_amount,
            "total_outgoing_amount": total_outgoing_amount,
            "incoming_transactions": incoming_transactions,
            "outgoing_transactions": outgoing_transactions
        })

    metrics_df = pd.DataFrame(metrics)

    if metrics_df.empty:
        metrics_df = pd.DataFrame(columns=[
            "account",
            "in_degree",
            "out_degree",
            "total_incoming_amount",
            "total_outgoing_amount",
            "incoming_transactions",
            "outgoing_transactions",
            "total_transaction_amount",
            "total_connections"
        ])
        print("Account graph metrics calculated!")
        print("Total accounts analyzed:", len(metrics_df))
        return metrics_df

    metrics_df["total_transaction_amount"] = (
        metrics_df["total_incoming_amount"]
        + metrics_df["total_outgoing_amount"]
    )

    metrics_df["total_connections"] = (
        metrics_df["in_degree"]
        + metrics_df["out_degree"]
    )

    print("Account graph metrics calculated!")
    print("Total accounts analyzed:", len(metrics_df))

    return metrics_df
